#!/usr/bin/env python3
"""Acquire official case files sequentially; pause if host conditions deteriorate."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(1,str(ROOT/'platform/backend'))
from data_pipeline.dataset_downloader import REVISION,acquire,case_files
from resources.host_safety import observe,sample,assess
import pyarrow.parquet as pq

parser=argparse.ArgumentParser()
parser.add_argument('--dataset',default='RE2-OB',choices=['RE2-OB'])
parser.add_argument('--max-cases',type=int,default=90)
args=parser.parse_args()
if not 1<=args.max_cases<=90:raise SystemExit('max-cases must be between 1 and 90')
root=ROOT/'datasets/raw/rcaeval'/REVISION
out=ROOT/'results/dataset-acquisition/rcaeval-re2-ob';out.mkdir(parents=True,exist_ok=True)
metadata_path=ROOT/'results/dataset-acquisition/continuation-20261212/metadata-manifest.json'
metadata=json.loads(metadata_path.read_text())
index=next((x for x in metadata if x['source_path']=='cases.parquet'),None)
if not index or index['integrity_algorithm']!='sha256':raise SystemExit('Official case-index checksum unavailable')
h=hashlib.sha256()
with (root/'cases.parquet').open('rb') as f:
 for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
if h.hexdigest()!=index['official_digest']:raise SystemExit('Case index failed integrity verification')
samples,check=observe(65,5)
precheck=out/('acquisition-precheck-'+str(time.time_ns())+'.json')
with precheck.open('x') as f:
 json.dump({'assessment':check,'samples':samples},f,indent=2)
if check['state']!='SAFE':raise SystemExit('Safety precheck blocked acquisition: '+check['state'])
records=[]
for batch in pq.ParquetFile(root/'cases.parquet').iter_batches(batch_size=128):
 records.extend(x for x in batch.to_pylist() if x['dataset']==args.dataset)
cases=sorted(x['case'] for x in records)[:args.max_cases]
previous=sample(); completed=0
for case in cases:
    files=case_files(case)
    if sum(x['size'] for x in files)>100_000_000:raise SystemExit('Case exceeds safety bound')
    verified=[]
    for entry in files:
        current=sample()
        dt=current['monotonic']-previous['monotonic']
        swap=(max(0,current['swap_out_pages']-previous['swap_out_pages'])*current['page_size']/dt if dt>0 else 0)
        memory=current['pressure']['memory']['full']['avg10'];io=current['pressure']['io']['full']['avg10']
        reasons=[]
        if current['memory_available_bytes']<3*1024**3:reasons.append('available memory below 3 GiB')
        if current['disk_free_bytes']<5*1024**3:reasons.append('disk free below 5 GiB')
        if memory>=1:reasons.append('memory full pressure at or above 1%')
        if io>=10:reasons.append('I/O full pressure at or above 10%')
        if swap>1024**2:reasons.append('swap-out above 1 MiB/s')
        if current['oom_kills_since_boot']>previous['oom_kills_since_boot']:reasons.append('new host OOM kill')
        if reasons:
            pause=out/('acquisition-pause-'+str(time.time_ns())+'.json')
            with pause.open('x') as f:json.dump({'completed_cases':completed,'next_case':case,'next_file':entry['path'],
                                                'reasons':reasons,'sample':current,'swap_out_bytes_per_second':swap},f,indent=2)
            raise SystemExit(f'Host safety paused acquisition after {completed} complete cases: '+', '.join(reasons))
        previous=current
        verified.append(acquire(entry,root))
    target=out/(case+'.json')
    if not target.exists():
        with target.open('x') as f:json.dump({'case':case,'revision':REVISION,'files':verified},f,indent=2);f.write('\n')
    completed+=1
    print(f'{completed}/{len(cases)} {case} verified',flush=True)
print('Verified cases:',completed)
