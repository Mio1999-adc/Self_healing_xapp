"""Inspect explicitly selected research storage without scanning other users."""
from datetime import datetime,timezone
import os
from pathlib import Path
import shutil
import subprocess


def _tree(path, max_entries):
    if not path.exists():return {'exists':False,'bytes':0,'files':0,'truncated':False}
    if path.is_symlink():return {'exists':True,'error':'symbolic link not traversed'}
    total=files=seen=0;stack=[path]
    while stack:
        folder=stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    seen+=1
                    if seen>max_entries:return {'exists':True,'bytes':total,'files':files,'truncated':True}
                    if entry.is_symlink():continue
                    if entry.is_dir(follow_symlinks=False):stack.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):total+=entry.stat(follow_symlinks=False).st_size;files+=1
        except OSError as exc:return {'exists':True,'bytes':total,'files':files,'error':str(exc),'truncated':False}
    return {'exists':True,'bytes':total,'files':files,'truncated':False}


def inspect_storage(root,authorized_alternatives=(),max_entries=100000):
    if not isinstance(max_entries,int) or not 1<=max_entries<=1000000:raise ValueError('Invalid scan limit')
    roots=[Path(root).expanduser(),*(Path(x).expanduser() for x in authorized_alternatives)]
    results=[]
    for item in roots:
        p=item.resolve(); probe=p
        while not probe.exists() and probe!=probe.parent:probe=probe.parent
        try:
            disk=shutil.disk_usage(probe)
            r={'requested_path':str(p),'path_exists':p.exists(),'filesystem_probe':str(probe),
               'total_bytes':disk.total,'free_bytes':disk.free,'used_bytes':disk.used,
               'write_permission_check':os.access(probe,os.W_OK),
               'write_note':'os.access is not a guarantee of quota or successful writes',
               'research_directories':{name:_tree(p/name,max_entries) for name in ('raw','graphs','checkpoints','temporary')}}
        except OSError as exc:r={'requested_path':str(p),'error':str(exc)}
        results.append(r)
    quota={'status':'unavailable','note':'Filesystem free space does not establish user quota'}
    executable=shutil.which('quota')
    if executable:
        try:
            proc=subprocess.run([executable,'-s'],text=True,capture_output=True,timeout=5)
            quota={'status':'queried','exit_code':proc.returncode,'output':proc.stdout[:4096], 'error':proc.stderr[:1024]}
        except (OSError,subprocess.TimeoutExpired) as exc:quota={'status':'unavailable','reason':str(exc)}
    return {'observed_at':datetime.now(timezone.utc).isoformat(),'roots':results,'quota':quota,
            'scope':'Only explicitly configured roots and named research subdirectories are inspected.'}
