"""Figures derived solely from caller-supplied measurements."""

def plot_series(records,*,x,y,group=None,xlabel=None,ylabel=None,figsize=(6,4)):
    import matplotlib.pyplot as plt
    if not records:raise ValueError('Measurements required')
    fig,ax=plt.subplots(figsize=figsize);groups={}
    for row in records:groups.setdefault(row[group] if group else 'observed',[]).append(row)
    for label,rows in groups.items():
        ordered=sorted(rows,key=lambda r:r[x]);ax.plot([r[x] for r in ordered],[r[y] for r in ordered],label=str(label))
    ax.set_xlabel(xlabel or x);ax.set_ylabel(ylabel or y)
    if group:ax.legend()
    fig.tight_layout();return fig
