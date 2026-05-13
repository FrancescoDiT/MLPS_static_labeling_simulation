import argparse
import sys
import yaml
import ipaddress
import time
import subprocess
import os

from mininet.link import TCLink
from ortools.linear_solver import pywraplp

from mininet.topo import Topo
from mininet.net import Mininet
from mininet.node import Host, OVSSwitch
from mininet.cli import CLI

# Workaround for Python 3.12+ and Mininet readline issue
original_initReadline = CLI.initReadline
@classmethod
def safe_initReadline(cls):
    try:
        original_initReadline()
    except OSError:
        pass
CLI.initReadline = safe_initReadline

HELP_TEXT = """usage: best_goodput.py [-h] [-p] [-l] definition

A tool to define the emulation of a network configured to achieve the best overall
goodput under a given set of flow demands.

positional arguments:
  definition  the definition file of the network and flow demands in YAML

options:
  -h, --help  show this help message and exit
  -p, --print print the optimal goodput for each flow and exit
  -l, --lp    print the definition of the optimization problem in CPLEX LP format"""

LABELS_NUMBER = 1000
SIM_HOST_BANDWIDTH = 1000

def load_data(filename):
    with open(filename, 'r') as file:
        return yaml.safe_load(file)

def parse_data(filename):
    data = load_data(filename)
    all_routers_data = data.get('routers', {})
    all_hosts_data = data.get('hosts', {})

    all_nodes = {**all_routers_data, **all_hosts_data}
    all_routers_names = list(all_routers_data.keys())
    all_hosts_names = list(all_hosts_data.keys())

    topology = {
        "routers": all_routers_names,
        "hosts": all_hosts_names,
        "subnets": {},
        "links": [],
        "demands": data.get('demands', [])
    }

    for node_name, interfaces in all_nodes.items():
        for intf_name, config in interfaces.items():
            iface = ipaddress.ip_interface(f"{config['address']}/{config['mask']}")
            subnet_key = str(iface.network)

            if subnet_key not in topology["subnets"]:
                topology["subnets"][subnet_key] = {
                    "capacity": config.get('cost', 1),
                    "members": []
                }
            elif 'cost' in config:
                topology["subnets"][subnet_key]["capacity"] = config['cost']

            topology["subnets"][subnet_key]["members"].append({
                "node": node_name,
                "intf": intf_name,
                "ip": config['address'],
                "mask": config['mask']
            })

    for subnet_key, sub_info in topology["subnets"].items():
        if any(m["node"] in all_hosts_names for m in sub_info["members"]):
            sub_info["capacity"] = 0

    for subnet_key, sub_info in topology["subnets"].items():
        cap = sub_info["capacity"]
        members = [(m["node"], m["intf"], m["ip"]) for m in sub_info["members"]]
        for u in members:
            for v in members:
                if u[0] != v[0] and (u[0] not in topology["hosts"] or v[0] not in topology["hosts"]):
                    topology["links"].append({
                        "subnet": subnet_key,
                        "src": u[0],
                        "src_intf": u[1],
                        "src_ip": u[2],
                        "dst": v[0],
                        "dst_intf": v[1],
                        "dst_ip": v[2],
                        "capacity": cap
                    })

    return topology

