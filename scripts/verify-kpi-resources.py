#!/usr/bin/env python3
"""Change only KPI resources, verify KPM, and restore the original spec."""
import datetime, importlib.util, json, os, pathlib, subprocess, time
root=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('backend',root/'platform/backend/orchestration/kubernetes_client.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
b=m.KubernetesBackend({('ric-xapps','ric-xapp')}); ns='ric-xapps'; name='ric-xapp'
k=['docker','exec','minikube','/var/lib/minikube/binaries/v1.35.1/kubectl','--request-timeout=10s','--kubeconfig=/var/lib/minikube/kubeconfig','-n',ns]
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def pod():
 p=[p for p in b.list_pods(ns).items if (p.metadata.labels or {}).get('app')==name and not p.metadata.deletion_timestamp]
 return p[0] if len(p)==1 else None
def wait_ready(old_uid):
 start=time.monotonic()
 while time.monotonic()-start<180:
  p=pod()
  if p and p.metadata.uid!=old_uid:
   try:
    out=subprocess.check_output(k+['exec',p.metadata.name,'--','python','-c','import urllib.request;print(urllib.request.urlopen("http://127.0.0.1:8080/status",timeout=2).read().decode())'],stderr=subprocess.DEVNULL,timeout=12)
    h=json.loads(out)
    if h['ready'] and h['decoded_indications']>0:return {'pod':p.metadata.name,'uid':p.metadata.uid,'seconds':round(time.monotonic()-start,2),'health':h,'at':now()}
   except (subprocess.SubprocessError,ValueError): pass
  time.sleep(2)
 raise TimeoutError('new KPI Pod did not become functional')
report={'started_at':now(),'status':'FAIL'}; path=pathlib.Path(os.environ.get('EVIDENCE_DIR',root/'results/ric-infrastructure/lifecycle'))/'kpi-resources.json'; path.parent.mkdir(parents=True,exist_ok=True)
dep=b.apps.read_namespaced_deployment(name,ns); original=dep.spec.template.spec.containers[0].resources
try:
 old=pod()
 if not old:raise RuntimeError('Expected one KPI Pod')
 report['original_uid']=old.metadata.uid; report['original_resources']=original.to_dict()
 b.update_container_resources(ns,name,'xapp',{'cpu':'60m','memory':'96Mi'},{'cpu':'1000m','memory':'1024Mi'})
 report['changed']=wait_ready(old.metadata.uid)
except Exception as exc:
 report['error']=str(exc)
finally:
 b.apps.patch_namespaced_deployment(name,ns,{'spec':{'template':{'spec':{'containers':[{'name':'xapp','resources':original.to_dict()}]}}}})
 report['restore_submitted_at']=now()
try:
 previous=report.get('changed',{}).get('uid')
 if previous:report['restored']=wait_ready(previous); report['status']='PASS'
except Exception as exc: report['error']=str(exc)
report['finished_at']=now();path.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));raise SystemExit(report['status']!='PASS')
