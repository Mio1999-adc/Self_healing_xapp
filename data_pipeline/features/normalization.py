"""Streaming train-only standardization with explicit missingness."""
import math


def fit_training(records, training_ids):
    allowed=set(training_ids)
    if not allowed:raise ValueError('training identities must be provided')
    stats={}
    for record in records:
        if record.get('episode_id') not in allowed:
            raise ValueError('normalization fitting received a non-training episode')
        feature=record.get('feature'); value=record.get('value')
        if not isinstance(feature,str) or not feature:raise ValueError('feature name is required')
        if value is None:continue
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('invalid numeric value')
        s=stats.setdefault(feature,{'count':0,'mean':0.0,'m2':0.0})
        s['count']+=1;delta=value-s['mean'];s['mean']+=delta/s['count'];s['m2']+=delta*(value-s['mean'])
    return {key:{'count':v['count'],'mean':v['mean'],
                 'scale':math.sqrt(v['m2']/v['count']) or 1.0,
                 'constant':v['m2']==0} for key,v in stats.items()}


def transform(value, feature, stats):
    if value is None:return {'value':0.0,'available':False}
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('invalid numeric value')
    if feature not in stats:raise ValueError('feature lacks training statistics')
    result=(value-stats[feature]['mean'])/stats[feature]['scale']
    if not math.isfinite(result):raise ValueError('nonfinite transformed value')
    return {'value':result,'available':True}


def fit_robust_training(records, training_ids, *, log_features=(), max_values=100000):
    """Fit medians and IQRs to bounded, nonduplicated training observations.

    This in-memory implementation rejects larger inputs instead of silently
    sampling; callers may split or use an external streaming quantile tool.
    """
    import statistics
    allowed=set(training_ids);logs=set(log_features);groups={};count=0
    if not allowed or max_values<1:raise ValueError('Training identities and positive bound required')
    for item in records:
        if item.get('episode_id') not in allowed:raise ValueError('Normalization received non-training observation')
        feature=item.get('feature');value=item.get('value')
        if not isinstance(feature,str) or not feature:raise ValueError('Feature name required')
        if value is None:continue
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('Invalid numeric value')
        if feature in logs:
            if value<0:raise ValueError('log1p requires nonnegative values')
            value=math.log1p(value)
        count+=1
        if count>max_values:raise ValueError('Robust normalization bound exceeded')
        groups.setdefault(feature,[]).append(float(value))
    def percentile(values,p):
        x=sorted(values);pos=(len(x)-1)*p;lo=int(pos);hi=min(lo+1,len(x)-1)
        return x[lo]+(x[hi]-x[lo])*(pos-lo)
    stats={}
    for name,vals in groups.items():
        q1,q3=percentile(vals,.25),percentile(vals,.75);scale=q3-q1
        stats[name]={'count':len(vals),'center':statistics.median(vals),'scale':scale or 1.,'constant':max(vals)==min(vals),'zero_iqr':scale==0,'log1p':name in logs}
    return {'schema_version':'robust-normalization-v1','training_ids':sorted(allowed),'features':stats}


def transform_robust(value,feature,artifact):
    if value is None:return {'value':0.,'available':False}
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('Invalid numeric value')
    if artifact.get('schema_version')!='robust-normalization-v1' or feature not in artifact['features']:raise ValueError('Missing training transformation')
    spec=artifact['features'][feature]
    if spec['log1p']:
        if value<0:raise ValueError('log1p requires nonnegative values')
        value=math.log1p(value)
    return {'value':(value-spec['center'])/spec['scale'],'available':True}
