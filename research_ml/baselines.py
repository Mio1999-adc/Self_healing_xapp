"""Explicit, comparable engineering baselines; not claims of reproduced papers."""
import math
import torch
from torch import nn


class RecurrentBaseline(nn.Module):
    """Independent-node GRU or LSTM using causal windows and availability masks."""
    def __init__(self,feature_dim,hidden_dim=32,num_failure_classes=6,cell='gru',recurrent_depth=1):
        super().__init__()
        if cell not in ('gru','lstm') or feature_dim<=0 or recurrent_depth<1:raise ValueError('Invalid recurrent configuration')
        self.feature_dim=feature_dim
        self.encoder=(nn.GRU if cell=='gru' else nn.LSTM)(2*feature_dim+1,hidden_dim,num_layers=recurrent_depth,batch_first=True)
        self.anomaly=nn.Linear(hidden_dim,1);self.failure=nn.Linear(hidden_dim,num_failure_classes);self.rca=nn.Linear(hidden_dim,1)

    def forward(self,x,feature_mask,active):
        if x.ndim!=3 or x.shape[-1]!=self.feature_dim or feature_mask.shape!=x.shape or active.shape!=x.shape[:2]:raise ValueError('Invalid temporal inputs')
        if not torch.isfinite(x[feature_mask.bool()]).all():raise ValueError('Invalid observed values')
        # Compact active steps per node so inactive padding cannot alter hidden state.
        x=torch.where(feature_mask.bool(),x,torch.zeros_like(x))
        inp=torch.cat([x,feature_mask.to(x.dtype),active.unsqueeze(-1).to(x.dtype)],dim=-1)
        hidden=[]
        for i in range(len(inp)):
            steps=inp[i][active[i].bool()]
            if not len(steps):hidden.append(inp.new_zeros(self.encoder.hidden_size));continue
            seq,_=self.encoder(steps[None,:,:]);hidden.append(seq[0,-1])
        h=torch.stack(hidden) if hidden else x.new_empty((0,self.encoder.hidden_size))
        return {'anomaly_logits':self.anomaly(h).squeeze(-1),'failure_logits':self.failure(h),'rca_logits':self.rca(h).squeeze(-1)}


class ThresholdBaseline:
    """A training-fitted univariate threshold, with unknown values explicitly masked."""
    def __init__(self,quantile=.99,threshold=None):
        if threshold is not None and not math.isfinite(float(threshold)):raise ValueError('Invalid threshold')
        if not 0<quantile<1:raise ValueError('quantile must be between 0 and 1')
        self.quantile=quantile;self.threshold=None if threshold is None else float(threshold)
    def fit(self,training_values):
        values=sorted(float(v) for v in training_values if v is not None and math.isfinite(float(v)))
        if not values:raise ValueError('No valid training observations')
        self.threshold=values[min(len(values)-1,math.ceil(self.quantile*len(values))-1)];return self
    def calibrate(self,validation_values,validation_labels):
        pairs=[(float(x),int(y)) for x,y in zip(validation_values,validation_labels)
               if x is not None and math.isfinite(float(x)) and y in (0,1)]
        if not pairs or len(validation_values)!=len(validation_labels):raise ValueError('Invalid validation data')
        candidates=sorted({v for v,_ in pairs});candidates.insert(0,math.nextafter(candidates[0],-math.inf));best=None
        for threshold in candidates:
            tp=sum(v>threshold and y==1 for v,y in pairs);fp=sum(v>threshold and y==0 for v,y in pairs);fn=sum(v<=threshold and y==1 for v,y in pairs)
            score=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.
            if best is None or score>best[0]:best=(score,threshold)
        self.threshold=best[1];return self

    def predict(self,values):
        if self.threshold is None:raise ValueError('Baseline has not been fitted')
        return [None if v is None or not math.isfinite(float(v)) else float(v)>self.threshold for v in values]


class SequenceGraphBaseline(nn.Module):
    """Independent per-node recurrent baseline using the common snapshot API."""
    def __init__(self,feature_dims,hidden_dim=32,num_failure_classes=6,cell='gru',recurrent_depth=1):
        super().__init__()
        from .temporal_relational import NODE_TYPES
        if not feature_dims or any(t not in NODE_TYPES or d<1 for t,d in feature_dims.items()):raise ValueError('Invalid feature dimensions')
        self.models=nn.ModuleDict({t:RecurrentBaseline(d,hidden_dim,num_failure_classes,cell,recurrent_depth) for t,d in feature_dims.items()})
    def forward(self,snapshots):
        if not snapshots:raise ValueError('Empty temporal sequence')
        last=snapshots[-1]['nodes'];result={}
        for t,store in last.items():
            if t not in self.models:raise ValueError('Unexpected node type')
            ids=store['ids']; batch=store['batch'];runtime=store.get('runtime_ids',[None]*len(ids))
            if t=='container' and any(not isinstance(x,str) or not x for x in runtime):raise ValueError('Container runtime identity required')
            keys=[(int(batch[i]),ids[i],runtime[i] if t=='container' else None) for i in range(len(ids))]
            if len(set(keys)) != len(keys):raise ValueError('Duplicate identity')
            xs=[];ms=[];acts=[]
            for step in snapshots:
                node=step['nodes'].get(t);x=store['x'].new_zeros(store['x'].shape);mask=torch.zeros_like(x,dtype=torch.bool);active=torch.zeros(len(ids),dtype=torch.bool,device=x.device)
                if node is not None:
                    runtimes=node.get('runtime_ids',[None]*len(node['ids']))
                    mapping={(int(node['batch'][i]),key,runtimes[i] if t=='container' else None):i for i,key in enumerate(node['ids'])}
                    if len(mapping)!=len(node['ids']):raise ValueError('Duplicate identity')
                    for i,key in enumerate(keys):
                        if key in mapping:
                            j=mapping[key];x[i]=node['x'][j];mask[i]=node['feature_mask'][j];active[i]=node['active'][j]
                xs.append(x);ms.append(mask);acts.append(active)
            output=self.models[t](torch.stack(xs,1),torch.stack(ms,1),torch.stack(acts,1))
            output['batch']=batch.long();output['candidate_mask']=store.get('candidate_mask',torch.zeros(len(ids),dtype=torch.bool,device=batch.device)).bool() & store['active'].bool()
            output['rca_probability']=torch.zeros_like(output['rca_logits']);result[t]=output
        for graph in sorted({int(g) for v in result.values() for g in v['batch'].tolist()}):
            parts=[]
            for t,v in result.items():
                ix=torch.nonzero((v['batch']==graph)&v['candidate_mask'],as_tuple=False).flatten()
                if ix.numel():parts.append((t,ix,v['rca_logits'][ix]))
            if parts:
                probs=torch.softmax(torch.cat([p for _,_,p in parts]),0);offset=0
                for t,ix,p in parts:
                    result[t]['rca_probability']=result[t]['rca_probability'].index_copy(0,ix,probs[offset:offset+len(p)]);offset+=len(p)
        return result


class XGBoostBaseline:
    """XGBoost on caller-provided features; supports anomaly or failure classes."""
    def __init__(self,task='anomaly',**kwargs):
        if task not in ('anomaly','failure'):raise ValueError('Unsupported XGBoost task')
        from xgboost import XGBClassifier
        self.task=task;self.model=XGBClassifier(n_jobs=1,**kwargs)
    def fit(self,x,y):
        self.model.fit(x,y);return self
    def predict(self,x):return self.model.predict(x)
    def predict_proba(self,x):return self.model.predict_proba(x)
    def save(self,path):self.model.save_model(str(path))
    def load(self,path):self.model.load_model(str(path));return self
