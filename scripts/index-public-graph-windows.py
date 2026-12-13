#!/usr/bin/env python3
"""Index existing immutable snapshots without copying overlapping windows."""
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from data_pipeline.graphs.temporal_windows import windows

source=ROOT/'datasets/graphs/rcaeval-public-preview-v0.1'
target=ROOT/'datasets/graphs/rcaeval-window-preview-v0.1'
if target.exists():raise SystemExit('Index exists; preserve it and use a new version')
manifest=json.loads((source/'manifest.json').read_text())
tmp=Path(tempfile.mkdtemp(prefix='.window-preview-',dir=target.parent));cases=[]
for item in manifest['cases']:
    file=source/item['output_file']; digest=hashlib.sha256()
    times=[]; offsets=[]
    with file.open('rb') as f:
        while True:
            offset=f.tell();line=f.readline()
            if not line:break
            digest.update(line);data=json.loads(line)
            if data['case_id']!=item['case_id']:raise ValueError('Cross-case snapshot')
            times.append(data['timestamp']);offsets.append(offset)
    if digest.hexdigest()!=manifest['files'][file.name]['sha256']:raise ValueError('Source snapshot digest mismatch')
    records=list(windows(times,length=12,stride=5,expected_interval=1))
    with (tmp/(item['case_id']+'-windows.jsonl')).open('x') as out:
        for record in records:
            record.update({'case_id':item['case_id'],'start_byte_offset':offsets[record['start_index']],
                           'snapshot_file':file.name,'snapshot_count':len(times)})
            out.write(json.dumps(record,separators=(',',':'))+'\n')
    cases.append({'case_id':item['case_id'],'source_snapshots':len(times),'windows':len(records)})
index={'status':'NOT_TRAIN_READY','source_preview':str(source.relative_to(ROOT)),
       'source_manifest_sha256':hashlib.sha256((source/'manifest.json').read_bytes()).hexdigest(),
       'window_length':12,'stride':5,'expected_interval_seconds':1,
       'convention':'inclusive reference time; no future snapshots; no cross-case windows',
       'cases':cases,'limitations':['No labels, split, normalization, PyG loader or RIC data']}
(tmp/'manifest.json').write_text(json.dumps(index,indent=2)+'\n');os.rename(tmp,target)
print(json.dumps(index))
