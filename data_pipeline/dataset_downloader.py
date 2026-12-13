"""Bounded selective acquisition of pinned official RCAEval files."""
import hashlib
import json
import os
import re
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SOURCE = 'https://huggingface.co/datasets/phamquiluan/RCAEval'
API = 'https://huggingface.co/api/datasets/phamquiluan/RCAEval/tree'
REVISION = '8b6c06a7a15bcecdbf70b611a13b789c5925dc17'
CASE = re.compile(r're[123](?:ob|ss|tt)_[a-z0-9-]+_[a-z0-9]+_[1-9][0-9]*')


def case_files(case):
    if not CASE.fullmatch(case):
        raise ValueError('Invalid RCAEval case name')
    request = urllib.request.Request(f'{API}/{REVISION}/{case}?recursive=true&expand=false', headers={'User-Agent':'ric-research-dataset-client'})
    with urllib.request.urlopen(request, timeout=30) as response:
        items = json.load(response)
    if not isinstance(items, list) or not items:
        raise ValueError('Case is unavailable')
    result = []
    for entry in items:
        path = entry.get('path','')
        if entry.get('type') != 'file' or not path.startswith(case+'/') or '/' in path[len(case)+1:]:
            raise ValueError('Unexpected upstream case file structure')
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+', path[len(case)+1:]):
            raise ValueError('Unsafe upstream file name')
        result.append(entry)
    return result


def acquire(entry, destination):
    relative = entry['path']
    if relative in ('README.md', 'cases.parquet'):
        target = Path(destination) / relative
    else:
        case, _, filename = relative.partition('/')
        if not CASE.fullmatch(case) or not re.fullmatch(r'[a-zA-Z0-9_.-]+', filename):
            raise ValueError('Unsafe path')
        target = Path(destination) / case / filename
    expected_size = entry['size']
    if not isinstance(expected_size, int) or expected_size < 0 or expected_size > 100_000_000:
        raise ValueError('File exceeds pilot size bound')
    target.parent.mkdir(parents=True, exist_ok=True)
    lfs = entry.get('lfs')
    expected_hash = lfs['oid'] if lfs else entry['oid']
    algorithm = 'sha256' if lfs else 'git_blob_sha1'
    def digest(path):
        h = hashlib.sha256() if lfs else hashlib.sha1()
        if not lfs: h.update(f'blob {expected_size}\0'.encode())
        with path.open('rb') as f:
            for block in iter(lambda: f.read(1024*1024), b''): h.update(block)
        return h.hexdigest()
    if target.exists():
        if target.stat().st_size != expected_size or digest(target) != expected_hash:
            raise ValueError('Existing file differs from official metadata; it was not overwritten')
    else:
        url = f'{SOURCE}/resolve/{REVISION}/' + urllib.parse.quote(relative, safe='/')
        fd, name = tempfile.mkstemp(prefix='.download-', dir=target.parent)
        try:
            with os.fdopen(fd,'wb') as out, urllib.request.urlopen(url, timeout=45) as response:
                count = 0
                while True:
                    block = response.read(1024*1024)
                    if not block: break
                    count += len(block)
                    if count > expected_size: raise ValueError('Downloaded file exceeded expected size')
                    out.write(block)
            tmp = Path(name)
            if tmp.stat().st_size != expected_size or digest(tmp) != expected_hash:
                raise ValueError('Downloaded file failed official integrity verification')
            os.replace(tmp,target)
        finally:
            if os.path.exists(name): os.unlink(name)
    return {'path':str(target), 'source_path':relative, 'size_bytes':expected_size,
            'integrity_algorithm':algorithm,'official_digest':expected_hash,
            'verified':True,'verified_at':datetime.now(timezone.utc).isoformat()}
