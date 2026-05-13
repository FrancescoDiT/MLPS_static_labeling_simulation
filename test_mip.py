from ortools.linear_solver import pywraplp
import subprocess

solver = pywraplp.Solver.CreateSolver('SCIP')
x = solver.BoolVar('x')
y = solver.NumVar(0, 10, 'y')
solver.Add(x * 5 + y <= 12)
solver.Maximize(x * 10 + y)

with open('test_mip.lp', 'w') as f:
    f.write(solver.ExportModelAsLpFormat(False))

subprocess.run(['glpsol', '--lp', 'test_mip.lp', '-o', 'test_mip_sol.txt'])
