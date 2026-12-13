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
