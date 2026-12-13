"""Build bounded public-case snapshots from documented metrics and completed spans.

The output is an engineering artifact, not a scientifically accepted release.
Trace ingestion times and exact per-case metric query provenance are unknown.
"""
import json
import math
from pathlib import Path
import sqlite3
from data_pipeline.features.rcaeval_semantics import map_column

FEATURES=('cpu_core_percent','memory_working_set_bytes','request_latency_p90','http_5xx_rate','request_rate','restart_count')


def iter_case_snapshots(metrics_path,trace_index,case_id,interval_seconds=1,batch_size=128):
    import pyarrow.parquet as pq
    if not isinstance(interval_seconds,int) or interval_seconds<1:raise ValueError('Interval must be a positive number of seconds')
    pf=pq.ParquetFile(metrics_path); mappings={c:map_column(c) for c in pf.schema_arrow.names};mappings={k:v for k,v in mappings.items() if v and v['feature'] in FEATURES}
    services=sorted({v['component'] for v in mappings.values()}); positions={s:i for i,s in enumerate(services)}
    if not services or 'time' not in pf.schema_arrow.names:raise ValueError('Missing metric time or supported services')
    columns=['time']+list(mappings);previous=None
    with sqlite3.connect(f'file:{Path(trace_index).resolve()}?mode=ro',uri=True) as db:
        for batch in pf.iter_batches(batch_size=batch_size,columns=columns):
            for row in batch.to_pylist():
                now=row['time']
                if isinstance(now,bool) or not isinstance(now,int) or (previous is not None and now<=previous):raise ValueError('Metric timestamps must increase')
                if previous is not None and (now-previous)!=interval_seconds:raise ValueError('Unexpected sample interval')
                previous=now
                nodes=[{'id':'public-service:'+s,'source_identity':s,'node_type':'xapp','source_type':'microservice',
                        'values':[0.]*len(FEATURES),'available':[False]*len(FEATURES),'active':True,'candidate':True} for s in services]
                for column,spec in mappings.items():
                    value=row[column];valid=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
                    if valid:
                        pos=FEATURES.index(spec['feature']);node=nodes[positions[spec['component']]];node['values'][pos]=float(value);node['available'][pos]=True
                lo=(now-interval_seconds)*1_000_000;hi=now*1_000_000
                rows=db.execute('''SELECT parent_service,child_service,COUNT(*),SUM(child_status != 0),COUNT(child_status),AVG(child_duration_us)
                    FROM relation WHERE available_us>=? AND available_us<? GROUP BY parent_service,child_service''',(lo,hi))
                edges=[];unmapped=0
                for src,dst,count,errors,observed,lat in rows:
                    if src not in positions or dst not in positions:unmapped+=count;continue
                    edges.append({'source':positions[src],'destination':positions[dst],'relation':'communication','weight':count,
                                  'weight_available':True,'completed_status_count':observed,'completed_error_count':errors,
                                  'mean_child_span_duration_us':lat,'evidence':'completed_parent_child_span_association',
                                  'availability':'span completion; ingestion delay unknown'})
                yield {'case_id':case_id,'timestamp':now,'timestamp_unit':'unix_seconds','features':list(FEATURES),
                       'nodes':nodes,'edges':edges,'unmapped_cross_service_associations':unmapped,
                       'causality_limitation':'span completion approximates earliest availability; ingestion timestamps unavailable'}


def materialize_case(metrics_path,trace_index,case_id,output_dir,metrics_sha256,trace_sha256,resource_guard=None):
    """Write each snapshot once with a compact byte-offset index, atomically per file."""
    import os,tempfile,shutil
    from .trace_relationships import _sha
    if resource_guard:resource_guard()
    if _sha(metrics_path)!=metrics_sha256:raise ValueError('Metrics checksum mismatch')
    with sqlite3.connect(f'file:{Path(trace_index).resolve()}?mode=ro',uri=True) as db:
        meta={k:json.loads(v) for k,v in db.execute('SELECT key,value FROM metadata')}
    if meta['source_sha256']!=trace_sha256:raise ValueError('Trace provenance mismatch')
    output_dir=Path(output_dir);output_dir.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(output_dir).free < 5*1024**3:raise RuntimeError('Insufficient free disk for snapshot processing')
    graph=output_dir/(case_id+'.jsonl');index=output_dir/(case_id+'.index.json');manifest=output_dir/(case_id+'.manifest.json')
    if any(p.exists() for p in (graph,index,manifest)):raise FileExistsError('Case output already exists; preserve it or verify incomplete outputs')
    fd,tmp=tempfile.mkstemp(prefix='.snapshots-',dir=output_dir);os.close(fd);offsets=[];timestamps=[];edges=unmapped=0
    try:
        with open(tmp,'wb') as handle:
            for n,snap in enumerate(iter_case_snapshots(metrics_path,trace_index,case_id),1):
                if resource_guard and n%32==0:resource_guard()
                offsets.append(handle.tell());timestamps.append(snap['timestamp']);edges+=len(snap['edges']);unmapped+=snap['unmapped_cross_service_associations']
                handle.write((json.dumps(snap,separators=(',',':'))+'\n').encode())
            handle.flush();os.fsync(handle.fileno())
        digest=_sha(tmp)
        # No existing file is overwritten; a crash can leave an explicitly incomplete case.
        os.link(tmp,graph)
        def write_new_json(path,value):
            fd2,temp2=tempfile.mkstemp(prefix='.metadata-',dir=output_dir)
            try:
                with os.fdopen(fd2,'w') as f:json.dump(value,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
                os.link(temp2,path)
            finally:os.unlink(temp2)
        write_new_json(index,{'case_id':case_id,'offsets':offsets,'timestamps':timestamps,'snapshot_sha256':digest})
        result={'case_id':case_id,'snapshots':len(offsets),'edge_instances':edges,'unmapped_associations':unmapped,
                'snapshot_sha256':digest,'metrics_sha256':metrics_sha256,'trace_sha256':trace_sha256,
                'status':'PREVIEW_NOT_ACCEPTED','train_ready':False,
                'limitations':['Trace ingestion delay unknown','Source metric query provenance not independently established','No accepted labels or partitions']}
        write_new_json(manifest,result)
        return result
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
