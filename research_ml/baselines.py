"""Explicit, comparable engineering baselines; not claims of reproduced papers."""
import math
import torch
from torch import nn


class RecurrentBaseline(nn.Module):
    """Independent-node GRU or LSTM using causal windows and availability masks."""
    def __init__(self,feature_dim,hidden_dim=32,num_failure_classes=6,cell='gru'):
        super().__init__()
        if cell not in ('gru','lstm') or feature_dim<=0:raise ValueError('Invalid recurrent configuration')
        self.feature_dim=feature_dim
        self.encoder=(nn.GRU if cell=='gru' else nn.LSTM)(2*feature_dim+1,hidden_dim,batch_first=True)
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
    def __init__(self,quantile=.99):
        if not 0<quantile<1:raise ValueError('quantile must be between 0 and 1')
        self.quantile=quantile;self.threshold=None
    def fit(self,training_values):
        values=sorted(float(v) for v in training_values if v is not None and math.isfinite(float(v)))
        if not values:raise ValueError('No valid training observations')
        self.threshold=values[min(len(values)-1,math.ceil(self.quantile*len(values))-1)];return self
    def predict(self,values):
        if self.threshold is None:raise ValueError('Baseline has not been fitted')
        return [None if v is None or not math.isfinite(float(v)) else float(v)>self.threshold for v in values]
