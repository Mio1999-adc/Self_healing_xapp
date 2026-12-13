"""Fail-closed dataset acceptance checks for training and evaluation."""
import hashlib
import json
from pathlib import Path, PurePosixPath

REQUIRED_CHECKS=('source_integrity','feature_semantics','graph_schema','labels','partition_independence',
                 'normalization_training_only','loader_compatibility','leakage_validation')


def _digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def validate_release(path,tasks):
    """Verify task support and evidence artifacts. Does not certify scientific validity."""
    root=Path(path).resolve(); manifest=json.loads((root/'manifest.json').read_text())
    errors=[]
    if manifest.get('status')!='ACCEPTED':errors.append('release is not ACCEPTED')
    if not isinstance(tasks,(list,tuple)) or not tasks:errors.append('no task specified');tasks=[]
    supported=manifest.get('supported_tasks',{})
    for task in tasks:
        if supported.get(task)!='PASS':errors.append('unsupported task: '+str(task))
    checks=manifest.get('checks',{})
    for key in REQUIRED_CHECKS:
        record=checks.get(key,{})
        if not isinstance(record,dict) or record.get('status')!='PASS':errors.append('missing or failed check: '+key);continue
        name=record.get('path','');p=PurePosixPath(name)
        if not name or p.is_absolute() or '\\' in name or any(x in ('','.','..') for x in name.split('/')):
            errors.append('invalid evidence path: '+key);continue
        target=root
        for part in p.parts:
            target=target/part
            if target.is_symlink():errors.append('evidence contains symlink: '+key);break
        else:
            if not target.is_file() or _digest(target)!=record.get('sha256'):errors.append('missing or changed evidence: '+key)
    groups=manifest.get('partitions',{})
    if not isinstance(groups,dict) or any(not isinstance(groups.get(k),list) or not groups[k] for k in ('train','validation','test')):
        errors.append('three nonempty partition group lists required')
    else:
        flat=[str(x) for k in ('train','validation','test') for x in groups[k]]
        if len(flat)!=len(set(flat)):errors.append('group overlap or duplicates detected')
    if errors:raise ValueError('Dataset release rejected: '+'; '.join(errors))
    return {'release_id':manifest.get('release_id'),'manifest_sha256':_digest(root/'manifest.json'),'tasks':list(tasks)}
