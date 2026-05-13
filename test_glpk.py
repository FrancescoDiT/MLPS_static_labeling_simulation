from ortools.linear_solver import pywraplp
import subprocess

solver = pywraplp.Solver.CreateSolver('GLOP')
x = solver.NumVar(0, 10, 'x')
y = solver.NumVar(0, 10, 'y')
solver.Add(x + y <= 15)
solver.Maximize(x + y)

with open('test_model.lp', 'w') as f:
    f.write(solver.ExportModelAsLpFormat(False))

subprocess.run(['glpsol', '--lp', 'test_model.lp', '-o', 'test_solution.txt'])
