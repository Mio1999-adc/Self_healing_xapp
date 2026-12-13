"""Offline evaluation of independently observed diagnosis and recovery records."""
import math
import statistics
from research_ml.metrics import anomaly_metrics,classification_metrics,root_cause_metrics


def evaluate_detection(records,threshold=.5):
    result=anomaly_metrics(records,threshold)
    result['status']='AVAILABLE' if result['support'] else 'INSUFFICIENT_DATA'
    result['primary_pr_metric']='average_precision_step_area'
    return result


def evaluate_classification(records,classes):
    result=classification_metrics(records,classes);result['status']='AVAILABLE' if result['support'] else 'INSUFFICIENT_DATA';return result


def evaluate_rca(records,ks=(1,3,5)):
    if any(not isinstance(k,int) or k<=0 for k in ks):raise ValueError('K must be positive')
    eligible=[r for r in records if r.get('root') is not None and r.get('supervised',True)]
    result=root_cause_metrics(eligible,ks);result['excluded']=len(records)-len(eligible)
    ranks=[]
    for r in eligible:
        ranked=[x[0] for x in sorted(zip(r['candidates'],r['scores']),key=lambda x:(-x[1],x[0]))]
        if r['root'] in ranked:ranks.append(ranked.index(r['root'])+1)
    result['missing_roots']=len(eligible)-len(ranks);result['median_present_rank']=statistics.median(ranks) if ranks else None
    result['conditional_mrr']=sum(1/x for x in ranks)/len(ranks) if ranks else None
    result['status']='AVAILABLE' if eligible else 'INSUFFICIENT_DATA';return result


def evaluate_impact(predicted,observed,eligible,*,independently_verified=False):
    if not independently_verified:return {'status':'INSUFFICIENT_DATA','reason':'Independent impact observations required'}
    p,o,u=set(predicted),set(observed),set(eligible)
    if not p<=u or not o<=u:raise ValueError('Impact sets must be eligible')
    tp=len(p&o);fp=len(p-o);fn=len(o-p);neg=len(u-o)
    return {'status':'AVAILABLE','precision':tp/len(p) if p else None,'recall':tp/len(o) if o else None,
            'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,'jaccard':tp/len(p|o) if p|o else None,
            'false_affected_rate':fp/neg if neg else None,'missed_affected_rate':fn/len(o) if o else None,
            'tp':tp,'fp':fp,'fn':fn}


def evaluate_reliability(intervals):
    """Integrate nonoverlapping [start,end) intervals with verified state sets.

    Each interval has eligible, healthy, degraded and unknown component IDs.
    No inference is made for components whose telemetry is missing.
    """
    total={'healthy_component_seconds':0.,'degraded_component_seconds':0.,'unknown_component_seconds':0.,'observation_seconds':0.};previous=None;per={}
    for r in sorted(intervals,key=lambda x:x['start']):
        start,end=r['start'],r['end']
        if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (start,end)) or end<=start or (previous is not None and start<previous):raise ValueError('Intervals must be valid and nonoverlapping')
        previous=end;duration=end-start;sets=[set(r[x]) for x in ('healthy','degraded','unknown')];eligible=set(r['eligible'])
        if any(sets[i]&sets[j] for i in range(3) for j in range(i+1,3)) or set.union(*sets)!=eligible:raise ValueError('Each eligible component requires exactly one observation state')
        total['observation_seconds']+=duration
        for state,group in zip(('healthy','degraded','unknown'),sets):
            total[state+'_component_seconds']+=duration*len(group)
            for component in group:per.setdefault(component,{'healthy':0.,'degraded':0.,'unknown':0.})[state]+=duration
    known=total['healthy_component_seconds']+total['degraded_component_seconds'];all_time=known+total['unknown_component_seconds']
    return {'status':'AVAILABLE' if intervals else 'INSUFFICIENT_DATA',**total,'affected_xapp_seconds':total['degraded_component_seconds'],
            'availability_known_time':total['healthy_component_seconds']/known if known else None,
            'known_coverage':known/all_time if all_time else None,'per_component':per}


