from best_goodput import *
solver, goodput, routing, topology = build_model("topology.yaml")
status, values = solve_model(solver)
final_routing = {key.name(): values.get(key.name(), 0.0) for key in routing.values()}
demands = topology["demands"]
links = topology["links"]
routers = topology["routers"]
hosts = topology["hosts"]
routing_table_cmds = label_tables(final_routing, links, routers, hosts)

for r, cmds in routing_table_cmds.items():
    print(f"Router {r}:")
    for cmd in cmds:
            print("  ", cmd)
