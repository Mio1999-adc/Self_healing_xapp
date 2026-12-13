"""Translate typed PyG HeteroData snapshots to the model's explicit input contract."""
import torch
from .temporal_relational import NODE_TYPES


def _node_ids(store, field, n):
    """PyG batches string lists as one list per graph, not per node."""
    values = list(getattr(store, field))
    if values and isinstance(values[0], (list, tuple)):
        if not hasattr(store, 'ptr') or len(values) != len(store.ptr)-1:
            raise ValueError('Invalid batched identity groups')
        ptr = store.ptr.tolist()
        if any(len(group) != ptr[i+1]-ptr[i] for i,group in enumerate(values)):
            raise ValueError('Identity group size mismatch')
        values = [item for group in values for item in group]
    if len(values) != n: raise ValueError('Identity count mismatch')
    return values


def snapshot_from_pyg(data):
    nodes={};edges={}
    for kind in data.node_types:
        if kind not in NODE_TYPES:raise ValueError('Unsupported node type: '+kind)
        s=data[kind];x=s.x;n=len(x)
        if not hasattr(s,'logical_id'):raise ValueError('Stable logical_id required')
        ids=_node_ids(s, 'logical_id', n)
        node={'x':x,'feature_mask':s.feature_mask,'active':s.active.bool(),'ids':ids,
              'batch':s.batch if hasattr(s,'batch') else torch.zeros(n,dtype=torch.long,device=x.device)}
        if hasattr(s,'runtime_id'):node['runtime_ids']=_node_ids(s, 'runtime_id', n)
        if hasattr(s,'candidate_mask'):node['candidate_mask']=s.candidate_mask
        nodes[kind]=node
    for key in data.edge_types:
        s=data[key];edge={'edge_index':s.edge_index}
        if hasattr(s,'weight'):edge['weight']=s.weight
        if hasattr(s,'weight_mask'):edge['weight_mask']=s.weight_mask
        edges[key]=edge
    return {'nodes':nodes,'edges':edges}


def temporal_batch_from_pyg(sequence):
    if not sequence:raise ValueError('Temporal sequence required')
    return [snapshot_from_pyg(snapshot) for snapshot in sequence]
