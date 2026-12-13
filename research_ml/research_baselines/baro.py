"""BARO-inspired online multivariate BOCPD and robust metric ranking.

Uses a Normal-Inverse-Wishart / multivariate Student-t predictive model and
constant hazard. The original project's preprocessing and detection/ranking
heuristics differ; this is not verified reference-equivalent BARO.
"""
import json
from pathlib import Path
import numpy as np
from scipy.special import logsumexp
from scipy.stats import multivariate_t
from .common import DiagnosisResult


class Baro:
    def __init__(self, metric_names, component_for_metric, hazard=1/50, max_run_length=256, min_history=8):
        if not metric_names or len(set(metric_names))!=len(metric_names):raise ValueError('Unique metric names required')
        if set(metric_names)!=set(component_for_metric):raise ValueError('Every metric needs an explicit component')
        if not 0<hazard<1 or max_run_length<2 or min_history<2:raise ValueError('Invalid parameters')
        self.metric_names=list(metric_names);self.component_for_metric=dict(component_for_metric)
        self.hazard=float(hazard);self.max_run_length=int(max_run_length);self.min_history=int(min_history);self.reset()
    def reset(self):
        d=len(self.metric_names);self.log_probs=np.array([0.]);self.means=np.zeros((1,d));self.kappa=np.ones(1);self.nu=np.array([d+2.]);self.scales=np.eye(d)[None,:,:];self.values=[];self.times=[];self.previous_mode=0
    def update(self,timestamp,values):
        if not isinstance(timestamp,(int,float)) or not np.isfinite(timestamp) or (self.times and timestamp<=self.times[-1]):raise ValueError('Timestamps must be finite and increasing')
        x=np.array([values.get(k,np.nan) for k in self.metric_names],dtype=float)
        if not np.isfinite(x).all():raise ValueError('Missing values require an explicit causal preprocessing policy')
        if len(self.values)>=self.max_run_length*4:raise ValueError('History bound reached; diagnose and reset case')
        d=len(x); logpred=[]
        for k,nu,mu,scale in zip(self.kappa,self.nu,self.means,self.scales):
            df=nu-d+1;shape=scale*(k+1)/(k*df)
            logpred.append(multivariate_t.logpdf(x,loc=mu,shape=shape,df=df))
        joint=self.log_probs+np.array(logpred);growth=joint+np.log1p(-self.hazard);cp=logsumexp(joint)+np.log(self.hazard)
        posterior=np.concatenate(([cp],growth));posterior=posterior[:self.max_run_length+1];posterior-=logsumexp(posterior)
        diff=x-self.means; updated_scales=self.scales+np.einsum('ni,nj,n->nij',diff,diff,self.kappa/(self.kappa+1))
        self.means=np.concatenate((np.zeros((1,d)),(self.kappa[:,None]*self.means+x)/(self.kappa[:,None]+1)))[:len(posterior)]
        self.scales=np.concatenate((np.eye(d)[None,:,:],updated_scales))[:len(posterior)]
        self.nu=np.concatenate(([d+2.],self.nu+1))[:len(posterior)];self.kappa=np.concatenate(([1.],self.kappa+1))[:len(posterior)];self.log_probs=posterior
        self.values.append(x.tolist());self.times.append(timestamp);mode=int(np.argmax(posterior))
        change=len(self.values)>=self.min_history and mode<self.previous_mode
        self.previous_mode=mode
        return {'timestamp':timestamp,'run_length_mode':mode,'run_length_probabilities':np.exp(posterior).tolist(),'change_detected':bool(change)}
    def replay(self,observations):return [self.update(t,v) for t,v in observations]
    def diagnose(self, split_index, candidates=None):
        if split_index<4 or split_index>=len(self.values):raise ValueError('Reference and anomalous periods required')
        a=np.asarray(self.values);ref=a[:split_index];post=a[split_index:];med=np.median(ref,axis=0);q25,q75=np.percentile(ref,[25,75],axis=0);iqr=q75-q25;iqr=np.where(iqr==0,1.,iqr)
        metric_scores=np.max(np.abs((post-med)/iqr),axis=0);scores={}
        for name,score in zip(self.metric_names,metric_scores):
            c=self.component_for_metric[name];scores[c]=max(scores.get(c,0.),float(score))
        eligible=set(scores) if candidates is None else set(candidates)
        if eligible-set(scores):raise ValueError('Candidate has no observable metric')
        scores={c:scores[c] for c in eligible};ranked=sorted(scores,key=lambda x:(-scores[x],x))
        return DiagnosisResult(root_cause_scores=scores,ranked_candidates=ranked,metadata={'method':'B3 BARO-inspired','reference_equivalent':False,'metric_scores':dict(zip(self.metric_names,map(float,metric_scores)))})
    def save(self,path):
        Path(path).write_text(json.dumps({'metric_names':self.metric_names,'component_for_metric':self.component_for_metric,'hazard':self.hazard,'max_run_length':self.max_run_length,'min_history':self.min_history,'observations':list(zip(self.times,self.values))}))
    @classmethod
    def load(cls,path):
        d=json.loads(Path(path).read_text());obs=d.pop('observations');obj=cls(**d)
        for t,v in obs:obj.update(t,dict(zip(obj.metric_names,v)))
        return obj