def solve_model(solver):
    lp_file = "model.lp"
    out_file = "solution.txt"
    with open(lp_file, "w") as f:
        f.write(solver.ExportModelAsLpFormat(False))

    subprocess.run(["glpsol", "--lp", lp_file, "-o", out_file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if not os.path.exists(out_file):
        return pywraplp.Solver.ABNORMAL, {}

    with open(out_file, "r") as f:
        lines = f.readlines()

    values = {}
    in_columns = False
    for i in range(len(lines)):
        line = lines[i]
        if line.startswith("   No. Column name"):
            in_columns = True
            continue
        if in_columns and line.startswith("------"):
            continue
        if in_columns and line.strip() == "":
            break
        if in_columns:
            parts = line.split()
            if len(parts) >= 3 and parts[0].isdigit():
                col_name = parts[1]
                idx = 2
                if parts[idx] == '*':
                    idx += 1
                try:
                    values[col_name] = float(parts[idx])
                except ValueError:
                    pass
            elif len(parts) == 2 and parts[0].isdigit():
                col_name = parts[1]
                next_parts = lines[i+1].split()
                if not next_parts:
                    continue
                idx = 0
                if next_parts[0] == '*':
                    idx += 1
                if len(next_parts) > idx:
                    try:
                        values[col_name] = float(next_parts[idx])
                    except ValueError:
                        pass
    
    status_str = next((l for l in lines if l.startswith("Status:")), "")
    if "OPTIMAL" in status_str:
        return pywraplp.Solver.OPTIMAL, values
    return pywraplp.Solver.ABNORMAL, values

def build_model(definition_file):
    topology = parse_data(definition_file)
    demands = topology["demands"]
    links = topology["links"]
    routers = topology["routers"]
    hosts = topology["hosts"]

    solver = pywraplp.Solver.CreateSolver("SCIP")

    flow = {}
    goodput = {}
    routing = {}

    alpha = solver.NumVar(0, 1, "alpha")

    for d, demand in enumerate(demands):
        rate = demand["rate"]
        goodput[d] = solver.NumVar(0, rate, f"g_{d}")
        solver.Add(goodput[d] >= alpha * rate)

        for link in links:
            u, v, subnet = link["src"], link["dst"], link["subnet"]
            safe_subnet = subnet.replace("/", "_")
            flow[(d,u,v,subnet)] = solver.NumVar(0, solver.infinity(), f"f_d{d}_{u}_{v}_{safe_subnet}")
            var_name = f"x_d{d}_{u}_{v}_{safe_subnet}"
            routing[var_name] = solver.BoolVar(var_name)

    for link in links:
        u, v, subnet = link["src"], link["dst"], link["subnet"]
        cap = link["capacity"]
        limit = cap if cap > 0 else solver.infinity()
        solver.Add(sum(flow[(d,u,v, subnet)] for d in range(len(demands))) <= limit)

    nodes = set(routers + hosts)

    for d, demand in enumerate(demands):
        src = demand["src"]
        dst = demand["dst"]
        rate = demand["rate"]

        for link in links:
            u, v, subnet = link["src"], link["dst"], link["subnet"]
            safe_subnet = subnet.replace("/", "_")
            var_name = f"x_d{d}_{u}_{v}_{safe_subnet}"
            solver.Add(flow[(d,u,v, subnet)] <= rate * routing[var_name])

        for n in nodes:
            incoming_flow = []
            outgoing_flow = []
            incoming_route = []
            outgoing_route = []

            for link in links:
                u, v, subnet = link["src"], link["dst"], link["subnet"]
                safe_subnet = subnet.replace("/", "_")
                var_name = f"x_d{d}_{u}_{v}_{safe_subnet}"
                if v == n:
                    incoming_flow.append(flow[(d,u,v, subnet)])
                    incoming_route.append(routing[var_name])
                if u == n:
                    outgoing_flow.append(flow[(d,u,v, subnet)])
                    outgoing_route.append(routing[var_name])

            if n == src:
                solver.Add(sum(outgoing_flow) - sum(incoming_flow) == goodput[d])
            elif n == dst:
                solver.Add(sum(incoming_flow) - sum(outgoing_flow) == goodput[d])
            else:
                solver.Add(sum(incoming_flow) == sum(outgoing_flow))

            if n == src:
                solver.Add(sum(outgoing_route) - sum(incoming_route) == 1)
            elif n == dst:
                solver.Add(sum(incoming_route) - sum(outgoing_route) == 1)
            else:
                solver.Add(sum(incoming_route) == sum(outgoing_route))
                solver.Add(sum(outgoing_route) <= 1)

    solver.Maximize(alpha * 1000 + sum(goodput[d] for d in range(len(demands))))

    return solver, goodput, routing, topology


def print_optimal_goodput(definition_file: str):
    solver, goodput, _, _ = build_model(definition_file)
    status, values = solve_model(solver)

    if status != pywraplp.Solver.OPTIMAL:
        print("No optimal solution found.")
        return

    for d in goodput:
        val = values.get(goodput[d].name(), 0.0)
        val = round(val, 6)
        if val.is_integer():
            val_str = str(int(val))
        else:
            val_str = f"{val:.2f}".rstrip('0').rstrip('.')
            if val_str == "": val_str = "0"
        print(f"The best goodput for flow demand #{d+1} is {val_str} Mbps")

def print_lp_problem(definition_file: str):
    solver, _, _, _= build_model(definition_file)
    lp_string = solver.ExportModelAsLpFormat(False)
    print(lp_string)


def label_tables(routing_values, links, routers, hosts):
    cmds = {r: [] for r in routers}
    
    # 1. System Setup for MPLS
    for r in routers:
        cmds[r].append("modprobe mpls_router")
        cmds[r].append("modprobe mpls_iptunnel")
        cmds[r].append("sysctl -w net.mpls.platform_labels=1000")
        cmds[r].append("sysctl -w net.mpls.conf.lo.input=1")
        cmds[r].append("sysctl -w net.ipv4.conf.all.rp_filter=0")
        cmds[r].append("sysctl -w net.ipv4.conf.default.rp_filter=0")
        
        intfs = set()
        for link in links:
            if link["src"] == r:
                intfs.add(link["src_intf"])
            elif link["dst"] == r:
                intfs.add(link["dst_intf"])
        
        for intf in intfs:
            # Mininet convention: router-interface (e.g. r1-eth0)
            full_intf = f"{r}-{intf}"
            cmds[r].append(f"sysctl -w net.mpls.conf.{full_intf}.input=1")
            cmds[r].append(f"sysctl -w net.ipv4.conf.{full_intf}.rp_filter=0")

    # 2. Extract paths
    paths_by_demand = {}
    subnet_map = {l["subnet"].replace("/", "_"): l["subnet"] for l in links}
    
    for key, val in routing_values.items():
        if val > 0.5:
            parts = key.split('_')
            d = int(parts[1][1:])
            u = parts[2]
            v = parts[3]
            safe_subnet = "_".join(parts[4:])
            subnet = subnet_map.get(safe_subnet, safe_subnet)
            
            if d not in paths_by_demand:
                paths_by_demand[d] = []
            paths_by_demand[d].append((u, v, subnet))

    link_map = {(l["src"], l["dst"], l["subnet"]): l for l in links}

    # 3. Generate Routing Commands
    for d, hops in paths_by_demand.items():
        us = set(h[0] for h in hops)
        vs = set(h[1] for h in hops)
        start_nodes = us - vs
        if not start_nodes:
            continue
        start = list(start_nodes)[0] # source host
        
        ordered_path = []
        curr = start
        while True:
            next_hop = next((h for h in hops if h[0] == curr), None)
            if not next_hop:
                break
            ordered_path.append(next_hop)
            curr = next_hop[1]
            
        label = 100 + d
        dest_host = ordered_path[-1][1]
        dest_host_ip = link_map[(ordered_path[-1][0], ordered_path[-1][1], ordered_path[-1][2])]["dst_ip"]
        
        for i, hop in enumerate(ordered_path):
            u, v, subnet = hop
            link_info = link_map[(u, v, subnet)]
            
            if u in hosts:
                pass # skip host
            elif v in hosts:
                # Egress router: pop label and forward via IP
                full_intf = f"{u}-{link_info['src_intf']}"
                dst_ip = link_info["dst_ip"]
                cmds[u].append(f"ip -f mpls route replace {label} via inet {dst_ip} dev {full_intf}")
            else:
                # Router to router hop
                full_intf = f"{u}-{link_info['src_intf']}"
                next_ip = link_info["dst_ip"]
                is_ingress = (ordered_path[i-1][0] in hosts)
                
                if is_ingress:
                    # Ingress router: encapsulate
                    cmds[u].append(f"ip route replace {dest_host_ip} encap mpls {label} via {next_ip} dev {full_intf}")
                else:
                    # Transit router: swap (maintain same label)
                    cmds[u].append(f"ip -f mpls route replace {label} as {label} via inet {next_ip} dev {full_intf}")
                    
    return cmds


def run_emulation(definition_file: str):
    solver, goodput, routing, topology = build_model(definition_file)
    status, values = solve_model(solver)
    final_routing = {key.name(): values.get(key.name(), 0.0) for key in routing.values()}

    subnets = topology["subnets"]
    routers = topology["routers"]
    hosts = topology["hosts"]
    links = topology["links"]

    gateways = {}

    for subnet_key, data in subnets.items():
        members = data['members']
        router_members = [m for m in members if m['node'] in routers]
        host_members = [m for m in members if m['node'] in hosts]

        if host_members and router_members:
            gw_ip = router_members[0]['ip']
            for h in host_members:
                gateways[h['node']] = gw_ip

    routing_table_cmds = label_tables(final_routing, links, routers, hosts)

    class LinuxRouter(Host):
        def config(self, **params):
            super(LinuxRouter, self).config(**params)
            self.cmd('sysctl net.ipv4.ip_forward=1')

        def terminate(self):
            self.cmd('sysctl net.ipv4.ip_forward=0')
            super(LinuxRouter, self).terminate()

    class BasicTopo(Topo):
        def build(self, **_opts):
            switch_counter = 0

            for router in routers:
                self.addHost(name=router, cls=LinuxRouter, ip=None)

            for host, gateway in gateways.items():
                self.addHost(name=host, ip=None, defaultRoute=f'via {gateway}')

            for subnet_key, data in subnets.items():
                m_list = data['members']
                if len(m_list) == 2:
                    self.addLink(m_list[0]['node'], m_list[1]['node'], bw=(data['capacity'] if data['capacity'] > 0 else SIM_HOST_BANDWIDTH),
                                 intfName1=f"{m_list[0]['node']}-{m_list[0]['intf']}",
                                 intfName2=f"{m_list[1]['node']}-{m_list[1]['intf']}",
                                 params1={'ip': str(ipaddress.ip_interface(f"{m_list[0]['ip']}/{m_list[0]['mask']}"))},
                                 params2={'ip': str(ipaddress.ip_interface(f"{m_list[1]['ip']}/{m_list[1]['mask']}"))})
                elif len(m_list) > 2:
                    switch_name = f"s{switch_counter}"
                    self.addSwitch(switch_name, cls=OVSSwitch, failMode='standalone')
                    switch_counter += 1
                    for m in m_list:
                        self.addLink(m['node'], switch_name, bw=(data['capacity'] if data['capacity'] > 0 else SIM_HOST_BANDWIDTH),
                                     intfName1=f"{m['node']}-{m['intf']}",
                                     params1={'ip': str(ipaddress.ip_interface(f"{m['ip']}/{m['mask']}"))})

    net = Mininet(topo=BasicTopo(), controller=None, link=TCLink)
    net.start()

    for router_name, cmds in routing_table_cmds.items():
        router_node = net.get(router_name)
        for cmd in cmds:
            router_node.cmd(cmd)

    # Clean up and set MTU to handle MPLS overhead
    for h in net.hosts:
        h.cmd("pkill -9 iperf")
        for intf in h.intfList():
            h.cmd(f"ifconfig {intf} mtu 1600")

    # Populate ARP tables
    print("*** Warming up network (ARP)...")
    demands = topology["demands"]
    for demand in demands:
        src_node = net.get(demand["src"])
        dst_node = net.get(demand["dst"])
        src_node.cmd(f"ping -c 1 -W 1 {dst_node.IP()}")

    print("\n*** Starting iperf UDP servers on destination hosts...")
    for d, demand in enumerate(demands):
        dst_node = net.get(demand["dst"])
        port = 5000 + d
        outfile = f"iperf_server_d{d}.txt"
        # Use -i 1 to get periodic reports in case final summary is missed
        dst_node.cmd(f"iperf -s -u -p {port} -i 1 > {outfile} 2>&1 &")

    print("*** Starting iperf UDP clients simultaneously to simulate Max-Min Fairness competition...")
    for d, demand in enumerate(demands):
        src_node = net.get(demand["src"])
        dst_node = net.get(demand["dst"])
        rate = demand["rate"]
        port = 5000 + d
        print(f"    - Demand #{d+1}: {demand['src']} -> {demand['dst']} (Requested: {rate} Mbps)")
        src_node.cmd(f"iperf -c {dst_node.IP()} -u -p {port} -b {rate}M -t 10 &")

    print("*** Waiting 15 seconds for tests to complete...\n")
    time.sleep(15)

    print("*** Iperf Server Reports (Actual Goodput) ***")
    for d, demand in enumerate(demands):
        dst_node = net.get(demand["dst"])
        outfile = f"iperf_server_d{d}.txt"
        result = dst_node.cmd(f"cat {outfile}")
        
        print(f"--- Results for Demand #{d+1} ({demand['src']} -> {demand['dst']}) ---")
        lines = result.strip().split('\n')
        for line in lines:
            if 'Mbits/sec' in line:
                print("   " + line.strip())
        print("")
        
    for h in net.hosts:
        h.cmd("pkill -9 iperf")

    CLI(net)
    net.stop()

def main():
    if "-h" in sys.argv or "--help" in sys.argv:
        print(HELP_TEXT)
        sys.exit(0)

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-p", "--print", action="store_true")
    parser.add_argument("-l", "--lp", action="store_true")
    parser.add_argument("definition")

    try:
        args, unknown = parser.parse_known_args()
        if unknown or not args.definition:
            print(HELP_TEXT)
            sys.exit(1)
    except SystemExit:
        print(HELP_TEXT)
        sys.exit(1)

    if args.print:
        print_optimal_goodput(args.definition)
    elif args.lp:
        print_lp_problem(args.definition)
    else:
        run_emulation(args.definition)

if __name__ == "__main__":
    main()
