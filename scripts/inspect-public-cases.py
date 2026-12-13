#!/usr/bin/env python3
"""Inspect downloaded RCAEval cases using bounded Parquet batches."""
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import pyarrow.parquet as pq
from data_pipeline.adapters.rcaeval_adapter import RCAEvalAdapter
from data_pipeline.label_mapper import map_rcaeval_fault
from data_pipeline.dataset_downloader import REVISION
root=ROOT/'datasets/raw/rcaeval'/REVISION
adapter=RCAEvalAdapter(root,batch_size=128)
reports=[]
for case in adapter.cases():
    name=case['case']; directory=root/name
    files={}
    for kind in ('metrics','logs','traces'):
        path=directory/(kind+'.parquet')
        if path.exists():
            f=pq.ParquetFile(path)
            files[kind]={'rows':f.metadata.num_rows,'columns':f.schema_arrow.names,'size_bytes':path.stat().st_size}
    metrics=pq.ParquetFile(directory/'metrics.parquet')
    times=[]; missing=0
    for batch in metrics.iter_batches(batch_size=128,columns=['time']):
        for t in batch.column(0).to_pylist():
            if t is None:missing+=1
            else:times.append(t)
    onset=int((directory/'inject_time.txt').read_text().strip())
    metrics_fields=files['metrics']['columns']
    matching=[x for x in metrics_fields if x.startswith(case['root_cause_service']+'_')]
    reports.append({'case':name,'metadata':case,'files':files,'timestamp_nulls':missing,
                    'timestamps_nondecreasing':all(a<=b for a,b in zip(times,times[1:])),
                    'first_timestamp':min(times) if times else None,'last_timestamp':max(times) if times else None,
                    'injection_file_matches_metadata':onset==case['inject_time'],
                    'injection_within_metrics_range':bool(times and min(times)<=onset<=max(times)),
                    'root_cause_metric_columns':matching,'label_compatibility':map_rcaeval_fault(case['fault']),
                    'limitations':['Units are not verified for all raw metrics.', 'Trace relationships are not yet correlated.',
                                   'Annotations identify injected target; achieved conditions and cause have not been independently verified.']})
out=ROOT/'results/dataset-acquisition/continuation-20261212/dataset-inspection.json'
out.write_text(json.dumps(reports,indent=2)+'\n')
print(json.dumps([{'case':x['case'],'timestamps_ordered':x['timestamps_nondecreasing'],
                   'onset_match':x['injection_file_matches_metadata'],
                   'root_metric_count':len(x['root_cause_metric_columns']),
                   'rows':{k:v['rows'] for k,v in x['files'].items()}} for x in reports],indent=2))
