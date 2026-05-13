import best_goodput
solver, goodput, routing, topology = best_goodput.build_model("topology.yaml")
status, values = best_goodput.solve_model(solver)
final_routing = {key.name(): values.get(key.name(), 0.0) for key in routing.values()}
cmds = best_goodput.label_tables(final_routing, topology["links"], topology["routers"], topology["hosts"])
for r, rc in cmds.items():
    print(r)
    for c in rc:
        print("  " + c)