def evaluate_recovery(episodes,stabilization_seconds=0):
    """Only count verified functional restoration followed by stabilization."""
    if not isinstance(stabilization_seconds,(int,float)) or not math.isfinite(stabilization_seconds) or stabilization_seconds<0:raise ValueError('Invalid stabilization period')
    times=[];failed=timeout=censored=success=0;details=[]
    for e in episodes:
        onset=e.get('verified_fault_onset');restored=e.get('functional_restoration');stable=e.get('stabilization_complete');outcome=e.get('outcome')
        if outcome not in ('failed','timeout','success','ongoing'):raise ValueError('Invalid recovery outcome')
        if outcome=='success':
            if onset is None or restored is None or stable is None or not e.get('functional_verified') or not onset<=restored<=stable or stable-restored<stabilization_seconds:raise ValueError('Success requires independently verified stable functional restoration')
            times.append(restored-onset);success+=1
        elif outcome=='failed':failed+=1
        elif outcome=='timeout':timeout+=1
        else:censored+=1
        details.append({'episode_id':e.get('episode_id'),'outcome':outcome,'censor_time':e.get('observation_end') if outcome!='success' else None})
    n=len(episodes);times.sort()
    def percentile(p):
        if not times:return None
        x=(len(times)-1)*p;i=int(x);return times[i]+(times[min(i+1,len(times)-1)]-times[i])*(x-i)
    return {'status':'AVAILABLE' if n else 'INSUFFICIENT_DATA','episodes':n,'successes':success,'failed':failed,'timeouts':timeout,'ongoing':censored,
            'success_rate':success/n if n else None,'successful_mean_recovery_seconds':sum(times)/len(times) if times else None,
            'successful_median_recovery_seconds':statistics.median(times) if times else None,'successful_p95_recovery_seconds':percentile(.95),'episodes_detail':details}


def detection_summary(episodes):
    """Detection delays use verified fault onset, not scheduled injection time."""
    delays=[];missed=censored=unsupported=0;false_alarms=0;hours=0.
    for e in episodes:
        onset=e.get('verified_fault_onset');detection=e.get('first_valid_detection');deadline=e.get('observation_end')
        count=e.get('false_alarms',0);duration=e.get('observation_seconds',0)
        if not isinstance(count,int) or count<0 or not isinstance(duration,(int,float)) or not math.isfinite(duration) or duration<0:raise ValueError('Invalid observation duration or false alarm count')
        if any(v is not None and (not isinstance(v,(int,float)) or not math.isfinite(v)) for v in (onset,detection,deadline)):raise ValueError('Invalid event timestamp')
        false_alarms+=count;hours+=duration/3600
        if onset is None:unsupported+=1;continue
        if detection is not None and detection>=onset and (deadline is None or detection<=deadline):delays.append(float(detection-onset))
        elif e.get('censored',False):censored+=1
        else:missed+=1
    delays.sort();n=len(delays)+missed+censored
    def pct(p):
        if not delays:return None
        z=(len(delays)-1)*p;i=int(z);return delays[i]+(delays[min(i+1,len(delays)-1)]-delays[i])*(z-i)
    return {'status':'AVAILABLE' if n else 'INSUFFICIENT_DATA','detected':len(delays),'missed':missed,'censored':censored,'missing_onset':unsupported,
            'mean_delay':statistics.mean(delays) if delays else None,'median_delay':statistics.median(delays) if delays else None,
            'p95_delay':pct(.95),'missed_rate':missed/n if n else None,'false_alarms':false_alarms,
            'false_alarms_per_observation_hour':false_alarms/hours if hours else None}


def recovery_cost(components,weights):
    """Weighted sum only of explicitly measured, pre-normalized components."""
    if not weights or set(weights)-set(components):return {'status':'INSUFFICIENT_DATA','weighted_cost':None,'components':components,'weights':weights}
    for name,weight in weights.items():
        value=components[name]
        if not isinstance(value,(int,float)) or not math.isfinite(value) or value<0 or not isinstance(weight,(int,float)) or not math.isfinite(weight) or weight<0:raise ValueError('Finite nonnegative normalized costs and weights required')
    return {'status':'AVAILABLE','weighted_cost':sum(components[k]*v for k,v in weights.items()),'components':components,'weights':weights,
            'note':'Caller is responsible for valid dimensionless normalization; not a monetary cost'}
