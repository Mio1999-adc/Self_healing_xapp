"""Explicit causal reference topology for static-topology comparisons."""

def static_topology(snapshots,reference,reference_time,window_start_time):
    if not snapshots or reference_time>window_start_time:raise ValueError('Reference topology must predate or equal window start')
    current=snapshots[-1]['nodes'];nodes=reference['nodes']
    if set(current)!=set(nodes):raise ValueError('Reference and final node types differ')
    for kind in nodes:
        a,b=nodes[kind],current[kind]
        if a['ids']!=b['ids'] or a['batch'].tolist()!=b['batch'].tolist() or a.get('runtime_ids')!=b.get('runtime_ids'):
            raise ValueError('Reference topology requires identical ordered node identities')
    result=list(snapshots);result[-1]={**result[-1],'edges':reference.get('edges',{})}
    return result
