from ortools.linear_solver import pywraplp
import subprocess
import yaml

with open('topology.yaml', 'r') as f:
    data = yaml.safe_load(f)

routers = list(data.get('routers', {}).keys())
hosts = list(data.get('hosts', {}).keys())
nodes = routers + hosts
links = []

# Populate links
for node, intfs in {**data.get('routers',{}), **data.get('hosts',{})}.items():
    for intf, conf in intfs.items():
        if '10.0.12.' in conf['address']: links.append((node, 'r2' if node=='r1' else 'r1', 3)) # r1-r2
        # Just manually recreating the simple capacity graph
