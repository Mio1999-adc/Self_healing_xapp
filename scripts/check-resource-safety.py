#!/usr/bin/env python3
"""Observe host safety; exit nonzero for anything other than SAFE."""
import argparse
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'platform' / 'backend'))
from resources.host_safety import observe

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--duration', type=float, default=60)
parser.add_argument('--interval', type=float, default=5)
parser.add_argument('--output', type=pathlib.Path)
args = parser.parse_args()
try:
    samples, result = observe(args.duration, args.interval)
    document = {'samples': samples, 'assessment': result}
except (OSError, ValueError, KeyError) as exc:
    document = {'samples': [], 'assessment': {'state': 'UNKNOWN', 'reasons': [str(exc)]}}
if args.output:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2) + '\n')
print(json.dumps(document['assessment'], indent=2))
sys.exit(0 if document['assessment']['state'] == 'SAFE' else 1)
