import best_goodput

def label_tables(routing_values, links, routers, hosts):
    cmds = {r: [] for r in routers}
    
    for r in routers:
        cmds[r].append("sysctl -w net.mpls.platform_labels=1000")
        
        intfs = set()
        for link in links:
            if link["src"] == r:
                intfs.add(link["src_intf"])
            elif link["dst"] == r:
                intfs.add(link["dst_intf"])
        
        for intf in intfs:
            cmds[r].append(f"sysctl -w net.mpls.conf.{intf}.input=1")

    paths_by_demand = {}
    for key, val in routing_values.items():
        if val > 0.5:
            parts = key.split('_')
            d = int(parts[1][1:])
            u = parts[2]
            v = parts[3]
            subnet = "_".join(parts[4:])
            
            if d not in paths_by_demand:
                paths_by_demand[d] = []
            paths_by_demand[d].append((u, v, subnet))

    link_map = {(l["src"], l["dst"], l["subnet"]): l for l in links}

    for d, hops in paths_by_demand.items():
        us = set(h[0] for h in hops)
        vs = set(h[1] for h in hops)
        start_nodes = us - vs
        if not start_nodes:
            continue
        start = list(start_nodes)[0]
        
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
                pass
            elif v in hosts:
                out_intf = link_info["src_intf"]
                dst_ip = link_info["dst_ip"]
                cmds[u].append(f"ip -f mpls route add {label} nexthop via inet {dst_ip} dev {out_intf}")
            else:
                out_intf = link_info["src_intf"]
                next_ip = link_info["dst_ip"]
                is_ingress = (ordered_path[i-1][0] in hosts)
                
                if is_ingress:
                    cmds[u].append(f"ip route add {dest_host_ip} encap mpls {label} via {next_ip} dev {out_intf}")
                else:
                    cmds[u].append(f"ip -f mpls route add {label} nexthop as to {label} via inet {next_ip} dev {out_intf}")
                    
    return cmds

solver, goodput, routing, topology = best_goodput.build_model("topology.yaml")
status, values = best_goodput.solve_model(solver)
final_routing = {key.name(): values.get(key.name(), 0.0) for key in routing.values()}
cmds = label_tables(final_routing, topology["links"], topology["routers"], topology["hosts"])
for r, c in cmds.items():
    print(r)
    for cmd in c:
        print("  " + cmd)
