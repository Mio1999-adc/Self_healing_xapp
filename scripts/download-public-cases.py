#!/usr/bin/env python3
"""Acquire a small pinned selection of official RCAEval case files."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from data_pipeline.dataset_downloader import SOURCE, REVISION, acquire, case_files

parser=argparse.ArgumentParser()
parser.add_argument('cases', nargs='+')
args=parser.parse_args()
root=ROOT/'datasets/raw/rcaeval'/REVISION
records=[]
for case in args.cases:
    entries=case_files(case)
    print(case, len(entries), 'files', sum(x['size'] for x in entries), 'bytes', flush=True)
    for entry in entries:
        records.append(acquire(entry,root))
timestamp=datetime.now(timezone.utc)
manifest={'source':SOURCE,'revision':REVISION,'downloaded_at':timestamp.isoformat(),
          'scope':'selected raw cases; not the complete dataset','files':records}
out=ROOT/'results/dataset-acquisition'/('case-manifest-'+timestamp.strftime('%Y%m%dT%H%M%S%fZ')+'.json')
out.parent.mkdir(parents=True,exist_ok=True)
with out.open('x') as handle: handle.write(json.dumps(manifest,indent=2)+'\n')
print('manifest:',out)
