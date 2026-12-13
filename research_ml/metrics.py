"""Metrics that report unsupported or undefined cases rather than invented zeros."""
import math


def root_cause_metrics(records,ks=(1,3,5)):
    """Rank by descending score, breaking ties by stable candidate ID.

    Missing roots count as failures for Hits@k, MRR and candidate recall; mean
    rank is reported separately only for present roots.
    """
    if not records:return {'support':0,'candidate_recall':None,'mrr':None,'mean_present_rank':None,'hits':{str(k):None for k in ks}}
    ranks=[]; sizes=[]
    for rec in records:
        ids=rec['candidates'];scores=rec['scores'];root=rec['root']
        if len(ids)!=len(scores) or len(set(ids))!=len(ids) or any(not math.isfinite(float(v)) for v in scores):raise ValueError('Invalid candidates or scores')
        if any(not isinstance(x,str) for x in ids):raise ValueError('Candidate IDs must be strings')
        ranked=sorted(zip(ids,scores),key=lambda x:(-x[1],x[0]));ids_ranked=[x[0] for x in ranked]
        sizes.append(len(ids));ranks.append(ids_ranked.index(root)+1 if root in ids_ranked else None)
    n=len(records);present=[r for r in ranks if r is not None]
    return {'support':n,'candidate_recall':len(present)/n,'mrr':sum(1/r for r in present)/n,
            'mean_present_rank':sum(present)/len(present) if present else None,
            'mean_candidate_count':sum(sizes)/n,'hits':{str(k):sum(r is not None and r<=k for r in ranks)/n for k in ks}}
