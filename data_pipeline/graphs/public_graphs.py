"""Generate conservative partial public-microservice snapshots, not RIC graphs."""
import math
from pathlib import Path

FEATURES = ('cpu','memory','processing_latency','error_rate','message_rate','replacement_count')


def metric_columns(names):
    """Use only source-documented {service}_{metric} names for two raw fields."""
    result={}
    for name in names:
        service, sep, suffix=name.rpartition('_')
        if sep and service and suffix in ('cpu','mem'):
            result.setdefault(service,{})['cpu' if suffix=='cpu' else 'memory']=name
    return dict(sorted(result.items()))


def snapshot(case, timestamp, row, mapping):
    if isinstance(timestamp,bool) or not isinstance(timestamp,int):
        raise ValueError('Timestamp must be integer Unix seconds')
    nodes=[]
    for service, columns in mapping.items():
        values=[]; mask=[]; sources=[]
        for feature in FEATURES:
            column=columns.get(feature)
            value=row.get(column) if column else None
            valid=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
            values.append(float(value) if valid else 0.0)
            mask.append(bool(valid)); sources.append(column)
        nodes.append({'id':'public-service:'+service,'node_type':'xapp',
                      'source_type':'microservice','role_mapping':'logical_application_role_only',
                      'values':values,'available':mask,'source_metrics':sources})
    return {'case_id':case,'timestamp':timestamp,'timestamp_unit':'seconds_since_unix_epoch',
            'nodes':nodes,'edges':[],
            'edge_note':'No edges inferred; trace parent-child communication has not been validated.'}


def iter_snapshots(path, case, batch_size=128):
    import pyarrow.parquet as pq
    reader=pq.ParquetFile(Path(path))
    mapping=metric_columns(reader.schema_arrow.names)
    if not mapping or 'time' not in reader.schema_arrow.names:
        raise ValueError('Source lacks time or supported metric columns')
    columns=['time']+sorted({col for values in mapping.values() for col in values.values()})
    last=None
    for batch in reader.iter_batches(batch_size=batch_size,columns=columns):
        for row in batch.to_pylist():
            t=row['time']
            if last is not None and (t is None or t <= last):
                raise ValueError('Duplicate, missing or unordered source timestamp')
            yield snapshot(case,t,row,mapping)
            last=t
