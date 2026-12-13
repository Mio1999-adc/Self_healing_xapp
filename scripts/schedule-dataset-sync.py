#!/usr/bin/env python3
"""Run bounded, noninteractive dataset synchronization if resources permit."""
import fcntl
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT)); sys.path.insert(1,str(ROOT/'platform/backend'))
from resources.host_safety import sample
from data_pipeline.synchronization.inventory import validate_inventory

HOST=os.environ.get('DATASET_SYNC_HOST','')
SSH=['ssh','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8','-o','ConnectionAttempts=1',HOST]
REV='8b6c06a7a15bcecdbf70b611a13b789c5925dc17'
RUNTIME=ROOT/'.runtime'/'dataset-sync'; RUNTIME.mkdir(parents=True,exist_ok=True)
STATUS=RUNTIME/'status.json'


def status(state,reason,**extra):
    value={'timestamp':datetime.now(timezone.utc).isoformat(),'state':state,'reason':reason,**extra}
    temp=STATUS.with_suffix('.tmp');temp.write_text(json.dumps(value,indent=2)+'\n');os.replace(temp,STATUS)
    print(json.dumps(value),flush=True)


def ssh(command):
    return subprocess.run([*SSH,command],check=True,text=True,capture_output=True,timeout=20).stdout


def remote_space_required(total_bytes,available_bytes,transfer_bytes):
    # Preserve at least 5% or 20 GiB, whichever is larger, after a full transfer.
    reserve=max(20*1024**3,math.ceil(total_bytes*0.05))
    return available_bytes >= reserve + transfer_bytes, reserve


def check_remote(transfer_bytes):
    lines=ssh('df -Pk "$HOME"').strip().splitlines()
    fields=lines[-1].split()
    if len(fields)<6: raise ValueError('Cannot parse remote disk availability')
    total,available=int(fields[-5])*1024,int(fields[-3])*1024
    ok,reserve=remote_space_required(total,available,transfer_bytes)
    if not ok: raise RuntimeError(f'Server home free space {available} bytes is below reserve {reserve} plus transfer size {transfer_bytes}')
    return {'total_bytes':total,'available_bytes':available,'reserve_bytes':reserve}


def remote_transfer_plan(remote_path,inventory):
    """Inspect only inventory paths; existing conflicts are never replaced."""
    code='''import hashlib,json,pathlib,sys
root=pathlib.Path.home()/sys.argv[1]
inv=json.load(sys.stdin); missing=[]; conflicts=[]; verified=0
for item in inv['files']:
 name=item['path']; parts=name.split('/')
 if not name or name.startswith('/') or chr(92) in name or any(p in ('','.','..') for p in parts): raise ValueError('Unsafe inventory path')
 path=root
 for part in parts:
  path=path/part
  if path.is_symlink(): raise ValueError('Destination path contains symlink')
 if not path.exists(): missing.append(item); continue
 if not path.is_file() or path.stat().st_size!=item['size']: conflicts.append(name); continue
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 if h.hexdigest()!=item['sha256']:conflicts.append(name)
 else:verified+=1
print(json.dumps({'missing_files':len(missing),'missing_bytes':sum(x['size'] for x in missing),'largest_missing_bytes':max((x['size'] for x in missing),default=0),'verified_files':verified,'conflicts':conflicts}))
'''
    # The fixed program is transported with -c; data travels separately on stdin.
    import shlex
    result=subprocess.run([*SSH,'python3 -c '+shlex.quote(code)+' '+shlex.quote(remote_path)],
                          input=json.dumps(inventory),text=True,capture_output=True,timeout=900)
    if result.returncode:raise RuntimeError('Server inventory inspection failed: '+result.stderr.strip()[-500:])
    return json.loads(result.stdout)


def verify_remote(remote_path,inventory_hash):
    # Fixed paths and hash are supplied by this program, not arbitrary shell input.
    code='''import hashlib,json,pathlib,sys
root=pathlib.Path.home()/sys.argv[1]
expected=sys.argv[2]
manifest=root/('dataset-inventory-'+expected+'.json')
inv=json.loads(manifest.read_text())
body={k:inv[k] for k in ('schema_version','dataset','source_version','files')}
actual=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()
if actual!=expected or inv.get('inventory_sha256')!=expected: raise ValueError('Inventory checksum mismatch')
for item in inv['files']:
 name=item['path']; parts=name.split('/')
 if not name or name.startswith('/') or any(x in ('','.','..') for x in parts) or chr(92) in name: raise ValueError('Unsafe member')
 path=root
 for part in parts:
  path=path/part
  if path.is_symlink(): raise ValueError('Symbolic link in path')
 if not path.is_file() or path.stat().st_size!=item['size']: raise ValueError('Missing or wrong size: '+name)
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1048576),b''): h.update(block)
 if h.hexdigest()!=item['sha256']: raise ValueError('Checksum mismatch: '+name)
print(len(inv['files']))
'''
    result=subprocess.run([*SSH,'python3 - '+remote_path+' '+inventory_hash],input=code,text=True,
                          capture_output=True,timeout=900)
    if result.returncode:raise RuntimeError('Server checksum verification failed: '+result.stderr.strip()[-500:])
    return int(result.stdout.strip())


