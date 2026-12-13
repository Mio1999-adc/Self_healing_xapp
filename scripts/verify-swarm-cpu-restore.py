#!/usr/bin/env python3
"""Temporarily increase one research service CPU limit and restore it."""
import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime, timezone
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / 'platform' / 'backend'))
from orchestration.swarm_manager import SwarmManager
from resources.host_safety import observe

def comparable_resources(resources):
    # Docker may omit an empty Reservations object on update. Preserve all
    # nonempty values and compare this one representation difference only.
    result = dict(resources)
    if result.get('Reservations') == {}:
        result.pop('Reservations')
    return result

if len(sys.argv) != 2:
    raise SystemExit('usage: verify-swarm-cpu-restore.py OUTPUT.json')
output = Path(sys.argv[1]); output.parent.mkdir(parents=True, exist_ok=True)
samples, safety = observe(65, 5)
if safety['state'] != 'SAFE':
    output.write_text(json.dumps({'result': 'BLOCKED', 'safety': safety, 'samples': samples}, indent=2) + '\n')
    raise SystemExit('Resource safety assessment did not permit a CPU update')
manager = SwarmManager()
service = 'ricresearch_steering'
original = manager.capture_resources(service)
original_cpu = original.get('Limits', {}).get('NanoCPUs')
if original_cpu != 300000000:
    raise SystemExit('Unexpected original CPU limit; no change made')
report = {'started_at': datetime.now(timezone.utc).isoformat(), 'original': original,
          'changed_cpu': 400000000, 'result': 'FAIL', 'samples': [], 'errors': [],
          'pre_operation_safety': safety, 'pre_operation_samples': samples}
output.write_text(json.dumps(report, indent=2) + '\n')


def wait_functional(previous_task, expected_cpu, seconds=150):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        spec = manager.inspect_service(service)
        limits = spec['Spec']['TaskTemplate'].get('Resources', {}).get('Limits', {})
        tasks = [t for t in manager.list_tasks(service) if t.get('DesiredState') == 'running'
                 and t.get('Status', {}).get('State') == 'running']
        row = {'at': datetime.now(timezone.utc).isoformat(), 'cpu': limits.get('NanoCPUs'),
               'tasks': [t['ID'] for t in tasks]}
        if len(tasks) == 1:
            cid = tasks[0]['Status']['ContainerStatus']['ContainerID']
            try:
                result = manager.client.containers.get(cid).exec_run(['python', '-c',
                    'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8080/status",timeout=2).read().decode())'])
                if result.exit_code == 0:
                    row['health'] = json.loads(result.output)
            except Exception as exc:
                row['error'] = type(exc).__name__
        report['samples'].append(row)
        if limits.get('NanoCPUs') == expected_cpu and len(tasks) == 1 and tasks[0]['ID'] != previous_task and row.get('health', {}).get('ready'):
            return row
        time.sleep(2)
    raise TimeoutError('Service resource or fresh functional readiness not verified')


def running_task():
    tasks = [t for t in manager.list_tasks(service) if t.get('DesiredState') == 'running' and t.get('Status', {}).get('State') == 'running']
    if len(tasks) != 1:
        raise RuntimeError('Expected exactly one running target task')
    return tasks[0]['ID']


changed = False
old = running_task()
report['old_task'] = old
try:
    changed = True  # An ambiguous API error can occur after Docker accepted the request.
    manager.update_resources(service, nano_cpus=400000000)
    report['changed'] = wait_functional(old, 400000000)
except Exception as exc:
    report['errors'].append('change: ' + str(exc))
finally:
    if changed:
        try:
            # Restore only the saved CPU limit; update_resources preserves the
            # current memory limit and reservations. Verify exact resources below.
            try:
                before_restore = running_task()
            except RuntimeError:
                before_restore = report.get('changed', {}).get('tasks', [old])[0]
            manager.update_resources(service, nano_cpus=original_cpu)
            report['restored'] = wait_functional(before_restore, original_cpu)
            report['restored_resources'] = manager.capture_resources(service)
            if comparable_resources(report['restored_resources']) != comparable_resources(original):
                report['errors'].append('Restored resource specification differs from original')
        except Exception as exc:
            report['errors'].append('restore: ' + str(exc))
    if not report['errors'] and 'changed' in report and 'restored' in report:
        report['result'] = 'PASS'
    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    output.write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({'result': report['result'], 'errors': report['errors']}))
sys.exit(report['result'] != 'PASS')
