"""Translate typed PyG HeteroData snapshots to the model's explicit input contract."""
import torch
from .temporal_relational import NODE_TYPES


def snapshot_from_pyg(data):
    nodes={};edges={}
    for kind in data.node_types:
        if kind not in NODE_TYPES:raise ValueError('Unsupported node type: '+kind)
        s=data[kind];x=s.x;n=len(x)
        if not hasattr(s,'logical_id'):raise ValueError('Stable logical_id required')
        ids=list(s.logical_id)
        node={'x':x,'feature_mask':s.feature_mask,'active':s.active.bool(),'ids':ids,
              'batch':s.batch if hasattr(s,'batch') else torch.zeros(n,dtype=torch.long,device=x.device)}
        if hasattr(s,'runtime_id'):node['runtime_ids']=list(s.runtime_id)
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
