with open('best_goodput.py', 'r') as f:
    content = f.read()

# 1. safe_subnet in build_model
content = content.replace(
    'flow[(d,u,v,subnet)] = solver.NumVar(0, solver.infinity(), f"f_d{d}_{u}_{v}_{subnet}")\n            var_name = f"x_d{d}_{u}_{v}_{subnet}"',
    'safe_subnet = subnet.replace("/", "_")\n            flow[(d,u,v,subnet)] = solver.NumVar(0, solver.infinity(), f"f_d{d}_{u}_{v}_{safe_subnet}")\n            var_name = f"x_d{d}_{u}_{v}_{safe_subnet}"'
)

content = content.replace(
    'var_name = f"x_d{d}_{u}_{v}_{subnet}"\n            solver.Add(flow[(d,u,v, subnet)] <= rate * routing[var_name])',
    'safe_subnet = subnet.replace("/", "_")\n            var_name = f"x_d{d}_{u}_{v}_{safe_subnet}"\n            solver.Add(flow[(d,u,v, subnet)] <= rate * routing[var_name])'
)

content = content.replace(
    'var_name = f"x_d{d}_{u}_{v}_{subnet}"\n                if v == n:',
    'safe_subnet = subnet.replace("/", "_")\n                var_name = f"x_d{d}_{u}_{v}_{safe_subnet}"\n                if v == n:'
)

# 2. label_tables intfs.add
content = content.replace(
    'intfs.add(link["src_intf"])',
    'intfs.add(f\'{r}-{link["src_intf"]}\')'
)
content = content.replace(
    'intfs.add(link["dst_intf"])',
    'intfs.add(f\'{r}-{link["dst_intf"]}\')'
)

# 3. label_tables next() replace
content = content.replace(
    'link_info = next(l for l in links if l["src"] == u and l["dst"] == v and l["subnet"] == subnet)',
    'link_info = next(l for l in links if l["src"] == u and l["dst"] == v and l["subnet"].replace("/", "_") == subnet)'
)

# 4. label_tables out_intf prefix
content = content.replace(
    'out_intf = link_info["src_intf"]',
    'out_intf = f"{u}-{link_info[\'src_intf\']}"'
)

# 5. run_emulation fallback
fallback_code = """
    print("*** Adding fallback IP routes...")
    for r in routers:
        router_node = net.get(r)
        for target_host in hosts:
            host_subnet = None
            target_gw = None
            for sub, data in subnets.items():
                members = [m["node"] for m in data["members"]]
                if target_host in members:
                    host_subnet = sub
                    for m in data["members"]:
                        if m["node"] in routers:
                            target_gw = m["node"]
                            break
                    break
            
            if not host_subnet or not target_gw: continue
            if target_gw == r: continue
            
            queue = [(r, [])]
            visited = set([r])
            path = None
            while queue:
                curr, p = queue.pop(0)
                if curr == target_gw:
                    path = p
                    break
                for l in links:
                    if l["src"] == curr and l["dst"] in routers and l["dst"] not in visited:
                        visited.add(l["dst"])
                        queue.append((l["dst"], p + [(curr, l["dst"], l["dst_ip"], l["src_intf"])]))
            
            if path:
                next_hop_ip = path[0][2]
                out_intf = f"{r}-{path[0][3]}"
                router_node.cmd(f"ip route add {host_subnet} via {next_hop_ip} dev {out_intf}")
"""

content = content.replace(
    'for router_name, cmds in routing_table_cmds.items():\n        router_node = net.get(router_name)\n        for cmd in cmds:\n            router_node.cmd(cmd)',
    'for router_name, cmds in routing_table_cmds.items():\n        router_node = net.get(router_name)\n        for cmd in cmds:\n            router_node.cmd(cmd)\n' + fallback_code
)

with open('best_goodput.py', 'w') as f:
    f.write(content)

