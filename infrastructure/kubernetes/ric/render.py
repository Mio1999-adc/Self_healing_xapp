#!/usr/bin/env python3
"""Render the lightweight RIC service set for the existing Minikube test cluster."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[3]
configs = ROOT / 'oran-sc-ric/ric/configs'
ips = {'e2term':'10.107.0.10', 'e2mgr':'10.107.0.11', 'dbaas':'10.107.0.12', 'submgr':'10.107.0.13', 'appmgr':'10.107.0.14', 'rtmgr':'10.107.0.15', 'xapp':'10.107.0.20'}
replacements = {'10.0.2.'+str(i):ips[name] for i,name in [(10,'e2term'),(11,'e2mgr'),(12,'dbaas'),(13,'submgr'),(14,'appmgr'),(15,'rtmgr'),(20,'xapp')]}
def translated(filename):
    content = (configs / filename).read_text()
    for a,b in replacements.items(): content=content.replace(a,b)
    if filename == 'routes.rtg':
        content = content.replace(ips['xapp']+':4560;'+ips['xapp']+':4561;'+ips['xapp']+':4562', ips['xapp']+':4562')
    return content

data = {name:translated(name) for name in ('e2term.conf','e2mgr.yaml','submgr.yaml','appmgr.yaml','rtmgr.yaml','routes.rtg')}
objects = [{'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'ric-config','namespace':'near-rt-ric'},'data':data},
           {'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'ric-routes','namespace':'ric-xapps'},'data':{'routes.rtg':data['routes.rtg']}}]
services = {
'e2term':[('sctp',36421,'SCTP',31422),('rmr',38000,'TCP',None)],
'e2mgr':[('http',3800,'TCP',None),('rmr',3801,'TCP',None)],
'dbaas':[('redis',6379,'TCP',None)],
'submgr':[('api',8088,'TCP',None),('rmr',4560,'TCP',None)],
'appmgr':[('http',8080,'TCP',None)],
'rtmgr':[('http',12020,'TCP',None)],
'xapp':[('rmr',4562,'TCP',None),('callback',8092,'TCP',None),('health',8080,'TCP',None)]}
for name, ports in services.items():
    ns='ric-xapps' if name=='xapp' else 'near-rt-ric'
    p=[]
    for label,number,proto,nodeport in ports:
        x={'name':label,'port':number,'targetPort':number,'protocol':proto}
        if nodeport:x['nodePort']=nodeport
        p.append(x)
    sp={'clusterIP':ips[name],'selector':{'app':'ric-'+name},'ports':p}
    # RMR must reach the xApp before its indication-based readiness can pass.
    if name=='xapp':sp['publishNotReadyAddresses']=True
    if name=='e2term':sp['type']='NodePort'
    objects.append({'apiVersion':'v1','kind':'Service','metadata':{'name':'ric-'+name,'namespace':ns},'spec':sp})

images={'e2term':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-e2:6.0.4',
'e2mgr':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-e2mgr:6.0.4',
'submgr':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-submgr:0.10.1',
'dbaas':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-dbaas:0.6.4',
'appmgr':'nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-appmgr:0.5.7',
'rtmgr':'rtmgr_sim:i-release','xapp':'self-healing-kpi-monitor:corrective2'}
commands={'e2term':['./e2','-p','config','-f','config.conf'], 'e2mgr':['./main','-port=3800','-f','/opt/E2Manager/resources/configuration.yaml'], 'rtmgr':['/bin/sh','-c','exec ./main'], 'dbaas':['redis-server','--loadmodule','/usr/local/libexec/redismodule/libredismodule.so']}
mounts={'e2term':[('e2term.conf','/opt/e2/config/config.conf'),('routes.rtg','/tmp/e2-routes.rtg')],
'e2mgr':[('e2mgr.yaml','/opt/E2Manager/resources/configuration.yaml'),('routes.rtg','/opt/E2Manager/router.txt')],
'submgr':[('submgr.yaml','/opt/config/submgr-config.yaml'),('routes.rtg','/opt/config/submgr-uta-rtg.rt')],
'appmgr':[('appmgr.yaml','/opt/ric/config/appmgr.yaml'),('routes.rtg','/opt/ric/config/router.txt')],
'rtmgr':[('rtmgr.yaml','/opt/rmsimulator/resources/configuration.yaml'),('routes.rtg','/opt/config/uta-rtg.rt')],
'xapp':[('routes.rtg','/app/routes.rtg')]}
routes={'e2term':'/tmp/e2-routes.rtg','e2mgr':'/opt/E2Manager/router.txt','submgr':'/opt/config/submgr-uta-rtg.rt','appmgr':'/opt/ric/config/router.txt','rtmgr':'/opt/config/uta-rtg.rt','xapp':'/app/routes.rtg'}
for name in images:
    ns='ric-xapps' if name=='xapp' else 'near-rt-ric'
    env={'SYSTEM_NAME':'oran_sc_ric','CONTAINER_NAME':'ric_'+name,'HOST_NAME':'ric_'+name+'_host','POD_NAME':('rtmgr_pod' if name=='rtmgr' else name+'_pod'),'SERVICE_NAME':'ric_'+name+'_service','RMR_LOG_VLEVEL':'0','DBAAS_SERVICE_HOST':ips['dbaas'],'DBAAS_PORT_6379_TCP_ADDR':ips['dbaas'],'DBAAS_PORT_6379_TCP_PORT':'6379','DBAAS_PORT':'6379','DBAAS_IP':ips['dbaas'],'RIC_ID':'7b0000-000000/18'}
    if name in routes: env.update(RMR_SEED_RT=routes[name],RMR_SRC_ID=ips[name])
    if name=='submgr': env.update(CFG_FILE='/opt/config/submgr-config.yaml')
    if name=='e2term': env.update(E2TERM_IP=ips[name],print='1')
    if name=='rtmgr': env.update(CFGFILE='/cfg/rtmgr-config.yaml')
    if name=='xapp': env.update(XAPP_IP=ips['xapp'],SUB_MGR_URI='http://'+ips['submgr']+':8088/ric/v1',E2_STATE_URL='http://'+ips['e2mgr']+':3800/v1/nodeb/states',RMR_RTG_SVC='',PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION='python')
    container={'name':name,'image':images[name],'imagePullPolicy':'Never','env':[{'name':k,'value':v} for k,v in env.items()], 'resources':{'requests':{'cpu':'50m','memory':'96Mi'},'limits':{'cpu':'1000m','memory':'1Gi'}}}
    if name in commands:container['command']=commands[name]
    if name=='submgr': container['args']=['-f','/opt/config/submgr-config.yaml']
    if name in mounts: container['volumeMounts']=[{'name':'config','mountPath':path,'subPath':key,'readOnly':True} for key,path in mounts[name]]
    if name=='e2term': container['volumeMounts'].append({'name':'e2term-log','mountPath':'/opt/e2/log'})
    if name=='xapp':
        container['livenessProbe']={'httpGet':{'path':'/healthz','port':8080},'initialDelaySeconds':20,'periodSeconds':10}
        container['readinessProbe']={'httpGet':{'path':'/readyz','port':8080},'initialDelaySeconds':10,'periodSeconds':5}
    podspec={'containers':[container]}
    # Separate UIDs avoid exhausting the shared per-user inotify instance quota.
    service_uids = {'e2term': 11010, 'e2mgr': 11011, 'submgr': 11013, 'appmgr': 11014}
    if name in service_uids:
        podspec['securityContext'] = {'runAsUser': service_uids[name], 'runAsGroup': 0}
    if name=='e2term':podspec['securityContext']['fsGroup']=11010
    if name in mounts:podspec['volumes']=[{'name':'config','configMap':{'name':'ric-routes' if name=='xapp' else 'ric-config'}}]
    if name=='e2term':podspec['volumes'].append({'name':'e2term-log','emptyDir':{}})
    deployment_spec={'replicas':1,'selector':{'matchLabels':{'app':'ric-'+name}},'template':{'metadata':{'labels':{'app':'ric-'+name}},'spec':podspec}}
    # E2Term and the collector each own one static RMR identity. Overlapping
    # revisions can route traffic to, or deregister, the wrong instance.
    if name in ('e2term','xapp'): deployment_spec['strategy']={'type':'Recreate'}
    objects.append({'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'ric-'+name,'namespace':ns},'spec':deployment_spec})

print(yaml.safe_dump_all(objects,sort_keys=False))
