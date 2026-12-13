"""Versioned context for measurement records, with explicit optional fields."""
from datetime import datetime,timezone

STATUSES=('AVAILABLE','NOT_APPLICABLE','INSUFFICIENT_DATA','INVALID_INPUT','NOT_RUN')


def measurement_record(*,experiment_id,run_id,method,record_type,provenance,case_id=None,
                       dataset=None,dataset_version=None,partition=None,component_id=None,runtime_id=None,
                       source_timestamp=None,unit=None,validity='AVAILABLE',payload=None):
    if not all(isinstance(v,str) and v for v in (experiment_id,run_id,method,record_type,provenance)) or validity not in STATUSES:raise ValueError('Required identifiers, provenance or validity missing')
    if partition is not None and partition not in ('train','validation','test'):raise ValueError('Invalid partition')
    if payload is not None and not isinstance(payload,dict):raise ValueError('Payload must be a dictionary')
    return {'schema_version':'evaluation-measurement-v1','experiment_id':experiment_id,'run_id':run_id,
            'case_id':case_id,'dataset':dataset,'dataset_version':dataset_version,'partition':partition,
            'method':method,'record_type':record_type,'component_id':component_id,'runtime_id':runtime_id,
            'source_timestamp':source_timestamp,'collected_at_utc':datetime.now(timezone.utc).isoformat(),
            'unit':unit,'validity':validity,'provenance':provenance,'payload':payload or {}}
