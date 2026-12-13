"""Conservative RE2-OB source-derived metric semantics.

Reference: RCAEval docs/CONVERT.md and docs/examples/prometheus_queries.json,
revision 3c3e25f3f50a511beb777117b63ead4acb8fdf5a. These describe queries
used for RE2/RE3; exact per-case original query provenance is not present in
the Parquet files and must be independently confirmed for release acceptance.
"""
import math

SPECS={
 'cpu':{'feature':'cpu_core_percent','unit':'percent_of_one_core','semantics':'1-minute rate of container CPU seconds multiplied by 100; not capacity-normalized utilization'},
 'mem':{'feature':'memory_working_set_bytes','unit':'bytes','semantics':'container working-set gauge; no memory limit denominator available'},
 'workload':{'feature':'request_rate','unit':'requests_per_second','semantics':'1-minute rate of incoming Istio requests'},
 'error':{'feature':'http_5xx_rate','unit':'requests_per_second','semantics':'1-minute rate of incoming 5xx requests, not error fraction'},
 'latency-50':{'feature':'request_latency_p50','unit':'seconds','semantics':'estimated 50th percentile of request duration, not internal processing latency'},
 'latency-90':{'feature':'request_latency_p90','unit':'seconds','semantics':'estimated 90th percentile of request duration, not internal processing latency'},
}


def map_column(name):
    component,sep,suffix=name.rpartition('_')
    if not sep or not component or suffix not in SPECS:return None
    return {'component':component,'source_metric':name,'source_suffix':suffix,**SPECS[suffix],
            'source_provenance':'upstream RE2/RE3 query documentation; exact per-case query not embedded',
            'conversion':'identity; values already in documented query output units',
            'timestamp':'source Unix seconds; source ingestion latency not recorded'}


def extract_value(row,column):
    spec=map_column(column)
    if spec is None:raise ValueError('Unsupported metric')
    value=row.get(column);valid=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
    return {**spec,'value':float(value) if valid else None,'available':valid,'missing_reason':None if valid else 'null_or_nonfinite'}
