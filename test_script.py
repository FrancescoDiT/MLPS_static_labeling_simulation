from best_goodput import build_model, solve_model
from ortools.linear_solver import pywraplp

solver, goodput = build_model("topology.yaml")
status = solve_model(solver)

for d in goodput:
    print(f"Flow {d}: {goodput[d].solution_value()}")
