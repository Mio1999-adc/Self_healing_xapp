"""Incremental sync over a local or already-mounted shared filesystem.

No network service or shell access is assumed. Neither side is deleted.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from datetime import datetime,timezone
from .inventory import safe_file,sha256,validate_inventory,relative_name

BLOCK=1024*1024


def _destination(root,name):
    root=Path(root).resolve(); cur=root
    for part in relative_name(name).split('/'):
        cur=cur/part
        if cur.is_symlink(): raise ValueError('Symbolic link in destination: '+name)
    return cur


def plan(inventory,destination):
    validate_inventory(inventory); root=Path(destination); result={'missing':[],'verified':[],'conflicts':[]}
    for item in inventory['files']:
        p=_destination(root,item['path'])
        if not p.exists(): result['missing'].append(item['path'])
        elif p.is_file() and p.stat().st_size==item['size'] and sha256(p)==item['sha256']: result['verified'].append(item['path'])
        else: result['conflicts'].append(item['path'])
    return {**result,'dataset':inventory['dataset'],'inventory_sha256':inventory['inventory_sha256']}


def _prefix_check(source,part,size):
    if part.stat().st_size>size: raise ValueError('Partial file exceeds expected size')
    h1=hashlib.sha256(); h2=hashlib.sha256(); remaining=part.stat().st_size
    with source.open('rb') as src,part.open('rb') as old:
        while remaining:
            n=min(BLOCK,remaining); a=src.read(n); b=old.read(n)
            if len(a)!=n or len(b)!=n: raise ValueError('Incomplete partial file')
            h1.update(a);h2.update(b);remaining-=n
    if h1.digest()!=h2.digest(): raise ValueError('Partial file conflicts with source')


def synchronize(inventory,source,destination,history_path=None,retries=2,minimum_free_bytes=2*1024**3,resource_guard=None):
    validate_inventory(inventory)
    if not isinstance(retries,int) or not 0<=retries<=3: raise ValueError('Invalid retry count')
    source=Path(source).resolve(); destination=Path(destination).resolve(); destination.mkdir(parents=True,exist_ok=True)
    current=plan(inventory,destination)
    if current['conflicts']: raise FileExistsError('Conflicting destination files: '+', '.join(current['conflicts'][:5]))
    if shutil.disk_usage(destination).free < minimum_free_bytes + sum(x['size'] for x in inventory['files'] if x['path'] in current['missing']):
        raise RuntimeError('Insufficient destination disk space')
    partial_dir=destination/'.dataset-sync-partials'
    if partial_dir.is_symlink(): raise ValueError('Partial directory cannot be a symbolic link')
    partial_dir.mkdir(exist_ok=True)
    transferred=[]; error=None
    try:
        for item in inventory['files']:
            if item['path'] not in current['missing']: continue
            if resource_guard: resource_guard()
            src=safe_file(source,item['path'])
            if src.stat().st_size!=item['size'] or sha256(src)!=item['sha256']: raise ValueError('Source checksum mismatch: '+item['path'])
            part=partial_dir/(hashlib.sha256((inventory['inventory_sha256']+'\0'+item['path']).encode()).hexdigest()+'.part')
            if part.is_symlink(): raise ValueError('Partial file cannot be a symbolic link')
            for attempt in range(retries+1):
                try:
                    if part.exists(): _prefix_check(src,part,item['size'])
                    offset=part.stat().st_size if part.exists() else 0
                    with src.open('rb') as inp,part.open('ab') as out:
                        inp.seek(offset)
                        for block in iter(lambda:inp.read(BLOCK),b''): out.write(block)
                        out.flush();os.fsync(out.fileno())
                    if part.stat().st_size!=item['size'] or sha256(part)!=item['sha256']: raise ValueError('Copied checksum mismatch: '+item['path'])
                    target=_destination(destination,item['path']); target.parent.mkdir(parents=True,exist_ok=True)
                    target=_destination(destination,item['path'])
                    try: os.link(part,target)
                    except FileExistsError:
                        if not target.is_file() or target.stat().st_size!=item['size'] or sha256(target)!=item['sha256']: raise
                    part.unlink(); transferred.append(item['path']);break
                except OSError:
                    if attempt==retries: raise
                    time.sleep(min(2**attempt,4))
    except Exception as exc:
        error=f'{type(exc).__name__}: {exc}'; raise
    finally:
        if history_path is not None:
            history=Path(history_path);history.parent.mkdir(parents=True,exist_ok=True)
            event={'timestamp':datetime.now(timezone.utc).isoformat(),'inventory_sha256':inventory['inventory_sha256'],
                   'dataset':inventory['dataset'],'transferred':transferred,'result':'FAILED' if error else 'COMPLETED','error':error}
            with history.open('a',encoding='utf8') as f: f.write(json.dumps(event,sort_keys=True)+'\n')
    return {'plan':plan(inventory,destination),'transferred':transferred}
