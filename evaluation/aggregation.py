"""Independent-case aggregation and matched comparisons."""
import math
import random
import statistics


def _quantile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def aggregate_results(records,group_by,independent_unit='case_id',value_key='value',confidence_level=.95,bootstrap_samples=1000,seed=0):
    if not group_by or not 0<confidence_level<1 or bootstrap_samples<1:raise ValueError('Invalid aggregation configuration')
    grouped={}
    for r in records:
        value=r.get(value_key);unit=r.get(independent_unit)
        if unit is None or value is None:continue
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('Invalid value')
        key=tuple(r[k] for k in group_by);grouped.setdefault(key,{}).setdefault(unit,[]).append(float(value))
    out=[];rng=random.Random(seed)
    for key,units in sorted(grouped.items(),key=lambda x:str(x[0])):
        # Multiple windows are averaged within each independent case first.
        values=[statistics.mean(x) for _,x in sorted(units.items(),key=lambda x:str(x[0]))];n=len(values)
        interval=None
        if n>=2:
            boot=sorted(statistics.mean(rng.choice(values) for _ in values) for _ in range(bootstrap_samples))
            tail=(1-confidence_level)/2
            interval=[boot[int(tail*(len(boot)-1))],boot[int((1-tail)*(len(boot)-1))]]
        out.append({**dict(zip(group_by,key)),'independent_units':n,'mean':statistics.mean(values),'median':statistics.median(values),
                    'std':statistics.stdev(values) if n>1 else None,'q1':_quantile(values,.25),'q3':_quantile(values,.75),'iqr':_quantile(values,.75)-_quantile(values,.25),'minimum':min(values),'maximum':max(values),'bootstrap_mean_ci':interval,
                    'confidence_level':confidence_level,'bootstrap_seed':seed})
    return out


def paired_comparison(records,baseline,proposed,*,case_key='case_id',method_key='method',value_key='value',lower_is_better=False):
    lookup={}
    for row in records:
        if row[method_key] not in (baseline,proposed):continue
        key=(row[case_key],row[method_key])
        if key in lookup:raise ValueError('Duplicate case/method; aggregate repetitions first')
        value=row[value_key]
        if not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('Invalid comparison value')
        lookup[key]=float(value)
    base={case for case,method in lookup if method==baseline};new={case for case,method in lookup if method==proposed};shared=sorted(base&new)
    if not shared:return {'status':'INSUFFICIENT_DATA','paired_cases':0,'baseline_only':len(base),'proposed_only':len(new)}
    b=statistics.mean(lookup[(case,baseline)] for case in shared);p=statistics.mean(lookup[(case,proposed)] for case in shared)
    return {'status':'AVAILABLE','paired_cases':len(shared),'baseline_only':len(base-new),'proposed_only':len(new-base),
            'baseline_mean':b,'proposed_mean':p,'absolute_difference':p-b,
            'relative_change':((b-p) if lower_is_better else (p-b))/b if b else None,
            'speedup':b/p if lower_is_better and p else None}
