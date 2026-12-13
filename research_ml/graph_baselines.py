"""Spatial and temporal graph comparisons using actual PyG operators.

All baselines consume the proposed model's snapshot contract. Spatial models
use only the final snapshot. Temporal models reuse the proposed GRU encoder,
but use unweighted standard graph convolutions. HGT retains typed relations;
other operators flatten types with type-specific encoders and retain direction.
"""
import torch
from torch import nn
import torch.nn.functional as F
from .temporal_relational import TemporalRelationalModel, RELATIONS


class GraphBaseline(nn.Module):
    def __init__(self, feature_dims, hidden_dim=32, num_failure_classes=6,
                 graph_depth=2, dropout=0., kind='gcn', heads=1, temporal_depth=1):
        super().__init__()
        if kind not in ('gcn','graphsage','gat','rgcn','hgt','gru_gcn','gru_rgcn'):
            raise ValueError('Unknown graph baseline')
        if graph_depth < 1 or heads < 1 or hidden_dim % heads:
            raise ValueError('Invalid graph depth or attention heads')
        from torch_geometric.nn import GCNConv, SAGEConv, GATConv, RGCNConv, HGTConv
        self.kind=kind; self.dropout=nn.Dropout(dropout)
        self.encoder=TemporalRelationalModel(feature_dims,hidden_dim,num_failure_classes,
                         graph_depth=0,dropout=dropout,use_temporal=kind.startswith('gru_'),
                         use_graph=False,temporal_depth=temporal_depth)
        self.types=tuple(feature_dims); self.relation_names=RELATIONS
        # HGT needs fixed metadata. Relations not present in a batch are omitted
        # from edge_index_dict; nodes with no incoming messages retain self state.
        metadata=(list(self.types),[(s,r,d) for s in self.types for r in RELATIONS for d in self.types])
        def layer():
            if kind in ('gcn','gru_gcn'): return GCNConv(hidden_dim,hidden_dim,add_self_loops=True)
            if kind=='graphsage': return SAGEConv(hidden_dim,hidden_dim)
            if kind=='gat': return GATConv(hidden_dim,hidden_dim//heads,heads=heads,dropout=dropout)
            if kind in ('rgcn','gru_rgcn'): return RGCNConv(hidden_dim,hidden_dim,len(RELATIONS))
            return HGTConv(hidden_dim,hidden_dim,metadata,heads=heads)
        self.layers=nn.ModuleList(layer() for _ in range(graph_depth))
        self.norms=nn.ModuleList(nn.LayerNorm(hidden_dim) for _ in self.layers)

    def forward(self, snapshots):
        if not snapshots: raise ValueError('At least one snapshot is required')
        use_sequence=snapshots if self.kind.startswith('gru_') else snapshots[-1:]
        out=self.encoder(use_sequence); step=snapshots[-1]; keys=list(out)
        sizes=[len(out[t]['representation']) for t in keys]
        offsets={};offset=0
        for t,size in zip(keys,sizes): offsets[t]=offset;offset+=size
        indices=[];relations=[];typed={}
        for edge_type,edge in step.get('edges',{}).items():
            src,rel,dst=edge_type
            if src not in out or dst not in out or rel not in RELATIONS:raise ValueError('Invalid edge type')
            ix=edge['edge_index'].long()
            if ix.ndim!=2 or ix.shape[0]!=2:raise ValueError('Invalid edge index')
            if ix.numel() and (ix.min()<0 or ix[0].max()>=len(out[src]['batch']) or ix[1].max()>=len(out[dst]['batch'])):
                raise ValueError('Edge index out of bounds')
            if ix.numel() and not torch.equal(out[src]['batch'][ix[0]],out[dst]['batch'][ix[1]]):raise ValueError('Edge crosses graph boundaries')
            live=step['nodes'][src]['active'][ix[0]].bool() & step['nodes'][dst]['active'][ix[1]].bool()
            ix=ix[:,live];typed[edge_type]=ix
            indices.append(ix+ix.new_tensor([[offsets[src]],[offsets[dst]]]))
            relations.append(ix.new_full((ix.shape[1],),RELATIONS.index(rel)))
        if not keys: return out
        h=torch.cat([out[t]['representation'] for t in keys])
        edge_index=torch.cat(indices,dim=1) if indices else torch.empty((2,0),dtype=torch.long,device=h.device)
        edge_types=torch.cat(relations) if relations else torch.empty(0,dtype=torch.long,device=h.device)
        for conv,norm in zip(self.layers,self.norms):
            if self.kind=='hgt':
                xdict=dict(zip(keys,h.split(sizes)))
                active_edges={k:v for k,v in typed.items() if v.numel()}
                update=conv(xdict,active_edges) if active_edges else {}
                z=torch.cat([update.get(t) if update.get(t) is not None else xdict[t] for t in keys])
            elif self.kind in ('rgcn','gru_rgcn'): z=conv(h,edge_index,edge_types)
            else: z=conv(h,edge_index)
            h=norm(h+self.dropout(F.relu(z)))
        for t,rep in zip(keys,h.split(sizes)):
            out[t]['representation']=rep
            out[t]['anomaly_logits']=self.encoder.anomaly(rep).squeeze(-1)
            out[t]['failure_logits']=self.encoder.failure(rep)
            out[t]['rca_logits']=self.encoder.rca(rep).squeeze(-1)
            out[t]['rca_probability']=torch.zeros_like(out[t]['rca_logits'])
        graphs=sorted({int(g) for v in out.values() for g in v['batch'].tolist()})
        for graph in graphs:
            parts=[]
            for t,v in out.items():
                idx=torch.nonzero((v['batch']==graph)&v['candidate_mask'],as_tuple=False).flatten()
                if idx.numel():parts.append((t,idx,v['rca_logits'][idx]))
            if parts:
                probabilities=torch.softmax(torch.cat([v for _,_,v in parts]),dim=0);pos=0
                for t,idx,v in parts:
                    out[t]['rca_probability']=out[t]['rca_probability'].index_copy(0,idx,probabilities[pos:pos+len(v)]);pos+=len(v)
        return out
