"""Simple inspection of bounded graph snapshot iterables."""
from collections import Counter

def inspect_snapshots(snapshots):
    counts=Counter();features=Counter();available=Counter();cases=set();last={}
    for s in snapshots:
        case=s['case_id'];t=s['timestamp'];cases.add(case)
        if case in last and t<=last[case]:raise ValueError('Case timestamps must increase')
        last[case]=t;counts['snapshots']+=1;counts['nodes']+=len(s['nodes']);counts['edges']+=len(s['edges'])
        for n in s['nodes']:
            if len(n['available'])!=len(s['features']):raise ValueError('Invalid feature mask')
            for feature,mask in zip(s['features'],n['available']):features[feature]+=1;available[feature]+=int(bool(mask))
    return {'case_count':len(cases),'cases':sorted(cases),'counts':dict(counts),
            'feature_coverage':{f:{'available':available[f],'total':total} for f,total in features.items()}}


def plot_feature_coverage(report):
    import matplotlib.pyplot as plt
    data=report['feature_coverage'];names=sorted(data);values=[data[n]['available']/data[n]['total'] if data[n]['total'] else 0 for n in names]
    fig,ax=plt.subplots();ax.barh(names,values);ax.set_xlim(0,1);ax.set_xlabel('Observed fraction');fig.tight_layout();return fig
