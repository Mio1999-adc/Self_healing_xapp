#!/usr/bin/env python3
"""Start or stop only the locally managed read-only research API."""
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'platform/backend'))
from resources.host_safety import observe

runtime=ROOT/'.runtime';runtime.mkdir(exist_ok=True)
record=runtime/'research-api.json'; logfile=runtime/'research-api.log'
generation=runtime/'research-api-stop-generation'
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()

def identity(pid):
    try:
        proc=Path('/proc')/str(pid)
        stat=(proc/'stat').read_text(); start=stat[stat.rfind(')')+2:].split()[19]
        cmd=(proc/'cmdline').read_bytes().split(b'\0')
        if b'uvicorn' not in cmd or b'main:app' not in cmd or str(ROOT/'platform/backend').encode() not in cmd:
            return None
        return {'pid':pid,'start_ticks':start,'boot_id':boot}
    except (OSError,IndexError): return None

def status():
    try: saved=json.loads(record.read_text()); current=identity(int(saved['pid']))
    except (OSError,ValueError,KeyError): return None
    return current if current==saved else None

if len(sys.argv)!=2 or sys.argv[1] not in ('start','stop','status'):
    raise SystemExit('usage: manage-backend.py {start|stop|status}')
with (runtime/'research-api.lock').open('a') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    action=sys.argv[1]; current=status()
    if action=='status': print(json.dumps({'state':'RUNNING' if current else 'STOPPED','identity':current}));sys.exit(0)
    if action=='stop':
        generation.write_text(str(time.time_ns()))
        if not current: print('Not running');sys.exit(0)
        os.kill(current['pid'],signal.SIGTERM)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline and status(): time.sleep(.2)
        if status(): raise SystemExit('API did not exit; no force signal sent')
        record.unlink(missing_ok=True);print('Stopped');sys.exit(0)
    if current: print(json.dumps(current));sys.exit(0)
    start_generation=generation.read_text() if generation.exists() else ''
    # Do not prevent status or stop while the read-only observation runs.
    fcntl.flock(lock,fcntl.LOCK_UN)
    samples,result=observe(65,5)
    (runtime/'research-api-resource-precheck.json').write_text(json.dumps({'samples':samples,'assessment':result},indent=2)+'\n')
    if result['state']!='SAFE': raise SystemExit('Resource check blocked API startup: '+result['state'])
    fcntl.flock(lock,fcntl.LOCK_EX)
    if (generation.read_text() if generation.exists() else '') != start_generation:
        raise SystemExit('API startup cancelled by a stop request')
    current=status()
    if current: print(json.dumps(current));sys.exit(0)
    try:
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',8765))
    except OSError as exc:
        raise SystemExit('Local API port is unavailable; no process started: '+str(exc))
    exe=ROOT/'.runtime/swarm-venv/bin/python'
    with logfile.open('ab',buffering=0) as log:
        process=subprocess.Popen([str(exe),'-m','uvicorn','main:app','--app-dir',str(ROOT/'platform/backend'),
                                  '--host','127.0.0.1','--port','8765'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        current=identity(process.pid)
        if current:
            record.write_text(json.dumps(current)+'\n');os.chmod(record,0o600)
            break
        if process.poll() is not None: raise SystemExit('API process exited; inspect '+str(logfile))
        time.sleep(.1)
    else:
        raise SystemExit('API identity was not confirmed; inspect process and log before retrying')
    while time.monotonic()<deadline:
        if process.poll() is not None:
            record.unlink(missing_ok=True)
            raise SystemExit('API process exited; inspect '+str(logfile))
        try:
            with urlopen('http://127.0.0.1:8765/api/v1/platform/capabilities',timeout=1) as response:
                if json.load(response).get('mode')=='limited-management':
                    print(json.dumps(current));sys.exit(0)
        except Exception:
            time.sleep(.2)
    if status(): os.kill(process.pid,signal.SIGTERM)
    raise SystemExit('API readiness was not confirmed; inspect the managed log')
