"""Group-level partitioning; never split windows from one source run."""
import random


def grouped_split(episodes, seed=0, ratios=(.70,.15,.15)):
    """Assign independent source groups once; return episode IDs by split.

    This deliberately refuses fewer than three groups. It does not claim class
    stratification or statistical adequacy, which callers must assess separately.
    """
    if not isinstance(seed,int) or isinstance(seed,bool):raise ValueError('seed must be an integer')
    if len(ratios)!=3 or any(not isinstance(x,(int,float)) or isinstance(x,bool) or not 0<x<1 for x in ratios) or abs(sum(ratios)-1)>1e-9:raise ValueError('Three positive ratios summing to one required')
    groups={}; seen=set()
    for record in episodes:
        episode,group=record.get('episode_id'),record.get('source_group')
        if not isinstance(episode,str) or not episode or not isinstance(group,str) or not group:
            raise ValueError('episode_id and source_group are required')
        if episode in seen:raise ValueError('duplicate episode identity')
        seen.add(episode);groups.setdefault(group,[]).append(episode)
    keys=sorted(groups)
    if len(keys)<3:raise ValueError('at least three independent source groups are required')
    random.Random(seed).shuffle(keys)
    n=len(keys); train=max(1,min(n-2,round(n*ratios[0]))); validation=max(1,min(n-train-1,round(n*ratios[1])))
    mapping={'train':keys[:train], 'validation':keys[train:train+validation], 'test':keys[train+validation:]}
    return {'seed':seed,'ratios':list(ratios),'groups':mapping,'episodes':{split:sorted(e for g in group_ids for e in groups[g]) for split,group_ids in mapping.items()},
            'note':'Grouped random partition; class balance and source dependence require independent validation.'}
