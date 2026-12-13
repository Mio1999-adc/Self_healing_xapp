#!/usr/bin/env python3
"""Explicit recovery for the demonstrated reconnect failure; fails closed."""
import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from orchestration.swarm_manager import SwarmManager
from orchestration.functional_health import e2_nodes, collector_status
from orchestration.recovery import restore_after_failed_recovery
from ran_manager.process_manager import RanManager

host=os.environ.get('RIC_HOST_IP') or subprocess.check_output(['ip','-4','route','get','1.1.1.1'],text=True).split('src ')[1].split()[0]
manager=SwarmManager(); ran=RanManager()
key='{e2Manager},E2TInstance:'+host+':38000'
ran_was_running = bool(ran.status())
e2term_update_attempted = False

def wait_for(label, fn, seconds=150):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            result=fn()
            if result: return result
        except Exception: pass
        time.sleep(2)
    raise TimeoutError(label)
def node_state():
    nodes=e2_nodes(host)
    return next((x.get('connectionStatus') for x in nodes if x.get('inventoryName')=='gnbd_001_001_00019b_0'),None)
def registration():
    for task in manager.list_tasks('ricresearch_dbaas'):
        if task.get('Status',{}).get('State')=='running':
            cid=task['Status']['ContainerStatus']['ContainerID']
            result=manager.client.containers.get(cid).exec_run(['redis-cli','EXISTS',key])
            if result.exit_code: raise RuntimeError('Redis read failed')
            return result.output.strip()==b'1'
    raise RuntimeError('Redis unavailable')

try:
    previous = collector_status(host).get('last_indication_at')
    if ran.status(): ran.stop()
    wait_for('E2 node did not disconnect',lambda:node_state()=='DISCONNECTED')
    wait_for('collector did not observe E2 disconnect',lambda:collector_status(host)['subscription_state']=='disconnected')
    old={t['ID'] for t in manager.list_tasks('ricresearch_e2term') if t['Status']['State']=='running'}
    if len(old)!=1: raise RuntimeError('Expected one current E2Term task')
    # A force update can start and register the replacement before the polling
    # loop observes the old key disappear.  Separate stop and start so that an
    # observed absence really belongs to the stopped task.
    e2term_update_attempted = True
    manager.scale_service('ricresearch_e2term', 0)
    wait_for('old E2Term task did not stop',lambda:not any(t['Status']['State']=='running' for t in manager.list_tasks('ricresearch_e2term')))
    wait_for('old E2Term registration did not disappear',lambda:not registration())
    manager.scale_service('ricresearch_e2term', 1)
    wait_for('new E2Term task did not start',lambda:any(t['ID'] not in old and t['Status']['State']=='running' for t in manager.list_tasks('ricresearch_e2term')))
    wait_for('new E2Term registration missing',registration)
    ran.start()
    wait_for('E2 Setup not restored',lambda:node_state()=='CONNECTED')
    status=wait_for('KPM did not recover',lambda:(s if (s:=collector_status(host)).get('ready') and s.get('decoded_indications',0)>0 and s.get('last_indication_at') != previous else None))
    print(json.dumps({'result':'recovered','collector':status}))
except Exception as exc:
    rollback_errors=restore_after_failed_recovery(manager,ran,
        e2term_update_attempted=e2term_update_attempted,ran_was_running=ran_was_running)
    print(json.dumps({'result':'failed','error':str(exc),'rollback_errors':rollback_errors,
                      'note':'Inspect actual state; failed recovery is not automatically repeated.'}),file=sys.stderr)
    sys.exit(1)
