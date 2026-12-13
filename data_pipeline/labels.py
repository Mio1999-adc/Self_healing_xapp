"""Task labels remain independent from predictive model inputs."""

def rcaeval_case_annotation(meta,observable_candidates):
    candidates=list(observable_candidates)
    if len(candidates)!=len(set(candidates)) or any(not isinstance(x,str) or not x for x in candidates):raise ValueError('Invalid observable candidates')
    root=meta.get('root_cause_service');fault=meta.get('fault')
    return {'case_id':meta.get('case'),'source_taxonomy':'RCAEval','original_fault':fault,
            'root_service':root,'candidates':candidates,'root_in_candidates':root in candidates if root is not None else None,
            'supervision':{'case_fault':fault is not None,'case_root':root is not None,
                           'node_anomaly':False,'node_failure':False,'pre_fault_normal':False},
            'note':'Case annotation is not a node-level temporal label; no RIC-Fault taxonomy conversion is implied.'}
