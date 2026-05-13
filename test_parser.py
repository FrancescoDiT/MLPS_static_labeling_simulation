lines = open('output.txt').readlines()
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
            if not next_parts:
                continue
            idx = 0
            if next_parts[0] == '*':
                idx += 1
            if len(next_parts) > idx:
                try:
                    values[col_name] = float(next_parts[idx])
                except ValueError:
                    pass
print("Keys with values > 0.5:")
for k, v in values.items():
    if v > 0.5 and k.startswith('x_'):
        print(f"{k}: {v}")
