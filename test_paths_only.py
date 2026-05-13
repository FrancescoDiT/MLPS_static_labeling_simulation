import best_goodput
solver, goodput, routing, topology = best_goodput.build_model("topology.yaml")
status, values = best_goodput.solve_model(solver)
final_routing = {key.name(): values.get(key.name(), 0.0) for key in routing.values()}

print({k:v for k,v in final_routing.items() if v > 0})
