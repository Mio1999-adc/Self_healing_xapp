#!/usr/bin/env python3
"""Build an immutable, explicitly non-train-ready public-data graph preview."""
import hashlib
import json
import os
import resource
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from data_pipeline.graphs.public_graphs import FEATURES, iter_snapshots
from data_pipeline.dataset_downloader import REVISION

raw=ROOT/'datasets/raw/rcaeval'/REVISION
result=ROOT/'datasets/graphs/rcaeval-public-preview-v0.1'
manifest_file=ROOT/'results/dataset-acquisition/continuation-20261212/pilot-manifest.json'
metadata_file=ROOT/'results/dataset-acquisition/continuation-20261212/metadata-manifest.json'
if result.exists(): raise SystemExit('Preview already exists; preserve it and select a new version')
manifest=json.loads(manifest_file.read_text()); metadata=json.loads(metadata_file.read_text())
records=manifest['files']+metadata
# Verify the source files against original publisher-provided hashes, without a network request.
for item in records:
    path=raw/item['source_path']; size=item['size_bytes']; kind=item['integrity_algorithm']
    if path.stat().st_size!=size: raise SystemExit('Source size mismatch: '+str(path))
    h=hashlib.sha256() if kind=='sha256' else hashlib.sha1()
    if kind=='git_blob_sha1':h.update(f'blob {size}\0'.encode())
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    if h.hexdigest()!=item['official_digest']:raise SystemExit('Source digest mismatch: '+str(path))
cases=sorted({x['source_path'].split('/')[0] for x in manifest['files']})
result.parent.mkdir(parents=True,exist_ok=True)
tmp=Path(tempfile.mkdtemp(prefix='.graph-preview-',dir=result.parent))
start=time.monotonic(); stats=[]
try:
    for case in cases:
        path=tmp/(case+'.jsonl'); count=0; nodes=None; missing=[0]*len(FEATURES)
        with path.open('x') as out:
            for graph in iter_snapshots(raw/case/'metrics.parquet',case):
                count+=1;nodes=len(graph['nodes'])
                for node in graph['nodes']:
                    for idx,available in enumerate(node['available']): missing[idx]+=not available
                out.write(json.dumps(graph,separators=(',',':'),allow_nan=False)+'\n')
        stats.append({'case_id':case,'snapshots':count,'nodes_per_snapshot':nodes,
                      'edges_per_snapshot':0,'missing_by_feature':dict(zip(FEATURES,missing)),
                      'source_metrics_file':case+'/metrics.parquet','output_file':path.name})
    hashes={}
    for path in tmp.glob('*.jsonl'):
        h=hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        hashes[path.name]={'sha256':h.hexdigest(),'size_bytes':path.stat().st_size}
    preview={'dataset_id':'rcaeval-public-preview-v0.1','release_status':'NOT_TRAIN_READY',
      'source_revision':REVISION,'schema_version':'public-partial-1',
      'source_domain':'microservices; public services are mapped only to the abstract logical-application role',
      'feature_order':FEATURES,'raw_units':'unknown; no conversion or normalization performed',
      'missing_policy':'finite zero placeholder with required availability mask',
      'edges':'none; no unverified dependencies invented','labels':'omitted; source annotations are separate',
      'limitations':['Only two cases; no independent validation/test split','No RIC cases, runtime containers, RIC services or physical resource nodes','No communication edges or PyG loader','No supervised labels or normalization'],
      'cases':stats,'files':hashes,'elapsed_seconds':round(time.monotonic()-start,3),
      'process_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    (tmp/'manifest.json').write_text(json.dumps(preview,indent=2)+'\n')
    os.rename(tmp,result)
except BaseException:
    # Preserve partial evidence separately; never publish it as a completed preview.
    raise
print(json.dumps({'output':str(result),'cases':stats,'elapsed_seconds':preview['elapsed_seconds'],
                  'process_peak_rss_kib':preview['process_peak_rss_kib']}))
