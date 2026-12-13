"""Sage-inspired dependency-structured conditional variational model.

Engineering approximation of the paper's GVAE; it is not an official model or
reference-verified reproduction. Graph semantics and normal interventions must
be supplied by the caller; counterfactual predictions do not prove causality.
"""
import torch
from torch import nn
from .common import DiagnosisResult

class _ConditionalVAE(nn.Module):
    def __init__(self,features,parent_count,hidden,latent):
        super().__init__();self.latent=latent
        self.prior=nn.Sequential(nn.Linear(features,hidden),nn.ReLU(),nn.Linear(hidden,2*latent))
        self.encoder=nn.Sequential(nn.Linear(features+1,hidden),nn.ReLU(),nn.Linear(hidden,2*latent))
        self.decoder=nn.Sequential(nn.Linear(features+latent+parent_count,hidden),nn.ReLU(),nn.Linear(hidden,1))
    def forward(self,x,y,parents,sample=True):
        pm,pl=self.prior(x).chunk(2,-1);pl=pl.clamp(-10,10)
        if y is None:qm,ql=pm,pl
        else:qm,ql=self.encoder(torch.cat((x,y),-1)).chunk(2,-1);ql=ql.clamp(-10,10)
        z=qm+torch.randn_like(qm)*torch.exp(.5*ql) if sample else qm
        return self.decoder(torch.cat((x,z,parents),-1)),(qm,ql,pm,pl)

class Sage(nn.Module):
    def __init__(self,feature_dims,parents,output_service,hidden_dim=16,latent_dim=4):
        super().__init__();self.order=list(feature_dims);self.feature_dims=dict(feature_dims);self.parents={k:list(v) for k,v in parents.items()};self.output_service=output_service
        if not self.order or set(self.parents)!=set(self.order) or output_service not in self.order:raise ValueError('Invalid DAG specification')
        for i,node in enumerate(self.order):
            if not isinstance(feature_dims[node],int) or feature_dims[node]<1 or any(p not in self.order[:i] for p in self.parents[node]):raise ValueError('Nodes must be a topological order')
        self.models=nn.ModuleDict({n:_ConditionalVAE(feature_dims[n],len(self.parents[n]),hidden_dim,latent_dim) for n in self.order})
        self.config={'feature_dims':feature_dims,'parents':parents,'output_service':output_service,'hidden_dim':hidden_dim,'latent_dim':latent_dim}
    def forward(self,features,targets=None,sample=True):
        predictions={};distributions={}
        for n in self.order:
            x=features[n]
            if x.ndim!=2 or x.shape[1]!=self.feature_dims[n] or not torch.isfinite(x).all():raise ValueError('Invalid observed features')
            parent=torch.cat([predictions[p] for p in self.parents[n]],dim=1) if self.parents[n] else x.new_zeros((len(x),0))
            y=targets[n] if targets is not None else None
            if y is not None and (y.shape!=(len(x),1) or not torch.isfinite(y).all()):raise ValueError('Invalid targets')
            predictions[n],distributions[n]=self.models[n](x,y,parent,sample)
        return predictions,distributions
    def objective(self,features,targets,beta=1.):
        predictions,dist=self(features,targets,sample=True);loss=0.
        for n in self.order:
            qm,ql,pm,pl=dist[n]
            kl=.5*(pl-ql+(torch.exp(ql)+(qm-pm).square())/torch.exp(pl)-1).sum(-1).mean()
            loss=loss+(predictions[n]-targets[n]).square().mean()+beta*kl
        return loss
    def train_epoch(self,loader,optimizer,device='cpu'):
        self.to(device);self.train();losses=[]
        for features,targets in loader:
            features={k:v.to(device) for k,v in features.items()};targets={k:v.to(device) for k,v in targets.items()}
            optimizer.zero_grad(set_to_none=True);loss=self.objective(features,targets)
            if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
            loss.backward();optimizer.step();losses.append(float(loss.detach()))
        if not losses:raise ValueError('Empty loader')
        return {'loss':sum(losses)/len(losses),'batches':len(losses)}
    def diagnose(self,features,normal_features,candidates):
        if set(candidates)-set(self.order):raise ValueError('Unknown candidate')
        previous=self.training;self.eval()
        try:
            with torch.no_grad():
                base=self(features,sample=False)[0][self.output_service];scores={}
                for node in candidates:
                    if node not in normal_features or normal_features[node].shape!=features[node].shape:raise ValueError('Normal intervention features required')
                    changed=dict(features);changed[node]=normal_features[node]
                    hypothetical=self(changed,sample=False)[0][self.output_service]
                    scores[node]=float((base-hypothetical).mean())
        finally:self.train(previous)
        return DiagnosisResult(root_cause_scores=scores,ranked_candidates=sorted(scores,key=lambda x:(-scores[x],x)),metadata={'method':'B6 Sage-inspired','reference_equivalent':False,'causal_effect_verified':False})
    def save(self,path):torch.save({'config':self.config,'model':self.state_dict()},path)
    @classmethod
    def load(cls,path):
        obj=torch.load(path,map_location='cpu',weights_only=True);model=cls(**obj['config']);model.load_state_dict(obj['model']);return model
