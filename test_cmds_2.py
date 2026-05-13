from best_goodput import *
solver, goodput, routing, topology = build_model("topology.yaml")
status, values = solve_model(solver)
final_routing = {key.name(): values.get(key.name(), 0.0) for key in routing.values()}
print("Routing values:")
for k, v in final_routing.items():
    if v > 0.5:
        print(f"  {k}: {v}")
