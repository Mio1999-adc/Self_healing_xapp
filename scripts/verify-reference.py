#!/usr/bin/env python3
"""Bounded read-only check of RIC registration and increasing KPM health counters."""
import argparse
import datetime
import json
import pathlib
import sys
import time
import urllib.request


def get(url):
    with urllib.request.urlopen(url, timeout=3) as response:
        return json.load(response)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--seconds', type=int, default=60)
    p.add_argument('--output', default='results/ric-infrastructure/docker-reference/verification-live.json')
    a = p.parse_args()
    if not 1 <= a.seconds <= 3600:
        p.error('seconds must be between 1 and 3600')
    report = {'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'observation_seconds': a.seconds}
    try:
        nodes = get('http://10.0.2.11:3800/v1/nodeb/states')
        before = get('http://10.0.2.21:8080/status')
        time.sleep(a.seconds)
        after = get('http://10.0.2.21:8080/status')
        still = get('http://10.0.2.11:3800/v1/nodeb/states')
        is_connected = lambda ns: any(n.get('inventoryName') == before['node'] and n.get('connectionStatus') == 'CONNECTED' for n in ns)
        passed = is_connected(nodes) and is_connected(still) and before['ready'] and after['ready'] and after['decoded_indications'] > before['decoded_indications'] and after['decode_errors'] == before['decode_errors']
        report.update(status='PASS' if passed else 'FAIL', nodes_before=nodes, nodes_after=still, before=before, after=after)
    except Exception as exc:
        report.update(status='FAIL', error=str(exc))
    report['finished_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    path = pathlib.Path(a.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
