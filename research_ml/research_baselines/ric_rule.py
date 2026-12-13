"""B1: deterministic, observation-based RIC rule baseline. No action is executed."""
import json
import math
from pathlib import Path
from .common import DiagnosisResult

RULES={'cpu':('CPU_OVERLOAD','adjust_cpu_resources'),
       'memory':('MEMORY_EXHAUSTION','adjust_memory_resources'),
       'latency':('LATENCY_DEGRADATION','escalate'),
       'crashed':('CRASH','restart_component'),
       'dependency_failed':('DEPENDENCY_FAILURE','restore_dependency_availability')}

class RicRule:
    def __init__(self, thresholds=None, consecutive=2, clear_consecutive=2, hysteresis=.1):
        self.thresholds=dict(thresholds or {})
        if any(k not in ('cpu','memory','latency','stale_seconds') or not math.isfinite(float(v)) or v<=0 for k,v in self.thresholds.items()):raise ValueError('Invalid thresholds')
        if consecutive<1 or clear_consecutive<1 or not 0<=hysteresis<1:raise ValueError('Invalid rule configuration')
        self.consecutive=consecutive;self.clear_consecutive=clear_consecutive;self.hysteresis=hysteresis
        self.reset()
    def reset(self):self.state={};self.last_timestamp=None
    def calibrate(self, validation_data, quantile=.99):
        if not 0<quantile<1:raise ValueError('Invalid quantile')
        for metric in ('cpu','memory','latency'):
            values=sorted(float(v) for obs in validation_data for comp in obs['components'].values() for v in [comp.get(metric)] if v is not None and math.isfinite(float(v)))
            if values:
                selected=values[min(len(values)-1,math.ceil(quantile*len(values))-1)]
                if selected<=0:raise ValueError('Calibration requires positive thresholds')
                self.thresholds[metric]=selected
        return self
    def diagnose(self, observation):
        timestamp=observation['timestamp']
        if not isinstance(timestamp,(int,float)) or not math.isfinite(timestamp) or (self.last_timestamp is not None and timestamp<=self.last_timestamp):raise ValueError('Timestamps must be finite and increasing')
        self.last_timestamp=timestamp; components=observation['components'];candidates=observation.get('candidates',list(components))
        if len(candidates)!=len(set(candidates)) or any(c not in components for c in candidates):raise ValueError('Invalid eligible candidates')
        scores={}; predictions={};failures={};recommendations={};first=[]
        for cid in sorted(components):
            c=components[cid];active=[];observed=0;unknown=[]
            for key,(failure,action) in RULES.items():
                if key in ('crashed','dependency_failed'):
                    raw=c.get(key);known=isinstance(raw,bool);violated=raw is True;severity=1.
                else:
                    raw=c.get(key);threshold=self.thresholds.get(key)
                    known=threshold is not None and isinstance(raw,(int,float)) and math.isfinite(raw)
                    prior=self.state.get((cid,key),{}).get('active',False)
                    violated=known and raw > threshold*(1-self.hysteresis if prior else 1)
                    severity=max(0.,raw/threshold-1) if known else 0.
                if not known:
                    unknown.append(key)
                    prior_state=self.state.get((cid,key))
                    if prior_state:prior_state['bad']=0;prior_state['good']=0
                    continue
                observed+=1;state=self.state.setdefault((cid,key),{'active':False,'bad':0,'good':0,'onset':None})
                if violated:
                    state['bad']+=1;state['good']=0
                    if not state['active'] and state['bad']>=self.consecutive:state['active']=True;state['onset']=timestamp
                else:
                    state['bad']=0;state['good']+=1
                    if state['active'] and state['good']>=self.clear_consecutive:state['active']=False;state['onset']=None
                if state['active']:active.append((key,failure,action,1.+severity,state['onset']))
            # Stale output is an observation quality issue, not proof of a crash.
            last=c.get('last_output_timestamp');stale=None
            if isinstance(last,(int,float)) and math.isfinite(last) and 'stale_seconds' in self.thresholds:
                if last>timestamp:raise ValueError('Output timestamp is in the future')
                stale=timestamp-last>self.thresholds['stale_seconds']
            if active:
                active.sort(key=lambda x:(-x[3],x[4],x[0]));score=max(x[3] for x in active)
                scores[cid]=score;predictions[cid]=True;first.extend(x[4] for x in active)
                failures[cid]=active[0][1] if len({x[1] for x in active})==1 else 'AMBIGUOUS'
                recommendations[cid]={'action':active[0][2] if failures[cid]!='AMBIGUOUS' else 'escalate','execute':False}
            else:
                active_unknown=any(self.state.get((cid,key),{}).get('active',False) for key in unknown)
                predictions[cid]=None if not observed or active_unknown else False
                # NORMAL requires evidence for every configured health dimension.
                failures[cid]='NORMAL' if observed and not unknown and stale is False else None
                if stale:recommendations[cid]={'action':'escalate','execute':False,'reason':'stale output; failure unverified'}
        ranking=sorted((c for c in candidates if c in scores),key=lambda c:(-scores[c], min(v['onset'] for (comp,_),v in self.state.items() if comp==c and v['active']),c))
        return DiagnosisResult(anomaly_scores=scores,anomaly_predictions=predictions,failure_predictions=failures,
             root_cause_scores={c:scores[c] for c in ranking},ranked_candidates=ranking,
             detection_timestamp=min(first) if first else None,recommendations=recommendations,
             metadata={'method':'B1 RIC-Rule','classification':'research-defined rule baseline','unknown_is_not_failure':True})
    def save(self,path):
        Path(path).write_text(json.dumps({'thresholds':self.thresholds,'consecutive':self.consecutive,'clear_consecutive':self.clear_consecutive,'hysteresis':self.hysteresis},sort_keys=True))
    @classmethod
    def load(cls,path):return cls(**json.loads(Path(path).read_text()))
