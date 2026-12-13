"""Group-level partitioning; never split windows from one source run."""
import random


def grouped_split(episodes, seed=0):
    """Assign independent source groups once; return episode IDs by split.

    This deliberately refuses fewer than three groups. It does not claim class
    stratification or statistical adequacy, which callers must assess separately.
    """
    if not isinstance(seed,int) or isinstance(seed,bool):raise ValueError('seed must be an integer')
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
    n=len(keys); train=max(1,min(n-2,round(n*.70))); validation=max(1,min(n-train-1,round(n*.15)))
    mapping={'train':keys[:train], 'validation':keys[train:train+validation], 'test':keys[train+validation:]}
    return {'seed':seed,'groups':mapping,'episodes':{split:sorted(e for g in group_ids for e in groups[g]) for split,group_ids in mapping.items()},
            'note':'Grouped random partition; class balance and source dependence require independent validation.'}