def safety_reason(current,previous=None):
    if current['memory_available_bytes'] < 3*1024**3:return 'desktop available memory below 3 GiB'
    if current['disk_free_bytes'] < 5*1024**3:return 'desktop free disk space below 5 GiB'
    if current['pressure']['memory']['full']['avg10'] >= 1:return 'desktop memory pressure at or above 1%'
    if current['pressure']['io']['full']['avg10'] >= 10:return 'desktop I/O pressure at or above 10%'
    if previous:
        dt=current['monotonic']-previous['monotonic']
        if dt<=0:return 'invalid host observation interval'
        if current['oom_kills_since_boot']>previous['oom_kills_since_boot']:return 'new desktop OOM kill'
        rate=max(0,current['swap_out_pages']-previous['swap_out_pages'])*current['page_size']/dt
        if rate > 1024**2:return 'desktop swap-out above 1 MiB/s'
    return None


def run_one(inventory,source,remote_path):
    inv=validate_inventory(json.loads(inventory.read_text()))
    plan=remote_transfer_plan(remote_path,inv)
    if plan['conflicts']:raise RuntimeError('Server contains conflicting dataset files: '+', '.join(plan['conflicts'][:5]))
    # Rsync --partial may temporarily retain a partial copy: reserve the full
    # missing size plus the largest missing file for in-flight replacement.
    expected=plan['missing_bytes']+plan['largest_missing_bytes']
    remote=check_remote(expected)
    # Paths are fixed in this program, not taken from inventory content.
    ssh('mkdir -p "$HOME/'+remote_path+'"')
    destination=HOST+':~/'+remote_path+'/'
    env={**os.environ,'RSYNC_RSH':'ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 -o ConnectionAttempts=1',
         'DATASET_RSYNC_BWLIMIT_KIB':'2048'}
    command=['nice','-n','10','ionice','-c','3',str(ROOT/'scripts/sync-dataset-rsync.sh'),'--apply',
             '--inventory',str(inventory),'--source',str(source),'--destination',destination]
    status('RUNNING','resource checks passed',dataset=inv['dataset'],remote_space=remote,transfer_plan=plan)
    process=subprocess.Popen(command,cwd=ROOT,env=env,start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    previous=sample();start=time.monotonic();last_remote=start
    try:
        while process.poll() is None:
            time.sleep(5)
            current=sample();reason=safety_reason(current,previous);previous=current
            if reason:raise RuntimeError(reason)
            if time.monotonic()-start>3600:raise RuntimeError('transfer exceeded one-hour limit')
            if time.monotonic()-last_remote>=60:
                check_remote(0);last_remote=time.monotonic()
    except Exception:
        if process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL);process.wait()
        raise
    if process.returncode:raise RuntimeError(f'Dataset transfer stopped with exit code {process.returncode}; destination not verified')
    verified=verify_remote(remote_path,inv['inventory_sha256'])
    return {'dataset':inv['dataset'],'inventory_sha256':inv['inventory_sha256'],'transfer':'completed',
            'destination_verification':'PASS','verified_files':verified}


def main():
    with (RUNTIME/'lock').open('w') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:print('Dataset synchronization already active');return 0
        try:
            if not HOST or any(c.isspace() for c in HOST) or HOST.startswith('-'):
                raise ValueError('Configure DATASET_SYNC_HOST in the local environment file')
            initial=sample(); reason=safety_reason(initial)
            if reason:raise RuntimeError(reason)
            tasks=[(ROOT/'results/portable-research/rcaeval-inventory.json',ROOT/'datasets/raw/rcaeval'/REV,
                    'Self_healing_xApp/data/raw/rcaeval/'+REV)]
            ric_inventory=ROOT/'datasets/ric-fault/accepted-inventory.json'
            if ric_inventory.exists():
                tasks.append((ric_inventory,ROOT/'datasets/ric-fault/raw','Self_healing_xApp/data/raw/ric-fault'))
            results=[run_one(*task) for task in tasks]
            status('VERIFIED','rsync and destination checksum verification completed',datasets=results)
            return 0
        except Exception as exc:
            status('PAUSED',str(exc));return 1

if __name__=='__main__':sys.exit(main())
