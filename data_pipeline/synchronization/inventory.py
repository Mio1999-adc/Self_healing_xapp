"""Create and validate checksummed, versioned dataset inventories."""
import hashlib
import json
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone

SCHEMA='dataset-inventory-v1'


def relative_name(name):
    if not isinstance(name,str) or not name or '\\' in name or any(p in ('','.','..') for p in name.split('/')) or PurePosixPath(name).is_absolute():
        raise ValueError('Invalid relative path')
    return name


def safe_file(root,name):
    root=Path(root).resolve(); parts=relative_name(name).split('/'); current=root
    for part in parts:
        current=current/part
        if current.is_symlink(): raise ValueError('Symbolic links are not allowed: '+name)
    if not current.is_file(): raise FileNotFoundError(name)
    return current


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()


def seal(dataset,source_version,items):
    if not isinstance(dataset,str) or not dataset or not isinstance(source_version,str) or not source_version: raise ValueError('Dataset and source version required')
    names=set()
    for item in items:
        name=relative_name(item['path'])
        if name in names or not isinstance(item.get('size'),int) or item['size']<0: raise ValueError('Duplicate path or invalid size')
        if len(item.get('sha256',''))!=64 or any(c not in '0123456789abcdef' for c in item['sha256']): raise ValueError('Invalid checksum')
        if not item.get('source_id') or item.get('acceptance')!='ACCEPTED': raise ValueError('Only accepted identities are supported')
        names.add(name)
    if not items: raise ValueError('Empty inventory')
    body={'schema_version':SCHEMA,'dataset':dataset,'source_version':source_version,'files':sorted(items,key=lambda x:x['path'])}
    digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return {**body,'inventory_sha256':digest,'created_at':datetime.now(timezone.utc).isoformat()}


def validate_inventory(inventory):
    if inventory.get('schema_version')!=SCHEMA: raise ValueError('Unsupported inventory schema')
    rebuilt=seal(inventory['dataset'],inventory['source_version'],inventory['files'])
    if rebuilt['inventory_sha256']!=inventory.get('inventory_sha256'): raise ValueError('Inventory checksum mismatch')
    return inventory


def rcaeval_inventory(root, manifests, cases, resource_guard=None):
    """Check original official file hashes before adding source SHA-256 entries."""
    from research_portable.dataset_export import _verify
    from research_portable.acquisition import INDEX_SHA256,INDEX_SIZE
    from data_pipeline.dataset_downloader import CASE,REVISION
    root=Path(root); manifests=Path(manifests); items=[]
    if not cases or len(set(cases))!=len(cases): raise ValueError('Select unique case identities')
    index=safe_file(root,'cases.parquet'); _verify(index,{'size_bytes':INDEX_SIZE,'integrity_algorithm':'sha256','official_digest':INDEX_SHA256})
    items.append({'path':'cases.parquet','size':INDEX_SIZE,'sha256':INDEX_SHA256,'source_id':'official-index','acceptance':'ACCEPTED'})
    for case in sorted(cases):
        if resource_guard: resource_guard()
        if not CASE.fullmatch(case): raise ValueError('Invalid case identity')
        m=json.loads((manifests/(case+'.json')).read_text())
        if m.get('case')!=case or m.get('revision')!=REVISION: raise ValueError('Case provenance mismatch')
        records=m.get('files',[]); names=[x['source_path'] for x in records]
        if len(set(names))!=len(names) or not {case+'/'+x for x in ('metrics.parquet','logs.parquet','traces.parquet','inject_time.txt')}<=set(names):
            raise ValueError('Case manifest is incomplete or contains duplicates: '+case)
        for record in records:
            if resource_guard: resource_guard()
            name=relative_name(record['source_path'])
            if not name.startswith(case+'/') or '/' in name[len(case)+1:]: raise ValueError('Invalid case path')
            p=safe_file(root,name); _verify(p,record)
            items.append({'path':name,'size':p.stat().st_size,'sha256':sha256(p),'source_id':case,'acceptance':'ACCEPTED',
                          'upstream_algorithm':record['integrity_algorithm'],'upstream_digest':record['official_digest']})
    return seal('RCAEval-RE2-OB',REVISION,items)


def accepted_episode_inventory(root,episode_manifests,source_version):
    """Require explicitly accepted, finalized, checksummed episode manifests."""
    items=[]
    for manifest in episode_manifests:
        m=json.loads(Path(manifest).read_text())
        if m.get('acceptance_status')!='ACCEPTED' or m.get('state')!='FINALIZED': raise ValueError('Episode is not finalized and accepted')
        episode=m.get('episode_id')
        if not isinstance(episode,str) or '/' in episode or episode in ('','.','..'): raise ValueError('Invalid episode identity')
        records=m.get('files')
        if not isinstance(records,list) or not records: raise ValueError('Episode files missing')
        for record in records:
            name=relative_name(record['path'])
            if not name.startswith(episode+'/'): raise ValueError('File does not belong to episode')
            path=safe_file(root,name); actual=sha256(path)
            if path.stat().st_size!=record['size'] or actual!=record['sha256']: raise ValueError('Episode checksum mismatch: '+name)
            items.append({'path':name,'size':record['size'],'sha256':actual,'source_id':episode,'acceptance':'ACCEPTED'})
    return seal('RIC-Fault',source_version,items)
