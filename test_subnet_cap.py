import subprocess
from ortools.linear_solver import pywraplp
import yaml

with open('topology.yaml', 'r') as f:
    data = yaml.safe_load(f)

# Simplification for test
solver = pywraplp.Solver.CreateSolver('GLOP')
demands = data['demands']
goodput = [solver.NumVar(0, d['rate'], f"g_{i}") for i, d in enumerate(demands)]
alpha = solver.NumVar(0, 1, 'alpha')
for i, d in enumerate(demands):
    solver.Add(goodput[i] >= alpha * d['rate'])

# Define flows
edges = {
    '10.0.12.0/30': [('r1','r2'), ('r2','r1')], # cap 3
    '10.0.13.0/30': [('r1','r3'), ('r3','r1')], # cap 10
    '10.0.23.0/30': [('r2','r3'), ('r3','r2')], # cap 8
    '10.0.24.0/30': [('r2','r4'), ('r4','r2')], # cap 10
    '10.0.34.0/30': [('r3','r4'), ('r4','r3')], # cap 10
}
caps = {
    '10.0.12.0/30': 3,
    '10.0.13.0/30': 10,
    '10.0.23.0/30': 8,
    '10.0.24.0/30': 10,
    '10.0.34.0/30': 10,
}

flow = {}
for d in range(3):
    for sub, pairs in edges.items():
        for u, v in pairs:
            flow[(d, u, v)] = solver.NumVar(0, solver.infinity(), f"f_{d}_{u}_{v}")

# Capacity constraints (SHARED subnet)
for sub, pairs in edges.items():
    solver.Add(sum(flow[(d, u, v)] for d in range(3) for u, v in pairs) <= caps[sub])

# Flow conservation
srcs = ['r1', 'r4', 'r3']
dsts = ['r4', 'r1', 'r4']
for d in range(3):
    for node in ['r1', 'r2', 'r3', 'r4']:
        in_f = sum(flow[(d, u, v)] for sub, pairs in edges.items() for u, v in pairs if v == node)
        out_f = sum(flow[(d, u, v)] for sub, pairs in edges.items() for u, v in pairs if u == node)
        if node == srcs[d]:
            solver.Add(out_f - in_f == goodput[d])
        elif node == dsts[d]:
            solver.Add(in_f - out_f == goodput[d])
        else:
            solver.Add(in_f == out_f)

solver.Maximize(alpha * 1000 + sum(goodput))
solver.Solve()
for i in range(3):
    print(f"D{i+1}: {goodput[i].solution_value()}")

