#!/usr/bin/env python3
"""Run the existing controlled shutdown/startup once, with bounded evidence."""
import json
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(1,str(ROOT/'platform/backend'))
from resources.host_safety import observe

if len(sys.argv)!=2: raise SystemExit('usage: verify-swarm-environment-restart.py OUTPUT.json')
out=Path(sys.argv[1]);out.parent.mkdir(parents=True,exist_ok=True)
samples,safety=observe(65,5)
report={'result':'BLOCKED','safety':safety,'safety_samples':samples,
        'started_at':datetime.now(timezone.utc).isoformat(),'steps':[]}
if safety['state']!='SAFE':
    out.write_text(json.dumps(report,indent=2)+'\n');raise SystemExit('Unsafe resource state; no change made')
report['result']='FAIL';out.write_text(json.dumps(report,indent=2)+'\n')
for name,cmd,timeout in [('shutdown',['bash',str(ROOT/'scripts/stop-swarm-ric.sh')],600),
                         ('startup',['bash',str(ROOT/'scripts/start-swarm-integrated.sh')],900)]:
    start=time.monotonic(); step={'name':name,'started_at':datetime.now(timezone.utc).isoformat()}
    try:
        proc=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout)
        step.update(returncode=proc.returncode,output=proc.stdout[-30000:])
    except subprocess.TimeoutExpired as exc:
        data=exc.stdout or b''
        step.update(error='timeout',output=data.decode(errors='replace')[-30000:] if isinstance(data,bytes) else data[-30000:])
    step['elapsed_seconds']=round(time.monotonic()-start,2);report['steps'].append(step)
    out.write_text(json.dumps(report,indent=2)+'\n')
    if step.get('returncode')!=0:
        report['error']=name+' failed or timed out; inspect actual state before any manual recovery'
        break
else:
    report['result']='STARTUP_COMMANDS_PASSED_FUNCTIONAL_EVIDENCE_REQUIRED'
report['finished_at']=datetime.now(timezone.utc).isoformat();out.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'result':report['result'],'error':report.get('error')}))
sys.exit(report['result']!='STARTUP_COMMANDS_PASSED_FUNCTIONAL_EVIDENCE_REQUIRED')
