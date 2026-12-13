#!/usr/bin/env python3
"""Measure collector task replacement, subscription and pipeline restoration."""
import json
from pathlib import Path
import socket
import sys
import time
from datetime import datetime, timezone
from urllib.request import urlopen
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / 'platform/backend'))
from orchestration.swarm_manager import SwarmManager
from resources.host_safety import observe

if len(sys.argv) != 2:
    raise SystemExit('usage: verify-swarm-collector-replacement.py OUTPUT.json')
out = Path(sys.argv[1]); out.parent.mkdir(parents=True, exist_ok=True)
samples, safety = observe(65, 5)
if safety['state'] != 'SAFE':
    out.write_text(json.dumps({'result': 'BLOCKED', 'safety': safety, 'safety_samples': samples}, indent=2)+'\n')
    raise SystemExit('Resource safety assessment did not permit collector replacement')
manager = SwarmManager()
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.connect(('1.1.1.1', 80)); host = s.getsockname()[0]
node = 'gnbd_001_001_00019b_0'
def now(): return datetime.now(timezone.utc).isoformat()
def get(url):
    with urlopen(url, timeout=3) as response: return json.load(response)
def task(name):
    current = [t for t in manager.list_tasks('ricresearch_'+name) if t.get('DesiredState')=='running' and t.get('Status',{}).get('State')=='running']
    return current[0] if len(current)==1 else None
def apps():
    t=task('steering')
    if not t: return {'error':'recommendation unavailable'}
    cid=t['Status']['ContainerStatus']['ContainerID']
    code='''import json,urllib.request
+urls={'anomaly':'http://ricresearch_anomaly:8080/status','prediction':'http://ricresearch_prediction:8080/status','steering':'http://127.0.0.1:8080/status'}
+print(json.dumps({k:json.load(urllib.request.urlopen(v,timeout=2)) for k,v in urls.items()}))'''.replace('\n+','\n')
    try:
        r=manager.client.containers.get(cid).exec_run(['python','-c',code])
        return json.loads(r.output) if r.exit_code==0 else {'error':'probe failed'}
    except Exception as exc: return {'error':type(exc).__name__}

def lineage():
    t=task('steering')
    if not t: return None
    cid=t['Status']['ContainerStatus']['ContainerID']
    code='''import json,urllib.request
urls={'measurement':'http://ricresearch_xapp:18080/events','anomaly':'http://ricresearch_anomaly:8080/events','prediction':'http://ricresearch_prediction:8080/events','steering':'http://127.0.0.1:8080/events'}
e={k:json.load(urllib.request.urlopen(v,timeout=3))['events'] for k,v in urls.items()}
for s in reversed(e['steering']):
 m=next((x for x in e['measurement'] if x.get('event_id')==s.get('source_measurement_event_id')),None)
 a=next((x for x in e['anomaly'] if x.get('result_id')==s.get('anomaly_result_id')),None)
 p=next((x for x in e['prediction'] if x.get('result_id')==s.get('prediction_result_id')),None)
 if m and a and p:
  print(json.dumps({'measurement':m,'anomaly':a,'prediction':p,'steering':s}));break
else: print('null')'''
    try:
        r=manager.client.containers.get(cid).exec_run(['python','-c',code])
        return json.loads(r.output) if r.exit_code==0 else None
    except Exception: return None

old=task('xapp')
if not old: raise SystemExit('Expected one running collector; no change made')
before=get(f'http://{host}:18080/status')
subscriptions=get(f'http://{host}:8088/ric/v1/subscriptions')
if not before.get('ready') or len([x for x in subscriptions if x.get('Meid')==node])!=1:
    raise SystemExit('Collector or subscription preconditions not met; no change made')
report={'result':'FAIL','started_at':now(),'old_task_id':old['ID'],'before':before,
        'before_subscriptions':subscriptions,'safety':safety,'safety_samples':samples,'samples':[]}
out.write_text(json.dumps(report,indent=2)+'\n')
start=time.monotonic()
try:
    manager.restart_service('ricresearch_xapp')
    while time.monotonic()-start<180:
        row={'at':now(),'elapsed':round(time.monotonic()-start,3)}
        try:
            current=task('xapp'); row['task_id']=current['ID'] if current else None
        except Exception as exc: row['task_error']=type(exc).__name__
        for key,url in (('collector',f'http://{host}:18080/status'),
                        ('subscriptions',f'http://{host}:8088/ric/v1/subscriptions')):
            try: row[key]=get(url)
            except Exception as exc: row[key+'_error']=type(exc).__name__
        try: row['journal']=json.loads((ROOT/'infrastructure/swarm/runtime/kpi-state/subscription.json').read_text())
        except (OSError, ValueError) as exc: row['journal_error']=type(exc).__name__
        row['apps']=apps()
        report['samples'].append(row)
        out.write_text(json.dumps(report,indent=2)+'\n')
        a=row.get('apps',{}); k=row.get('collector',{}); subs=row.get('subscriptions',[])
        if (row.get('task_id') not in (None,old['ID']) and k.get('ready') and k.get('decoded_indications',0)>0
            and k.get('events_published',0)>0 and len([x for x in subs if x.get('Meid')==node])==1
            and all(a.get(n,{}).get('ready') and a.get(n,{}).get('output_count',0)>0 for n in ('anomaly','prediction','steering'))):
            trace=lineage()
            journal=row.get('journal',{})
            if (trace and trace['measurement']['received_timestamp'] > report['started_at'] and trace['steering'].get('valid')
                and journal.get('state')=='active' and journal.get('subscription_id')==k.get('subscription_id')):
                report['trace']=trace
                degraded=any(any(sample.get('apps',{}).get(name,{}).get('functional_state') in
                                 ('DEPENDENCY_UNAVAILABLE','STALE_INPUT') for name in ('anomaly','prediction','steering'))
                             for sample in report['samples'])
                report['degraded_state_observed']=degraded
                if degraded: report['result']='PASS'
                else: report['error']='Functional recovery was observed, but no downstream degraded state was sampled'
                break
        time.sleep(2)
    if report['result']!='PASS' and 'error' not in report:report['error']='Functional restoration timed out'
except Exception as exc:
    report['error']=type(exc).__name__+': '+str(exc)
report['finished_at']=now(); report['duration_seconds']=round(time.monotonic()-start,3)
out.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:report.get(k) for k in ('result','duration_seconds','error')}))
sys.exit(report['result']!='PASS')
