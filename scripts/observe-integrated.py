#!/usr/bin/env python3
"""Record an actual uninterrupted ten-minute observation of the Swarm pipeline."""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / 'platform/backend'))
from orchestration.swarm_manager import SwarmManager
from ran_manager.process_manager import RanManager
from resources.host_safety import sample as sample_host, assess as assess_host

if len(sys.argv) != 2: raise SystemExit('usage: observe-integrated.py OUTPUT_DIR')
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
host=os.environ.get('RIC_HOST_IP','192.168.0.27')
manager=SwarmManager(); start=time.monotonic(); samples=[]
names=('e2term','e2mgr','submgr','dbaas','appmgr','rtmgr','xapp','anomaly','prediction','steering')
probe='''import json,urllib.request
urls={'kpm':'http://ricresearch_xapp:18080/status','anomaly':'http://ricresearch_anomaly:8080/status','prediction':'http://ricresearch_prediction:8080/status','steering':'http://127.0.0.1:8080/status'}
print(json.dumps({k:json.load(urllib.request.urlopen(v,timeout=3)) for k,v in urls.items()}))'''

def sample():
    result={'timestamp':datetime.now(timezone.utc).isoformat(), 'elapsed_seconds':round(time.monotonic()-start,2)}
    tasks={}; containers={}
    for name in names:
        active=[t for t in manager.list_tasks('ricresearch_'+name) if t.get('DesiredState')=='running' and t.get('Status',{}).get('State')=='running']
        if len(active)!=1: raise RuntimeError(f'{name}: expected one running task, got {len(active)}')
        task=active[0]; tasks[name]=task['ID']; containers[name]=manager.client.containers.get(task['Status']['ContainerStatus']['ContainerID'])
    result['tasks']=tasks
    code,data=containers['steering'].exec_run(['python','-c',probe])
    if code: raise RuntimeError('internal status probe failed: '+data.decode(errors='replace'))
    result['apps']=json.loads(data)
    with urllib.request.urlopen(f'http://{host}:3800/v1/nodeb/states',timeout=3) as response: result['nodes']=json.load(response)
    with urllib.request.urlopen(f'http://{host}:8088/ric/v1/subscriptions',timeout=3) as response: result['subscriptions']=json.load(response)
    code,data=containers['dbaas'].exec_run(['redis-cli','EXISTS','{e2Manager},E2TInstance:'+host+':38000'])
    result['registration']=(code==0 and data.strip()==b'1')
    result['oom']={n:bool(c.attrs['State']['OOMKilled']) for n,c in containers.items()}
    result['meminfo']={line.split(':')[0]:int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemAvailable:', 'SwapFree:', 'SwapTotal:'))}
    result['pressure']={k:Path('/proc/pressure/'+k).read_text().strip() for k in ('cpu','memory','io')}
    result['swap_activity']={line.split()[0]:int(line.split()[1]) for line in Path('/proc/vmstat').read_text().splitlines() if line.startswith(('pswpin ', 'pswpout '))}
    result['host_safety_sample']=sample_host()
    result['ran_process']=RanManager().status()
    return result

while True:
    try: s=sample()
    except Exception as exc: s={'timestamp':datetime.now(timezone.utc).isoformat(),'elapsed_seconds':round(time.monotonic()-start,2),'error':str(exc)}
    samples.append(s)
    with (out/'stability-samples.jsonl').open('a') as f: f.write(json.dumps(s)+'\n')
    if time.monotonic()-start >= 600: break
    time.sleep(min(10,max(0,600-(time.monotonic()-start))))
first,last=samples[0],samples[-1]; problems=[]
if last['elapsed_seconds']<600: problems.append('duration shorter than 600 seconds')
if 'error' in first: problems.append('initial sample failed: '+first['error'])
for s in samples:
    if 'error' in s: problems.append('sample error: '+s['error']); continue
    if s['tasks']!=first.get('tasks'): problems.append('task replacement observed')
    if not s['registration']: problems.append('E2Term registration missing')
    if not s.get('ran_process'): problems.append('native gNB process unavailable')
    if not any(n.get('connectionStatus')=='CONNECTED' for n in s['nodes']): problems.append('E2 node disconnected')
    if len([x for x in s['subscriptions'] if x.get('Meid')=='gnbd_001_001_00019b_0']) != 1: problems.append('unexpected subscription count')
    if any(s['oom'].values()): problems.append('OOM observed')
    if not all(s['apps'][a].get('ready') for a in ('kpm','anomaly','prediction','steering')): problems.append('functional readiness missing')
    if 'apps' not in first: continue
    if s['apps']['kpm']['decode_errors'] != first['apps']['kpm']['decode_errors']: problems.append('new decode error')
    for n in ('anomaly','prediction','steering'):
        if s['apps'][n]['processing_error_count'] != first['apps'][n]['processing_error_count']: problems.append(n+' processing error')
        if s['apps'][n]['queue_size'] > s['apps'][n]['queue_capacity']: problems.append(n+' buffer exceeded capacity')
if 'apps' in last and 'apps' in first:
    for app,counter in (('kpm','decoded_indications'),('kpm','events_published'),('anomaly','output_count'),('prediction','output_count'),('steering','output_count')):
        if last['apps'][app][counter] <= first['apps'][app][counter]: problems.append(app+' '+counter+' did not increase')
host_samples=[s['host_safety_sample'] for s in samples if 'host_safety_sample' in s]
host_assessment=assess_host(host_samples)
if host_assessment['state'] != 'SAFE':
    problems.append('host safety assessment: '+host_assessment['state'])
summary={'result':'FAIL' if problems else 'PASS','duration_seconds':last['elapsed_seconds'],'sample_count':len(samples),'problems':sorted(set(problems)),
         'host_safety_assessment':host_assessment,'first':first,'last':last}
(out/'stability-verification.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({'result':summary['result'],'duration_seconds':summary['duration_seconds'],'problems':summary['problems']}))
sys.exit(bool(problems))
