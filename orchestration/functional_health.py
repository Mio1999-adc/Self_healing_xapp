"""Read application-level health separately from container state."""
import json
from urllib.request import urlopen

def collector_status(host, timeout=3):
    with urlopen(f'http://{host}:18080/status', timeout=timeout) as response:
        return json.load(response)

def e2_nodes(host, timeout=3):
    with urlopen(f'http://{host}:3800/v1/nodeb/states', timeout=timeout) as response:
        return json.load(response)
