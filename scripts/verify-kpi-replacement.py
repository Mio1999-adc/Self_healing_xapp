#!/usr/bin/env python3
"""Replace only the allowlisted KPI Pod and observe functional recovery."""
import datetime, importlib.util, json, os, pathlib, subprocess, time
root=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('backend', root/'platform/backend/orchestration/kubernetes_client.py')
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
b=m.KubernetesBackend({('ric-xapps','ric-xapp')}); ns='ric-xapps'; name='ric-xapp'
k=['docker','exec','minikube','/var/lib/minikube/binaries/v1.35.1/kubectl','--request-timeout=10s','--kubeconfig=/var/lib/minikube/kubeconfig','-n',ns]
def stamp(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def pods(): return [p for p in b.list_pods(ns).items if (p.metadata.labels or {}).get('app')==name and not p.metadata.deletion_timestamp]
def identity(p):
 cs=p.status.container_statuses or []
 return {'name':p.metadata.name,'uid':p.metadata.uid,'container_id':cs[0].container_id if cs else None,'created_at':str(p.metadata.creation_timestamp)}
def health(p):
 cmd=k+['exec',p.metadata.name,'--','python','-c','import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8080/status",timeout=2).read().decode())']
 return json.loads(subprocess.check_output(cmd,stderr=subprocess.DEVNULL,timeout=12))
report={'started_at':stamp(),'status':'FAIL'}
path=pathlib.Path(os.environ.get('EVIDENCE_DIR', root/'results/ric-infrastructure/lifecycle'))/'kpi-replacement.json'
path.parent.mkdir(parents=True,exist_ok=True)
try:
 old=pods()
 if len(old)!=1: raise RuntimeError('Expected exactly one current KPI Pod')
 old=old[0]; report['old_pod']=identity(old); report['old_health']=health(old)
 if not report['old_health']['ready']: raise RuntimeError('KPI monitor is not ready before replacement')
 start=time.monotonic(); report['operation_at']=stamp(); b.replace_owned_pod(ns,name,old.metadata.name)
 first=None
 while time.monotonic()-start < 150:
  current=[p for p in pods() if p.metadata.uid!=old.metadata.uid]
  if current:
   p=current[0]
   if 'new_pod' not in report: report['new_pod']=identity(p); report['new_observed_seconds']=round(time.monotonic()-start,2)
   try:
    h=health(p)
    if h.get('ready') and h.get('decoded_indications',0)>0:
     if first is None:
      first=h; report['first_ready_at']=stamp(); report['first_ready_seconds']=round(time.monotonic()-start,2); report['first_health']=h
     elif h['decoded_indications']>first['decoded_indications']:
      report['sustained_at']=stamp(); report['sustained_seconds']=round(time.monotonic()-start,2); report['sustained_health']=h; report['new_pod']=identity(p); report['status']='PASS'; break
   except (subprocess.SubprocessError, ValueError): pass
  time.sleep(2)
 if report['status']!='PASS': raise TimeoutError('No sustained decoded KPI recovery within 150 seconds')
except Exception as exc: report['error']=str(exc)
report['finished_at']=stamp(); path.write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2)); raise SystemExit(report['status']!='PASS')
