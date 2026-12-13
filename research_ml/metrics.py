"""Metrics that report unsupported or undefined cases rather than invented zeros."""
import math


def root_cause_metrics(records,ks=(1,3,5)):
    """Rank by descending score, breaking ties by stable candidate ID.

    Missing roots count as failures for Hits@k, MRR and candidate recall; mean
    rank is reported separately only for present roots.
    """
    if not records:return {'support':0,'candidate_recall':None,'mrr':None,'mean_present_rank':None,'hits':{str(k):None for k in ks}}
    records=[r for r in records if r.get('root') is not None and r.get('supervised',True)]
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


def anomaly_metrics(records, threshold=.5):
    """Binary metrics over explicitly supervised observations; ties handled as groups."""
    rows=[]; excluded=0
    for r in records:
        if not r.get('supervised', True): excluded+=1; continue
        y=r.get('label'); score=r.get('score')
        if y not in (0,1) or score is None or not math.isfinite(float(score)):
            raise ValueError('Invalid supervised anomaly observation')
        rows.append((float(score),int(y)))
    n=len(rows); positives=sum(y for _,y in rows); negatives=n-positives
    tp=sum(y==1 and s>=threshold for s,y in rows); fp=sum(y==0 and s>=threshold for s,y in rows)
    fn=positives-tp; tn=negatives-fp
    precision=tp/(tp+fp) if tp+fp else None
    recall=tp/positives if positives else None
    f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None
    # Average precision is the step-wise area under the precision-recall curve.
    ranked=sorted(rows, reverse=True); seen=hits=0; ap=0.; concordant=0.; prior_negative=0; i=0
    while i<len(ranked):
        j=i+1
        while j<len(ranked) and ranked[j][0]==ranked[i][0]: j+=1
        group=ranked[i:j]; gp=sum(y for _,y in group); gn=len(group)-gp
        seen+=len(group); hits+=gp
        if positives: ap += (gp/positives)*(hits/seen)
        # Higher-scored positives beat lower-scored negatives; ties count half.
        prior_negative += gn
        concordant += gp*(negatives-prior_negative+0.5*gn)
        i=j
    return {'support':n,'excluded':excluded,'positives':positives,'negatives':negatives,
            'accuracy':(tp+tn)/n if n else None,'specificity':tn/negatives if negatives else None,'false_negative_rate':fn/positives if positives else None,
            'precision':precision,'recall':recall,'f1':f1,
            'false_positive_rate':fp/negatives if negatives else None,
            'average_precision':ap if positives else None,
            'roc_auc':concordant/(positives*negatives) if positives and negatives else None,
            'confusion':{'tp':tp,'fp':fp,'tn':tn,'fn':fn}}


def classification_metrics(records, classes):
    """Confusion and per-class metrics; absent-class recall is undefined."""
    if not classes or len(set(classes)) != len(classes): raise ValueError('Unique classes required')
    order={c:i for i,c in enumerate(classes)};matrix=[[0]*len(classes) for _ in classes];excluded=0
    for r in records:
        if not r.get('supervised',True):excluded+=1;continue
        if r.get('label') not in order or r.get('prediction') not in order:raise ValueError('Unknown class')
        matrix[order[r['label']]][order[r['prediction']]]+=1
    support=sum(map(sum,matrix)); per={}; weighted=0.;f1s=[];recalls=[];precisions=[]
    for i,c in enumerate(classes):
        tp=matrix[i][i]; actual=sum(matrix[i]); predicted=sum(row[i] for row in matrix)
        p=tp/predicted if predicted else None;r=tp/actual if actual else None
        f=2*tp/(actual+predicted) if actual+predicted else None
        if actual: recalls.append(r);weighted+=actual*(f or 0.)
        if f is not None:f1s.append(f)
        if p is not None:precisions.append(p)
        per[str(c)]={'support':actual,'precision':p,'recall':r,'f1':f}
    return {'support':support,'excluded':excluded,'accuracy':sum(matrix[i][i] for i in range(len(classes)))/support if support else None,
            'balanced_accuracy':sum(recalls)/len(recalls) if recalls else None,
            'macro_precision':sum(precisions)/len(precisions) if precisions else None,'macro_recall':sum(recalls)/len(recalls) if recalls else None,
            'micro_f1':sum(matrix[i][i] for i in range(len(classes)))/support if support else None,
            'normalized_confusion_matrix':[[v/sum(row) if sum(row) else None for v in row] for row in matrix],
            'macro_f1':sum(f1s)/len(f1s) if f1s else None,'weighted_f1':weighted/support if support else None,
            'classes':list(classes),'confusion_matrix':matrix,'per_class':per}


def detection_delay(records):
    """Case-level detection delays; missing detections remain explicit."""
    delays=[];missing=0;unsupported=0
    for record in records:
        onset=record.get('onset');detected=record.get('detected')
        if onset is None:unsupported+=1;continue
        if not math.isfinite(float(onset)):raise ValueError('Invalid onset')
        if detected is None:missing+=1;continue
        if not math.isfinite(float(detected)) or detected<onset:raise ValueError('Detection precedes onset or is nonfinite')
        delays.append(float(detected-onset))
    return {'detected':len(delays),'missing':missing,'unsupported':unsupported,'mean_delay':sum(delays)/len(delays) if delays else None,'delays':delays}
