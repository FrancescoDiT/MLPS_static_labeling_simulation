from best_goodput import parse_data
from pprint import pprint

def output(file_name):
    pprint(parse_data(file_name))

if __name__ == '__main__':
    output("topology.yaml")