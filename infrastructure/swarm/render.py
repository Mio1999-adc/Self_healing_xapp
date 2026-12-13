#!/usr/bin/env python3
"""Render singleton Swarm services for a host-routable RIC endpoint."""
import os
import sys
from pathlib import Path
import yaml
root=Path(__file__).resolve().parents[2]
out=root/'infrastructure/swarm'
import subprocess
host=os.environ.get('RIC_HOST_IP') or subprocess.check_output(['ip','-4','route','get','1.1.1.1'],text=True).split('src ')[1].split()[0]
source=root/'oran-sc-ric/ric/configs'
stack_only = '--stack-only' in sys.argv
if not stack_only:
 for name in ('e2term.conf','e2mgr.yaml','submgr.yaml','appmgr.yaml','rtmgr.yaml','routes.rtg'):
    data=(source/name).read_text()
    for n in (10,11,12,13,14,15,20): data=data.replace(f'10.0.2.{n}',host)
    if name in ('submgr.yaml','appmgr.yaml'): data=data.replace(host+':6379','dbaas:6379')
    if name=='routes.rtg': data=data.replace(f'{host}:4560;{host}:4561;{host}:4562',f'{host}:4562')
    (out/'configs'/name).write_text(data)
images={'e2term':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-e2:6.0.4','e2mgr':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-e2mgr:6.0.4','submgr':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-submgr:0.10.1','dbaas':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-dbaas:0.6.4','appmgr':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-appmgr:0.5.7','rtmgr':'rtmgr_sim:i-release','xapp':'self-healing-kpi-monitor:events-v2'}
commands={'e2term':['./e2','-p','config','-f','config.conf'],'e2mgr':['./main','-port=3800','-f','/opt/E2Manager/resources/configuration.yaml'],'submgr':['./submgr','-f','/opt/config/submgr-config.yaml'],'rtmgr':['/bin/sh','-c','exec ./main'],'dbaas':['redis-server','--loadmodule','/usr/local/libexec/redismodule/libredismodule.so','--appendonly','yes','--dir','/data']}
mounts={'e2term':[('e2term.conf','/opt/e2/config/config.conf'),('routes.rtg','/tmp/e2-routes.rtg')],'e2mgr':[('e2mgr.yaml','/opt/E2Manager/resources/configuration.yaml'),('routes.rtg','/opt/E2Manager/router.txt')],'submgr':[('submgr.yaml','/opt/config/submgr-config.yaml'),('routes.rtg','/opt/config/submgr-uta-rtg.rt')],'appmgr':[('appmgr.yaml','/opt/ric/config/appmgr.yaml'),('routes.rtg','/opt/ric/config/router.txt')],'rtmgr':[('rtmgr.yaml','/opt/rmsimulator/resources/configuration.yaml'),('routes.rtg','/opt/config/uta-rtg.rt')],'xapp':[('routes.rtg','/app/routes.rtg')]}
routes={'e2term':'/tmp/e2-routes.rtg','e2mgr':'/opt/E2Manager/router.txt','submgr':'/opt/config/submgr-uta-rtg.rt','appmgr':'/opt/ric/config/router.txt','rtmgr':'/opt/config/uta-rtg.rt','xapp':'/app/routes.rtg'}
ports={'e2mgr':[3800,3801],'submgr':[8088,4560],'rtmgr':[12020],'xapp':[4562,8092,18080]}
services={}
for name,image in images.items():
 env={'SYSTEM_NAME':'oran_sc_ric','CONTAINER_NAME':'ric_'+name,'HOST_NAME':'ric_'+name+'_host','POD_NAME':('rtmgr_pod' if name=='rtmgr' else name+'_pod'),'SERVICE_NAME':'ric_'+name+'_service','RMR_LOG_VLEVEL':'0','DBAAS_SERVICE_HOST':'dbaas','DBAAS_PORT_6379_TCP_ADDR':'dbaas','DBAAS_PORT_6379_TCP_PORT':'6379','DBAAS_PORT':'6379','DBAAS_IP':'dbaas','RIC_ID':'7b0000-000000/18'}
 if name in routes: env.update(RMR_SEED_RT=routes[name],RMR_SRC_ID=host)
 if name=='e2term':env.update(E2TERM_IP=host,print='1')
 if name=='submgr':env['CFG_FILE']='/opt/config/submgr-config.yaml'
 if name=='rtmgr':env['CFGFILE']='/cfg/rtmgr-config.yaml'
 if name=='xapp':env.update(XAPP_IP=host,SUB_MGR_URI='http://'+host+':8088/ric/v1',E2_STATE_URL='http://'+host+':3800/v1/nodeb/states',RMR_RTG_SVC='',PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION='python',HEALTH_PORT='18080',SUBSCRIPTION_JOURNAL='/var/lib/kpi-monitor/subscription.json')
 service={'image':image,'environment':env,'networks':['overlay'],'deploy':{'replicas':1,'update_config':{'parallelism':1,'order':'stop-first'},'restart_policy':{'condition':'on-failure','delay':'5s'}}}
 if name in commands: service['command']=commands[name]
 if name in mounts:service['volumes']=[f"{out/'configs'/src}:{dst}:ro" for src,dst in mounts[name]]
 if name=='e2term':service['user']=f'{os.getuid()}:0';service['volumes'].append(f"{out/'runtime/e2term-log'}:/opt/e2/log")
 if name=='dbaas':service['volumes']=['redis-data:/data']
 if name=='xapp':service['volumes'].append(f"{out/'runtime/kpi-state'}:/var/lib/kpi-monitor")
 if name in ports:service['ports']=[{'target':p,'published':p,'protocol':'tcp','mode':'host'} for p in ports[name]]
 if name=='e2term':service['ports']=[{'target':36421,'published':36421,'protocol':'sctp','mode':'host'},{'target':38000,'published':38000,'protocol':'tcp','mode':'host'}]
 services[name]=service
for name, image, inputs in (
    ('anomaly', 'self-healing-anomaly:research-v3', 'http://ricresearch_xapp:18080/events'),
    ('prediction', 'self-healing-prediction:research-v3', 'http://ricresearch_xapp:18080/events'),
    ('steering', 'self-healing-steering:research-v4', 'http://ricresearch_anomaly:8080/events,http://ricresearch_prediction:8080/events'),
):
 services[name]={'image':image, 'environment':{'INPUT_URLS':inputs}, 'networks':['overlay'],
     'labels':{'project':'self-healing-ric'},
     'deploy':{'replicas':1, 'update_config':{'parallelism':1,'order':'stop-first'},
         'restart_policy':{'condition':'on-failure','delay':'5s'},
         'resources':{'limits':{'cpus':'0.30','memory':'128M'}}},
     'logging':{'driver':'json-file','options':{'max-size':'10m','max-file':'2'}},
     'healthcheck':{'test':['CMD','python','-c',"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=2)"],
                    'interval':'30s','timeout':'5s','retries':3,'start_period':'15s'}}
stack={'version':'3.8','services':services,'networks':{'host':{'external':True,'name':'host'},'overlay':{'external':True,'name':'ric-research-overlay'}},'volumes':{'redis-data':{}}}
(out/'stack.yaml').write_text(yaml.safe_dump(stack,sort_keys=False))
if not stack_only:
 base=(root/'configs/ran/gnb-kubernetes.yaml').read_text().replace('addr: 192.168.49.2','addr: '+host).replace('bind_addr: 192.168.49.1','bind_addr: '+host).replace('port: 31422','port: 36421')
 (root/'configs/ran/gnb-swarm.yaml').write_text(base)
print('Rendered Swarm stack for',host)
