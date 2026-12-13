"""Explicit adapters from common snapshot records to current research APIs.

Only observable fields are read. Callers must establish source provenance,
temporal order and method suitability before scientific use.
"""
import math


def _validate(snapshots):
    if not snapshots:raise ValueError('At least one snapshot required')
    cases={s['case_id'] for s in snapshots};times=[s['timestamp'] for s in snapshots]
    if len(cases)!=1 or any(not isinstance(t,(int,float)) or isinstance(t,bool) or not math.isfinite(t) for t in times) or any(a>=b for a,b in zip(times,times[1:])):
        raise ValueError('Snapshots must belong to one case and have increasing timestamps')
    for snap in snapshots:
        if len(snap['features'])!=len(set(snap['features'])):raise ValueError('Duplicate feature names')
        identities=[n['id'] for n in snap['nodes']]
        if len(identities)!=len(set(identities)):raise ValueError('Duplicate component identity')
        for n in snap['nodes']:
            if len(n['values'])!=len(snap['features']) or len(n['available'])!=len(snap['features']):raise ValueError('Invalid feature dimensions')
            if any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v,a in zip(n['values'],n['available']) if a):raise ValueError('Invalid observed feature')
    return snapshots


def ric_rule_observations(snapshots,feature_mapping):
    """Make B1 inputs; mapping explicitly assigns compatible feature units."""
    if set(feature_mapping)-{'cpu','memory','latency'}:raise ValueError('Unsupported RIC rule feature')
    for snap in _validate(snapshots):
        components={}
        for node in snap['nodes']:
            values={}
            for dest,source in feature_mapping.items():
                if source in snap['features']:
                    i=snap['features'].index(source)
                    if node['available'][i]:values[dest]=node['values'][i]
            components[node['id']]=values
        yield {'timestamp':snap['timestamp'],'components':components,
               'candidates':[n['id'] for n in snap['nodes'] if n.get('active') and n.get('candidate')]}


def baro_observations(snapshots,features):
    """Make B3 replay inputs; reject missing values instead of imputing."""
    snapshots=_validate(snapshots);ids=sorted(n['id'] for n in snapshots[0]['nodes'] if n.get('active'))
    if not ids or not features or len(set(features))!=len(features):raise ValueError('Active components and distinct features required')
    names=[component+'|'+f for component in ids for f in features];mapping={component+'|'+f:component for component in ids for f in features}
    if len(names)!=len(set(names)):raise ValueError('Ambiguous metric identifiers')
    result=[]
    for snap in snapshots:
        lookup={n['id']:n for n in snap['nodes']};values={}
        for component in ids:
            if component not in lookup or not lookup[component].get('active'):raise ValueError('Dynamic or missing component requires explicit handling')
            for f in features:
                if f not in snap['features']:raise ValueError('Required feature absent')
                i=snap['features'].index(f);node=lookup[component]
                if not node['available'][i]:raise ValueError('Missing BARO value; choose explicit causal preprocessing')
                values[component+'|'+f]=node['values'][i]
        result.append((snap['timestamp'],values))
    return {'metric_names':names,'component_for_metric':mapping,'observations':result}


def microrca_observations(snapshots, *, span_duration_proxy=False):
    """Construct B2 invocation inputs from explicit completed-span summaries.

    A parent-child association is not verified network direction and child span
    duration is not guaranteed to be request latency. This proxy must be opted in.
    """
    if not span_duration_proxy:raise ValueError('Span-duration proxy and its limitations must be explicitly accepted')
    snapshots=_validate(snapshots);seq={};candidates=None
    for snap in snapshots:
        nodes=snap['nodes'];this_candidates={n['id'] for n in nodes if n.get('active') and n.get('candidate')}
        if candidates is None:candidates=this_candidates
        elif candidates!=this_candidates:raise ValueError('Changing candidate sets require explicit handling')
        seen=set()
        for e in snap['edges']:
            if e.get('relation')!='communication' or e.get('evidence')!='completed_parent_child_span_association':continue
            src,dst=e['source'],e['destination']
            if not isinstance(src,int) or not isinstance(dst,int) or not 0<=src<len(nodes) or not 0<=dst<len(nodes):raise ValueError('Invalid edge index')
            latency=e.get('mean_child_span_duration_us')
            if latency is None or not math.isfinite(latency) or latency<0:continue
            key=(nodes[src]['id'],nodes[dst]['id'])
            if key in seen:raise ValueError('Duplicate edge in snapshot')
            seen.add(key);seq.setdefault(key,[]).append(latency/1e6)
    complete={k:v for k,v in seq.items() if len(v)==len(snapshots)}
    used={v for pair in complete for v in pair}
    if not complete or not candidates or not candidates.issubset(used):raise ValueError('Insufficient complete invocation series for eligible candidates')
    return {'invocations':[{'source':a,'destination':b,'latency':v} for (a,b),v in sorted(complete.items())],
            'resources':{},'candidates':sorted(candidates)}


def sage_inputs(snapshot,feature_names,parents):
    """Prepare B6 tensors only when caller supplies a justified dependency DAG."""
    import torch
    _validate([snapshot]);nodes={n['id']:n for n in snapshot['nodes'] if n.get('active')}
    if not nodes or set(parents)!=set(nodes) or set(feature_names)!=set(nodes):raise ValueError('Explicit DAG and feature selection required for all active nodes')
    values={};order=list(feature_names)
    for node,names in feature_names.items():
        if not names or any(p not in order[:order.index(node)] for p in parents[node]):raise ValueError('DAG must follow topological feature order')
        v=[]
        for name in names:
            if name not in snapshot['features']:raise ValueError('Required Sage feature absent')
            i=snapshot['features'].index(name)
            if not nodes[node]['available'][i]:raise ValueError('Missing Sage feature; no imputation is assumed')
            v.append(nodes[node]['values'][i])
        values[node]=torch.tensor([v],dtype=torch.float32)
    return values


def proposed_sequence(pyg_sequence):
    """Convert already constructed PyG batches using the existing model adapter."""
    from research_ml.pyg_adapter import temporal_batch_from_pyg
    return temporal_batch_from_pyg(pyg_sequence)
