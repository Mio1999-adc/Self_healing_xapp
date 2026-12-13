#!/usr/bin/env python3
"""Capture configured relationships and evidence-backed live service IDs."""
import json
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orchestration.service_registry import snapshot
from ran_manager.process_manager import RanManager

if len(sys.argv)!=3: raise SystemExit('usage: capture-research-registry.py TRACE.json OUTPUT.json')
trace=json.loads(Path(sys.argv[1]).read_text())
k,a,p,s=(trace[n] for n in ('measurement','anomaly','prediction','steering'))
links=[('xapp:kpi-monitor:001','xapp:anomaly-detection:001',a.get('source_measurement_event_id')==k.get('event_id')),
       ('xapp:kpi-monitor:001','xapp:load-prediction:001',p.get('source_measurement_event_id')==k.get('event_id')),
       ('xapp:anomaly-detection:001','xapp:traffic-steering:001',s.get('anomaly_result_id')==a.get('result_id')),
       ('xapp:load-prediction:001','xapp:traffic-steering:001',s.get('prediction_result_id')==p.get('result_id'))]
services=snapshot()
dependencies=[{'source':a,'target':b,'direction':'provider_to_consumer',
               'configured':True,'observed':ok,'evidence':'matched live event identifiers' if ok else None}
              for a,b,ok in links]
for name, config in (('submgr','submgr.yaml'),('appmgr','appmgr.yaml')):
    dependencies.append({'source':'ric:dbaas:001','target':'ric:'+name+':001',
                         'direction':'provider_to_consumer','relation':'redis',
                         'configured':True,'observed':None,
                         'evidence':'infrastructure/swarm/configs/'+config})
for service in services:
    dependencies.append({'source':'host:'+socket.gethostname(),'target':service['logical_id'],
                         'relation':'shared_host_runtime','configured':True,
                         'observed':bool(service.get('swarm_task_id') and service.get('container_id')),
                         'evidence':'Swarm task and container identities'})
gnb=RanManager().status()
dependencies.append({'source':'host:'+socket.gethostname(),'target':'ran:gnb:001',
                     'relation':'shared_host_runtime','configured':True,
                     'observed':bool(gnb),'evidence':'managed native process identity'})
result={'captured_at':datetime.now(timezone.utc).isoformat(),'host':socket.gethostname(),
        'native_gnb':{'logical_id':'ran:gnb:001','runtime':gnb},'services':services,
        'dependencies':dependencies, 'trace_file':str(Path(sys.argv[1]).resolve())}
Path(sys.argv[2]).write_text(json.dumps(result,indent=2)+'\n')
