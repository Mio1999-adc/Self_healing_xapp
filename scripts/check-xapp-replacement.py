#!/usr/bin/env python3
"""Measure a controlled singleton xApp replacement using observed health."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orchestration.swarm_manager import SwarmManager
from orchestration.functional_health import collector_status

if len(sys.argv) not in (3,4) or sys.argv[1] not in ('anomaly', 'prediction', 'steering') or (len(sys.argv)==4 and sys.argv[3]!='deactivate'):
    raise SystemExit('usage: check-xapp-replacement.py {anomaly|prediction|steering} OUTPUT.json [deactivate]')
name, output = sys.argv[1:3]
deactivate = len(sys.argv)==4
manager = SwarmManager()
host=os.environ.get('RIC_HOST_IP','192.168.0.27')

def now(): return datetime.now(timezone.utc).isoformat()
def read(name):
    tasks = [t for t in manager.list_tasks('ricresearch_'+name)
             if t.get('DesiredState') == 'running' and t.get('Status',{}).get('State') == 'running']
    if not tasks: return {'state':'unavailable'}
    task=tasks[0]; cid=task['Status']['ContainerStatus']['ContainerID']
    try:
        code, out = manager.client.containers.get(cid).exec_run(['python','-c',
            'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8080/status",timeout=2).read().decode())'])
        return {'task_id':task['ID'], 'container_id':cid, 'state':'running', 'health':json.loads(out) if code == 0 else None}
    except Exception as exc: return {'task_id':task['ID'],'container_id':cid,'state':'error','error':str(exc)}

before={n:read(n) for n in ('anomaly','prediction','steering')}
if before[name].get('state') != 'running': raise SystemExit('Target is not running')
old=before[name]['task_id']; start=time.monotonic(); started=now(); samples=[]
if deactivate:
    manager.deactivate_service('ricresearch_'+name)
else:
    manager.restart_service('ricresearch_'+name)
reactivated = not deactivate
while time.monotonic()-start < 180:
    current={n:read(n) for n in ('anomaly','prediction','steering')}
    desired=manager.inspect_service('ricresearch_'+name)['Spec']['Mode']['Replicated']['Replicas']
    try: collector=collector_status(host)
    except Exception as exc: collector={'ready':False,'error':str(exc)}
    samples.append({'timestamp':now(), 'elapsed_seconds':round(time.monotonic()-start,3),
                    'desired_replicas':desired,'collector':collector,'services':current})
    target=current[name]; health=target.get('health') or {}
    downstream=current['steering'].get('health') or {}
    if deactivate and not reactivated and time.monotonic()-start >= 25:
        manager.activate_service('ricresearch_'+name)
        reactivated = True
    if reactivated and target.get('task_id') != old and health.get('ready') and downstream.get('ready'):
        break
    time.sleep(2)
else:
    Path(output).write_text(json.dumps({'result':'FAIL','started_at':started,'before':before,'samples':samples},indent=2))
    raise SystemExit('functional restoration timed out')
result={'result':'PASS','operation':'deactivate-reactivate' if deactivate else 'replacement','started_at':started,'before':before,'samples':samples,
        'old_task_id':old,'new_task_id':target['task_id'],
        'functional_restoration_seconds':round(time.monotonic()-start,3)}
Path(output).write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('samples','before')}))
