import subprocess
with open('test_sol_parse.txt', 'w') as f:
    f.write("""Problem:    
Rows:       1
Columns:    2 (1 integer, 1 binary)
Non-zeros:  2
Status:     INTEGER OPTIMAL
Objective:  Obj = 17 (MAXimum)

   No.   Row name        Activity     Lower bound   Upper bound
------ ------------    ------------- ------------- -------------
     1 auto_c_000000000
                                  12                          12 

   No. Column name       Activity     Lower bound   Upper bound
------ ------------    ------------- ------------- -------------
     1 x            *              1             0             1 
     2 y                           7             0            10 
     3 long_var_name
                    *              1             0             1
     4 long_num_name
                                   5             0            10
""")

lines = open('test_sol_parse.txt').readlines()
values = {}
in_columns = False
for i in range(len(lines)):
    line = lines[i]
    if line.startswith("   No. Column name"):
        in_columns = True
        continue
    if in_columns and line.startswith("------"):
        continue
    if in_columns and line.strip() == "":
        break
    if in_columns:
        parts = line.split()
        if len(parts) >= 3 and parts[0].isdigit():
            col_name = parts[1]
            idx = 2
            if parts[idx] == '*':
                idx += 1
            try:
                values[col_name] = float(parts[idx])
            except ValueError:
                pass
        elif len(parts) == 2 and parts[0].isdigit():
            col_name = parts[1]
            next_parts = lines[i+1].split()
            idx = 0
            if len(next_parts) > 0 and next_parts[0] == '*':
                idx += 1
            if len(next_parts) > idx:
                try:
                    values[col_name] = float(next_parts[idx])
                except ValueError:
                    pass

print(values)
