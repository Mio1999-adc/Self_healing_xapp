"""Temporal relational diagnosis model, corresponding to manuscript equations 33–47.

Input snapshots contain per-type tensors and stable logical IDs. A sequence is
causal and ordered by the caller. Container runtime IDs isolate replacement
histories. Graph edges always refer to local node indices within a snapshot.
No infrastructure services or PyG are imported by this module.
"""
import torch
from torch import nn
import torch.nn.functional as F

NODE_TYPES=('xapp','container','ric_service','resource')
RELATIONS=('dependency','communication','resource')


class TemporalRelationalModel(nn.Module):
    def __init__(self, feature_dims, hidden_dim=32, num_failure_classes=6, graph_depth=2,
                 dropout=0.0, use_temporal=True, use_graph=True, use_edge_weights=True,
                 disabled_relations=(), temporal_depth=1, window_length=None, residual=True, enabled_heads=('anomaly','failure','rca'), relation_specific=True):
        super().__init__()
        if not feature_dims or any(t not in NODE_TYPES or not isinstance(d,int) or d<=0 for t,d in feature_dims.items()):raise ValueError('Invalid node feature dimensions')
        if hidden_dim<1 or graph_depth<0 or num_failure_classes<2:raise ValueError('Invalid model dimensions')
        if set(disabled_relations)-set(RELATIONS):raise ValueError('Unknown relation')
        if not isinstance(temporal_depth,int) or temporal_depth<1 or (window_length is not None and (not isinstance(window_length,int) or window_length<1)):raise ValueError('Invalid temporal configuration')
        self.feature_dims=dict(feature_dims);self.hidden_dim=hidden_dim
        self.use_temporal=use_temporal;self.use_graph=use_graph;self.use_edge_weights=use_edge_weights
        if not enabled_heads or set(enabled_heads)-{'anomaly','failure','rca'}:raise ValueError('Invalid prediction heads')
        self.enabled_heads=frozenset(enabled_heads);self.relation_specific=relation_specific
        self.disabled_relations=frozenset(disabled_relations);self.window_length=window_length;self.residual=residual
        self.encoders=nn.ModuleDict({t:nn.Linear(d*2+1,hidden_dim) for t,d in feature_dims.items()})
        self.temporal=nn.ModuleDict({t:nn.GRUCell(hidden_dim,hidden_dim) for t in feature_dims})
        self.temporal_extra=nn.ModuleList(nn.ModuleDict({t:nn.GRUCell(hidden_dim,hidden_dim) for t in feature_dims}) for _ in range(temporal_depth-1))
        self.self_layers=nn.ModuleList(nn.Linear(hidden_dim,hidden_dim) for _ in range(graph_depth))
        self.relation_layers=nn.ModuleList(nn.ModuleDict({r:nn.Linear(hidden_dim,hidden_dim,bias=False) for r in RELATIONS}) for _ in range(graph_depth))
        self.norms=nn.ModuleList(nn.LayerNorm(hidden_dim) for _ in range(graph_depth));self.dropout=nn.Dropout(dropout)
        self.anomaly=nn.Linear(hidden_dim,1);self.failure=nn.Linear(hidden_dim,num_failure_classes);self.rca=nn.Linear(hidden_dim,1)

    def forward(self, snapshots):
        if not snapshots:raise ValueError('At least one snapshot is required')
        if self.window_length is not None and len(snapshots)>self.window_length:raise ValueError('Temporal sequence exceeds configured window length')
        history={};last=None
        for step in snapshots:
            nodes=step['nodes'];encoded={}; identities={}
            for t,store in nodes.items():
                if t not in self.encoders:raise ValueError('Unexpected node type: '+t)
                x=store['x'];mask=store['feature_mask'].bool();active=store['active'].bool(); ids=store['ids'];batch=store['batch'].long()
                if x.ndim!=2 or x.shape[1]!=self.feature_dims[t] or mask.shape!=x.shape or len(ids)!=len(x) or active.shape!=(len(x),) or batch.shape!=(len(x),):raise ValueError('Invalid node tensor dimensions')
                if not torch.isfinite(x[mask]).all():raise ValueError('Nonfinite observed feature')
                runtime=store.get('runtime_ids',[None]*len(ids))
                if len(runtime)!=len(ids):raise ValueError('Runtime identity length mismatch')
                if t=='container' and any(not isinstance(r,str) or not r for r in runtime):raise ValueError('Container runtime identity required')
                keys=[(int(batch[i].item()),t,ids[i],runtime[i] if t=='container' else None) for i in range(len(ids))]
                if any(not isinstance(k[2],str) or not k[2] for k in keys) or len(keys)!=len(set(keys)):raise ValueError('Node identities must be unique within each graph')
                inp=torch.cat([torch.where(mask,x,torch.zeros_like(x)),mask.to(x.dtype),active[:,None].to(x.dtype)],dim=1)
                projected=F.relu(self.encoders[t](inp));values=[]
                for i,key in enumerate(keys):
                    old=history.get(key,projected.new_zeros(self.hidden_dim))
                    val=self.temporal[t](projected[i],old) if self.use_temporal else projected[i]
                    val=torch.where(active[i],val,old);history[key]=val
                    for layer, cells in enumerate(self.temporal_extra):
                        layer_key=key+(layer+1,); old_layer=history.get(layer_key,projected.new_zeros(self.hidden_dim))
                        next_val=cells[t](val,old_layer) if self.use_temporal else val
                        val=torch.where(active[i],next_val,old_layer);history[layer_key]=val
                    values.append(val)
                encoded[t]=torch.stack(values) if values else projected.new_empty((0,self.hidden_dim))
                identities[t]=keys
            last=(step,encoded,identities)
        step,h,identities=last
        if self.use_graph:
            for layer in range(len(self.self_layers)):
                totals={r:{t:torch.zeros_like(v) for t,v in h.items()} for r in RELATIONS}
                denoms={r:{t:v.new_zeros((len(v),1)) for t,v in h.items()} for r in RELATIONS}
                for edge_type,edge in step.get('edges',{}).items():
                    src,rel,dst=edge_type
                    if rel not in RELATIONS:raise ValueError('Unknown relation')
                    if rel in self.disabled_relations:continue
                    if src not in h or dst not in h:raise ValueError('Edge references absent node type')
                    index=edge['edge_index'].long()
                    if index.ndim!=2 or index.shape[0]!=2:raise ValueError('Invalid edge index')
                    if index.numel()==0:continue
                    s,d=index[0],index[1]
                    if int(s.min())<0 or int(d.min())<0 or int(s.max())>=len(h[src]) or int(d.max())>=len(h[dst]):raise ValueError('Edge index out of bounds')
                    ns,nd=step['nodes'][src],step['nodes'][dst]
                    if not torch.equal(ns['batch'][s],nd['batch'][d]):raise ValueError('Edge crosses graph boundaries')
                    n=len(s);weights=h[src].new_ones(n)
                    if self.use_edge_weights and 'weight' in edge:
                        observed=edge['weight'];available=edge.get('weight_mask',torch.ones_like(observed,dtype=torch.bool)).bool()
                        if observed.shape!=(n,) or available.shape!=(n,) or not torch.isfinite(observed[available]).all() or (observed[available]<0).any():raise ValueError('Invalid edge weights')
                        weights=torch.where(available,observed,weights)
                    live=(ns['active'][s].bool() & nd['active'][d].bool());weights=weights*live.to(weights.dtype)
                    bucket=rel if self.relation_specific else RELATIONS[0]
                    msg=self.relation_layers[layer][bucket](h[src][s])*weights[:,None]
                    totals[bucket][dst]=totals[bucket][dst].index_add(0,d,msg);denoms[bucket][dst]=denoms[bucket][dst].index_add(0,d,weights[:,None])
                h={t:self.norms[layer]((v if self.residual else torch.zeros_like(v))+self.dropout(F.relu(self.self_layers[layer](v)+sum(totals[r][t]/denoms[r][t].clamp_min(1e-12) for r in RELATIONS)))) for t,v in h.items()}
        out={}
        for t,rep in h.items():
            st=step['nodes'][t];candidate=st.get('candidate_mask',torch.zeros(len(rep),dtype=torch.bool,device=rep.device)).bool() & st['active'].bool()
            if candidate.shape!=(len(rep),):raise ValueError('Invalid candidate mask')
            out[t]={'anomaly_logits':self.anomaly(rep).squeeze(-1),'failure_logits':self.failure(rep),
                    'rca_logits':self.rca(rep).squeeze(-1),'candidate_mask':candidate,'batch':st['batch'].long(),
                    'identities':identities[t],'representation':rep}
        if 'rca' not in self.enabled_heads:
            for v in out.values():
                v.pop('rca_logits')
                if 'anomaly' not in self.enabled_heads:v.pop('anomaly_logits')
                if 'failure' not in self.enabled_heads:v.pop('failure_logits')
            return out
        # Normalization spans all node types within each graph, never across graphs.
        for t in out:out[t]['rca_probability']=torch.zeros_like(out[t]['rca_logits'])
        graphs=sorted({int(v) for x in out.values() for v in x['batch'].detach().cpu().tolist()})
        for graph in graphs:
            selected=[]
            for t,v in out.items():
                idx=torch.nonzero((v['batch']==graph)&v['candidate_mask'],as_tuple=False).flatten()
                if idx.numel():selected.append((t,idx,v['rca_logits'][idx]))
            if not selected:continue
            probs=torch.softmax(torch.cat([z for _,_,z in selected]),dim=0);offset=0
            for t,idx,z in selected:
                out[t]['rca_probability']=out[t]['rca_probability'].index_copy(0,idx,probs[offset:offset+len(z)]);offset+=len(z)
        for v in out.values():
            if 'anomaly' not in self.enabled_heads:v.pop('anomaly_logits')
            if 'failure' not in self.enabled_heads:v.pop('failure_logits')
        return out
