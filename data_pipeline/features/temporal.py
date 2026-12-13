"""Causal, single-series timestamp processing with explicit missingness."""
import math


def resample_last(observations,cutoffs,max_age):
    """Last observed value at or before each cutoff, never a future value.

    Observations are (timestamp, value). No cross-case merging is performed.
    None/nonfinite values are unknown and do not replace a known observation.
    """
    if max_age<0:raise ValueError('max_age must be nonnegative')
    observations=iter(observations);pending=next(observations,None);last=None;prev_obs=None;prev_cut=None
    for cutoff in cutoffs:
        if not math.isfinite(cutoff) or (prev_cut is not None and cutoff<=prev_cut):raise ValueError('Cutoffs must strictly increase')
        prev_cut=cutoff
        while pending is not None and pending[0]<=cutoff:
            timestamp,value=pending
            if not math.isfinite(timestamp) or (prev_obs is not None and timestamp<=prev_obs):raise ValueError('Observation timestamps must strictly increase')
            prev_obs=timestamp
            if value is not None and not isinstance(value,bool) and isinstance(value,(int,float)) and math.isfinite(value):last=(timestamp,float(value))
            pending=next(observations,None)
        valid=last is not None and cutoff-last[0]<=max_age
        yield {'timestamp':cutoff,'value':last[1] if valid else None,'available':valid,'source_timestamp':last[0] if valid else None}


def counter_rate(previous,current):
    """Return an explicit unavailable result for counter resets or invalid samples."""
    t0,v0=previous;t1,v1=current
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (t0,v0,t1,v1)) or t1<=t0:raise ValueError('Invalid counter samples')
    if v0<0 or v1<0:raise ValueError('Counters cannot be negative')
    if v1<v0:return {'value':None,'available':False,'reason':'counter_reset'}
    return {'value':(v1-v0)/(t1-t0),'available':True,'reason':None}


def summarize_window(observations,cutoff):
    """Summarize available samples at or before a cutoff without interpolation."""
    values=[];missing=0;previous=None
    for timestamp,value in observations:
        if not isinstance(timestamp,(int,float)) or isinstance(timestamp,bool) or not math.isfinite(timestamp) or timestamp>cutoff or (previous is not None and timestamp<=previous):raise ValueError('Invalid, unordered or future observation')
        previous=timestamp
        if value is None:missing+=1;continue
        if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value):raise ValueError('Invalid observed value')
        values.append(float(value))
    return {'count':len(values),'missing':missing,'mean':sum(values)/len(values) if values else None,
            'min':min(values) if values else None,'max':max(values) if values else None,'last':values[-1] if values else None,'cutoff':cutoff}
