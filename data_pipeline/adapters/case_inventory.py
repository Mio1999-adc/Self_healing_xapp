"""Inventory selected locally verified cases without assuming source-run independence."""
from collections import Counter
from pathlib import Path
from data_pipeline.adapters.rcaeval_adapter import RCAEvalAdapter
from data_pipeline.dataset_downloader import REVISION
from data_pipeline.synchronization.inventory import validate_inventory


def describe(root,source_inventory):
    from data_pipeline.features.rcaeval_semantics import map_column
    import pyarrow.parquet as pq
    inv=validate_inventory(source_inventory)
    if inv['dataset']!='RCAEval-RE2-OB' or inv['source_version']!=REVISION:raise ValueError('Wrong source inventory')
    grouped={}
    for f in inv['files']:grouped.setdefault(f['source_id'],[]).append({'path':f['path'],'size':f['size'],'sha256':f['sha256']})
    cases=[];features=Counter()
    for row in RCAEvalAdapter(root).cases():
        if row['dataset']!='RE2-OB' or row['case'] not in grouped:continue
        columns=pq.ParquetFile(Path(root)/row['case']/'metrics.parquet').schema_arrow.names
        semantics=[map_column(c) for c in columns];semantics=[s for s in semantics if s is not None]
        features.update(s['feature'] for s in semantics)
        cases.append({'case_id':row['case'],'source_run_id':None,'source_run_note':'shared source-run independence not established by case name',
                      'dataset':row['dataset'],'original_fault':row['fault'],'annotated_root_service':row['root_cause_service'],
                      'fault_onset_unix_seconds':row['inject_time'],'time_start':row['time_start'],'time_end':row['time_end'],
                      'has_metrics':True,'has_logs':row['has_logs'],'has_traces':row['has_traces'],
                      'metric_columns':[s['source_metric'] for s in semantics],'source_files':grouped[row['case']],
                      'supervision':{'case_root_annotation':'available','case_fault_annotation':'available',
                                     'node_anomaly':'unknown','pre_fault_normal':'not established'},
                      'provenance':'source metadata retained; actual fault impact not independently reverified'})
    return {'dataset':inv['dataset'],'revision':REVISION,'inventory_sha256':inv['inventory_sha256'],
            'case_count':len(cases),'cases':cases,'mapped_metric_column_counts':dict(features),
            'limitations':['Metric query definitions are documented upstream; exact case-specific query provenance is not embedded.',
                           'Source-run independence remains unverified; no train/validation/test split is accepted.']}
