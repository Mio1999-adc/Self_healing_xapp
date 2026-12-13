"""Validate case-group and causal-window separation without guessing provenance."""


def validate_partitions(cases,assignments,windows):
    errors=[]; identities={}
    for case in cases:
        ident=case.get('case_id');group=case.get('source_run_id')
        if not isinstance(ident,str) or not ident or ident in identities:errors.append('duplicate or invalid case ID');continue
        identities[ident]=case
        if not isinstance(group,str) or not group:errors.append('source-run identity unknown: '+ident)
    if set(assignments)!=set(identities):errors.append('partition assignment must cover exactly all cases')
    if any(s not in ('train','validation','test') for s in assignments.values()):errors.append('invalid partition name')
    groups={};hashes={}
    for ident,case in identities.items():
        if ident not in assignments:continue
        split=assignments[ident];group=case.get('source_run_id')
        if group:
            groups.setdefault(group,set()).add(split)
        for h in case.get('observation_hashes',[]):hashes.setdefault(h,set()).add(split)
    if any(len(s)>1 for s in groups.values()):errors.append('source-run overlap across partitions')
    if any(len(s)>1 for s in hashes.values()):errors.append('duplicate source observations across partitions')
    for w in windows:
        case=w.get('case_id');references=w.get('snapshot_times');cutoff=w.get('cutoff')
        if case not in identities or w.get('split')!=assignments.get(case):errors.append('window case/partition mismatch');continue
        if not isinstance(references,list) or not references or not isinstance(cutoff,int) or any(not isinstance(x,int) or x>cutoff for x in references) or any(a>=b for a,b in zip(references,references[1:])):
            errors.append('invalid temporal window or future observation')
        if w.get('candidate_source') not in ('observable_eligibility',):errors.append('candidate eligibility evidence missing')
        if w.get('contains_ground_truth_features') is not False:errors.append('ground truth leakage check missing or failed')
    return {'status':'FAIL' if errors else 'PASS','errors':sorted(set(errors)),
            'limitations':['This validation depends on complete and independently verified source-run identities and feature provenance.']}
