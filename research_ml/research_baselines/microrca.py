"""MicroRCA-inspired attributed-graph diagnosis; not reference equivalent.

Uses BIRCH invocation anomaly detection and personalized PageRank, but has an
explicit telemetry contract and different missing-data/correlation handling.
"""
import time
import json
from pathlib import Path
import numpy as np
from .common import DiagnosisResult

class MicroRCA:
    def __init__(self,birch_threshold=.05,alpha=.55,smoothing_window=3):
        if birch_threshold<=0 or not 0<alpha<=1 or smoothing_window<1:raise ValueError('Invalid MicroRCA parameters')
        self.birch_threshold=birch_threshold;self.alpha=alpha;self.smoothing_window=smoothing_window
    def diagnose(self,observation):
        import networkx as nx
        from sklearn.cluster import Birch
        start=time.perf_counter();invocations=observation['invocations'];resources=observation.get('resources',{});candidates=observation['candidates']
        graph=nx.DiGraph();series={};anomalous=[]
        for item in invocations:
            src,dst=item['source'],item['destination'];x=np.asarray(item['latency'],dtype=float)
            if x.ndim!=1 or len(x)<3 or not np.isfinite(x).all():raise ValueError('Complete finite latency histories required')
            if (src,dst) in series:raise ValueError('Duplicate observed invocation')
            graph.add_edge(src,dst,kind='invocation');series[src,dst]=x
            smooth=np.array([x[max(0,i-self.smoothing_window+1):i+1].mean() for i in range(len(x))]);norm=np.linalg.norm(smooth)
            labels=Birch(n_clusters=None,threshold=self.birch_threshold).fit_predict((smooth/(norm or 1.))[:,None])
            if len(set(labels))>1:anomalous.append((src,dst))
        if len(candidates)!=len(set(candidates)) or any(c not in graph for c in candidates):raise ValueError('Candidates must be observed services')
        # Resource relationships must be explicitly observed and accompanied by data.
        for service,hosts in resources.items():
            if service not in graph:raise ValueError('Resource refers to unknown service')
            for host,values in hosts.items():
                if host in {c for edge in series for c in edge}:raise ValueError('Resource identity collides with service')
                arr=np.asarray(values,dtype=float)
                if arr.ndim!=1 or not np.isfinite(arr).all():raise ValueError('Invalid resource observations')
                graph.add_edge(service,host,kind='resource')
        nodes={dst for _,dst in anomalous};sub=nx.DiGraph();personal={};evidence=[]
        for node in sorted(nodes):
            baseline=next(series[e] for e in anomalous if e[1]==node)
            for u,v,attrs in list(graph.in_edges(node,data=True))+list(graph.out_edges(node,data=True)):
                if attrs['kind']=='resource':
                    x=np.asarray(resources[u][v],dtype=float)
                    if len(x)!=len(baseline):continue
                    corr=abs(float(np.corrcoef(baseline,x)[0,1])) if np.std(x)>0 and np.std(baseline)>0 else 0.
                    weight=self.alpha*corr
                elif (u,v) in anomalous:weight=self.alpha
                else:
                    x=series[u,v]
                    if len(x)!=len(baseline):continue
                    weight=abs(float(np.corrcoef(baseline,x)[0,1])) if np.std(x)>0 and np.std(baseline)>0 else 0.
                if weight>0 and np.isfinite(weight):sub.add_edge(u,v,weight=weight,kind=attrs['kind']);evidence.append((u,v,weight,attrs['kind']))
            if node in sub:personal[node]=sum(d['weight'] for _,_,d in sub.in_edges(node,data=True))+sum(d['weight'] for _,_,d in sub.out_edges(node,data=True))
        if not sub or not personal:
            return DiagnosisResult(root_cause_scores={},ranked_candidates=[],metadata={'method':'B2 MicroRCA-inspired','reference_equivalent':False,'anomalous_edges':anomalous,'reason':'no supported anomalous subgraph','duration_seconds':time.perf_counter()-start})
        # Power iteration avoids NetworkX/SciPy sparse API incompatibilities.
        rev=sub.reverse(copy=True);keys=sorted(rev);weights=np.array([personal.get(n,0.) for n in keys],dtype=float)
        weights/=weights.sum();state=weights.copy();lookup={n:i for i,n in enumerate(keys)}
        for _ in range(1000):
            nxt=.15*weights
            for node in keys:
                i=lookup[node];neighbors=list(rev[node].items());total=sum(attr['weight'] for _,attr in neighbors)
                if total:
                    for neighbor,attr in neighbors:nxt[lookup[neighbor]]+=.85*state[i]*attr['weight']/total
                else:nxt+=.85*state[i]*weights
            if np.abs(nxt-state).sum()<1e-10:state=nxt;break
            state=nxt
        else:raise RuntimeError('PageRank did not converge')
        ranks=dict(zip(keys,state))
        scores={c:float(ranks[c]) for c in candidates if c in ranks};ranked=sorted(scores,key=lambda c:(-scores[c],c))
        return DiagnosisResult(root_cause_scores=scores,ranked_candidates=ranked,metadata={'method':'B2 MicroRCA-inspired','reference_equivalent':False,'anomalous_edges':anomalous,'weighted_edges':evidence,'duration_seconds':time.perf_counter()-start})

    def save(self,path):
        Path(path).write_text(json.dumps({'birch_threshold':self.birch_threshold,'alpha':self.alpha,'smoothing_window':self.smoothing_window}))

    @classmethod
    def load(cls,path):return cls(**json.loads(Path(path).read_text()))
