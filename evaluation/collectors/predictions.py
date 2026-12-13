"""Adapters for actual diagnosis results and per-graph proposed-model outputs."""
from datetime import datetime, timezone
from .persistence import SCHEMA, stable_id
from evaluation.capabilities import CAPABILITIES


def _cpu(value):
    if hasattr(value,'detach'): return value.detach().cpu().tolist()
    if isinstance(value,dict):return {str(k):_cpu(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [_cpu(v) for v in value]
    return value


def _record(store, method, sample, payload):
    if method not in CAPABILITIES:raise ValueError('Unknown method')
    if not isinstance(sample,dict) or not sample.get('case_id'):raise ValueError('Independent case identity required')
    if any(k in sample for k in ('label','labels','ground_truth','root','annotations')):raise ValueError('Annotations must remain separate')
    identity={'method':method,'sample':sample,'payload':payload}
    return {'schema_version':SCHEMA,'record_id':stable_id(identity),'record_type':'prediction',
            'experiment_id':store.experiment_id,'run_id':store.run_id,'provenance':'actual method output',
            'collected_at_utc':datetime.now(timezone.utc).isoformat(),'method':method,'sample':_cpu(sample),'outputs':_cpu(payload)}


class PredictionCollector:
    def __init__(self,store,method_id):
        if method_id not in CAPABILITIES:raise ValueError('Unknown method')
        self.store=store;self.method=method_id

    def record(self,outputs,sample_metadata):
        if self.method=='proposed':return self._proposed(outputs,sample_metadata)
        if not hasattr(outputs,'ranked_candidates'):raise ValueError('Expected DiagnosisResult')
        fields=('anomaly_scores','anomaly_predictions','failure_predictions','root_cause_scores','ranked_candidates','recommendations','detection_timestamp','metadata')
        result={k:_cpu(getattr(outputs,k)) for k in fields}
        result['score_semantics']='method-specific scores; not calibrated probabilities'
        task_for={'anomaly_scores':'anomaly_score','anomaly_predictions':'anomaly','failure_predictions':'failure','root_cause_scores':'rca','ranked_candidates':'rca','recommendations':'recovery_recommendation'}
        result['availability']={k:('AVAILABLE' if result[k] is not None else ('MISSING' if CAPABILITIES[self.method][task_for[k]] else 'UNSUPPORTED_BY_METHOD')) for k in task_for}
        record=_record(self.store,self.method,sample_metadata,result);self.store.append(record);return [record]

    def _proposed(self,outputs,samples):
        if not isinstance(samples,dict):raise ValueError('Map graph indices to sample metadata')
        graphs={}
        for node_type,fields in outputs.items():
            ids=fields['identities'];batch=_cpu(fields['batch']);candidate=_cpu(fields['candidate_mask'])
            anomaly=_cpu(fields['anomaly_logits']) if 'anomaly_logits' in fields else None
            failure=_cpu(fields['failure_logits']) if 'failure_logits' in fields else None
            rca=_cpu(fields['rca_logits']) if 'rca_logits' in fields else None
            for i,identity in enumerate(ids):
                graph=int(batch[i]); logical=identity[2];runtime=identity[3]
                node={'node_type':node_type,'logical_id':logical,'runtime_id':runtime,'eligible':bool(candidate[i]),
                      'anomaly_logit':anomaly[i] if anomaly is not None else None,'failure_logits':failure[i] if failure is not None else None,
                      'rca_logit':rca[i] if rca is not None and candidate[i] else None}
                graphs.setdefault(graph,[]).append(node)
        records=[]
        for graph,nodes in sorted(graphs.items()):
            if graph not in samples:raise ValueError('Missing graph metadata')
            ranking=sorted((n for n in nodes if n['rca_logit'] is not None),key=lambda n:(-n['rca_logit'],n['node_type'],n['logical_id'],n['runtime_id'] or ''))
            payload={'nodes':nodes,'ranking':[{'node_type':n['node_type'],'logical_id':n['logical_id'],'runtime_id':n['runtime_id'],'score':n['rca_logit']} for n in ranking],
                     'score_semantics':'raw model logits, not calibrated probabilities','availability':{'impact':'UNSUPPORTED_BY_METHOD','recovery':'UNSUPPORTED_BY_METHOD'}}
            rec=_record(self.store,self.method,samples[graph],payload);self.store.append(rec);records.append(rec)
        return records


def annotation_record(store, sample, annotation, provenance):
    if not provenance:raise ValueError('Annotation provenance required')
    payload={'sample':sample,'annotation':annotation,'provenance':provenance}
    rec={'schema_version':SCHEMA,'record_id':stable_id(payload),'record_type':'annotation','experiment_id':store.experiment_id,'run_id':store.run_id,
         'provenance':provenance,'sample':sample,'annotation':annotation}
    store.append(rec);return rec
