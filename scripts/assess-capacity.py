#!/usr/bin/env python3
"""Record bounded, measured host and owned-workload resource observations."""
import datetime,json,os,pathlib,subprocess,time
root=pathlib.Path(__file__).resolve().parents[1]; out=pathlib.Path(os.environ.get('EVIDENCE_DIR',root/'results/ric-infrastructure/capacity'));out.mkdir(parents=True,exist_ok=True)
def run(args):
 try:
  p=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
  return {'command':args,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
 except (OSError,subprocess.TimeoutExpired) as e:return {'command':args,'error':str(e)}
k=['docker','exec','minikube','/var/lib/minikube/binaries/v1.35.1/kubectl','--request-timeout=10s','--kubeconfig=/var/lib/minikube/kubeconfig']
report={'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat()}
report['host']=run(['free','-h']); report['vmstat']=run(['vmstat','1','6']);report['pressure']={x:pathlib.Path('/proc/pressure/'+x).read_text() for x in ('cpu','memory','io')}
report['node']=run(k+['describe','node','minikube']); report['gnb']=run(['ps','-C','gnb','-o','pid,stat,etime,%cpu,rss,args'])
report['cluster']=run(['docker','stats','--no-stream','--format','{{.Name}} {{.CPUPerc}} {{.MemUsage}}','minikube'])
report['workloads']={}
for ns in ('near-rt-ric','ric-xapps'):
 r=run(['docker','exec','minikube','docker','ps','--filter','label=io.kubernetes.pod.namespace='+ns,'--format','{{.ID}} {{.Names}}'])
 if r.get('returncode')!=0: report['workloads'][ns]=r;continue
 ids=[line.split()[0] for line in r['stdout'].splitlines() if 'k8s_POD_' not in line]
 report['workloads'][ns]=run(['docker','exec','minikube','docker','stats','--no-stream','--format','{{.Name}} {{.CPUPerc}} {{.MemUsage}}']+ids) if ids else {'error':'No owned workload containers found'}
report['limitation']='Snapshots are not a guarantee of future headroom or supported multi-node scaling; shared-workload and I/O pressure must be assessed during experiments.'
path=out/'capacity.json';path.write_text(json.dumps(report,indent=2)+'\n');print(path)
