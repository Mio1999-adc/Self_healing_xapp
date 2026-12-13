#!/usr/bin/env python3
"""Verify a managed native gNB exits cleanly after real KPM is received."""
import datetime, json, os, pathlib, signal, subprocess, sys, time
root=pathlib.Path(__file__).resolve().parents[1]
out=pathlib.Path(os.environ.get('EVIDENCE_DIR',root/'results/ric-infrastructure/gnb-shutdown'))
out.mkdir(parents=True,exist_ok=True)
k=['docker','exec','minikube','/var/lib/minikube/binaries/v1.35.1/kubectl','--request-timeout=10s','--kubeconfig=/var/lib/minikube/kubeconfig','-n','ric-xapps','exec','deployment/ric-xapp','--','python','-c','import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8080/status",timeout=3).read().decode())']
def health(): return json.loads(subprocess.check_output(k,timeout=15,stderr=subprocess.DEVNULL))
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
report={'started_at':now(),'status':'FAIL'}; proc=None
try:
 if subprocess.run(['pgrep','-x','gnb'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode == 0:
  raise RuntimeError('A native gNB is already running; stop it explicitly before this test')
 baseline=health(); report['baseline']=baseline
 with (out/'gnb-shutdown.log').open('w') as log:
  proc=subprocess.Popen([str(root/'srsRAN_Project/build/apps/gnb/gnb'),'-c',str(root/'configs/ran/gnb-kubernetes.yaml')],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  report['pid']=proc.pid
  end=time.monotonic()+180
  while time.monotonic()<end:
   if proc.poll() is not None:raise RuntimeError('gNB exited before validation: '+str(proc.returncode))
   try:
    current=health()
    if current.get('ready') and current.get('decoded_indications',0)>baseline.get('decoded_indications',0):
     report['before_shutdown']=current; break
   except (subprocess.SubprocessError,ValueError):pass
   time.sleep(3)
  else:raise TimeoutError('No new decoded KPM within 180 seconds')
  report['signal_at']=now();proc.send_signal(signal.SIGINT)
  try: report['exit_code']=proc.wait(timeout=40)
  except subprocess.TimeoutExpired:
   proc.kill();proc.wait();raise TimeoutError('gNB did not exit within 40 seconds')
  if report['exit_code']!=0:raise RuntimeError('gNB exit code '+str(report['exit_code']))
  report['status']='PASS'
except Exception as exc:report['error']=str(exc)
finally:
 if proc is not None and proc.poll() is None:
  proc.send_signal(signal.SIGTERM)
  try:proc.wait(timeout=20)
  except subprocess.TimeoutExpired:proc.kill();proc.wait()
 report['finished_at']=now();(out/'gnb-shutdown.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
sys.exit(report['status']!='PASS')
