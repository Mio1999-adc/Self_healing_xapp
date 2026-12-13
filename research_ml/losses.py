"""Masked anomaly, failure and per-graph root-cause objectives."""
import torch
import torch.nn.functional as F


def multitask_loss(outputs,labels,weights=(1.0,1.0,1.0),failure_class_weights=None, rca_graph_status=None, anomaly_pos_weight=None):
    if len(weights)!=3 or any(w<0 for w in weights):raise ValueError('Three nonnegative task weights required')
    if not outputs:raise ValueError('No model outputs')
    reference=next(iter(outputs.values()))['representation'] if 'representation' in next(iter(outputs.values())) else next(v for v in next(iter(outputs.values())).values() if torch.is_tensor(v) and v.is_floating_point());zero=reference.sum()*0
    if failure_class_weights is not None:failure_class_weights=torch.as_tensor(failure_class_weights,dtype=reference.dtype,device=reference.device)
    if anomaly_pos_weight is not None:anomaly_pos_weight=torch.as_tensor(anomaly_pos_weight,dtype=reference.dtype,device=reference.device)
    anomaly=[];failure=[];root_logits={};root_labels={}
    for t,out in outputs.items():
        lab=labels.get(t,{})
        if 'anomaly_mask' in lab and 'anomaly_logits' not in out and lab['anomaly_mask'].any():raise ValueError('Anomaly head disabled for supervised task')
        if 'anomaly_mask' in lab and 'anomaly_logits' in out:
            mask=lab['anomaly_mask'].bool(); targets=lab['anomaly'].float()
            if mask.shape!=out['anomaly_logits'].shape or targets.shape!=mask.shape:raise ValueError('Invalid anomaly supervision')
            if mask.any():
                if not ((targets[mask]==0)|(targets[mask]==1)).all():raise ValueError('Invalid anomaly label')
                anomaly.append((out['anomaly_logits'][mask],targets[mask]))
        if 'failure_mask' in lab and 'failure_logits' not in out and lab['failure_mask'].any():raise ValueError('Failure head disabled for supervised task')
        if 'failure_mask' in lab and 'failure_logits' in out:
            mask=lab['failure_mask'].bool(); raw_targets=lab['failure']; targets=raw_targets.long()
            if mask.shape!=out['batch'].shape or targets.shape!=mask.shape:raise ValueError('Invalid failure supervision')
            if mask.any():
                if not torch.isfinite(raw_targets[mask].float()).all() or not (raw_targets[mask] == targets[mask]).all() or (targets[mask]<0).any() or (targets[mask]>=out['failure_logits'].shape[1]).any():raise ValueError('Invalid failure class')
                failure.append((out['failure_logits'][mask],targets[mask]))
        if 'rca_logits' not in out:
            if 'rca_target' in lab and lab['rca_target'].bool().any():raise ValueError('RCA head disabled for supervised task')
            continue
        candidates=out['candidate_mask'].bool()
        for graph in out['batch'].unique().tolist():
            selected=(out['batch']==graph)&candidates
            if selected.any():root_logits.setdefault(graph,[]).append(out['rca_logits'][selected])
            if 'rca_target' in lab:
                target=lab['rca_target'].bool()
                if target.shape!=candidates.shape:raise ValueError('Invalid RCA target shape')
                mask=lab.get('rca_supervision_mask',torch.ones_like(target)).bool()
                if ((out['batch']==graph)&target&mask&~candidates).any():raise ValueError('Supervised root absent from candidates')
                root_labels.setdefault(graph,[]).append((target&mask)[selected])
    la=F.binary_cross_entropy_with_logits(torch.cat([x for x,_ in anomaly]),torch.cat([y for _,y in anomaly]),pos_weight=anomaly_pos_weight) if anomaly else zero
    lf=F.cross_entropy(torch.cat([x for x,_ in failure]),torch.cat([y for _,y in failure]),weight=failure_class_weights) if failure else zero
    # Explicit graph status disambiguates healthy, unsupervised and root-labeled
    # samples. Legacy callers can omit this map; zero roots then remain unknown.
    statuses = rca_graph_status or {}
    graphs = {int(g) for out in outputs.values() for g in out['batch'].unique().tolist()}
    if set(statuses) - graphs: raise ValueError('RCA status references unknown graph')
    if any(v not in ('root', 'normal', 'unsupervised') for v in statuses.values()): raise ValueError('Invalid RCA graph status')
    for graph, status in statuses.items():
        targets = root_labels.get(graph, [])
        count = sum(int(t.sum()) for t in targets)
        if status == 'root' and (graph not in root_logits or count != 1):
            raise ValueError('Supervised graph must have exactly one eligible root')
        if status in ('normal', 'unsupervised') and count:
            raise ValueError('Root annotation conflicts with RCA graph status')
    losses=[]
    for graph,chunks in root_logits.items():
        if statuses.get(graph) in ('normal', 'unsupervised'):continue
        if graph not in root_labels:continue
        target=torch.cat(root_labels[graph]); logits=torch.cat(chunks)
        if len(target)!=len(logits):raise ValueError('RCA labels must be supplied for each candidate node type')
        count=int(target.sum())
        if count==0:continue
        if count!=1:raise ValueError('Exactly one supervised root per graph required')
        losses.append(F.cross_entropy(logits[None,:],target.long().argmax()[None]))
    lr=torch.stack(losses).mean() if losses else zero
    return {'loss':weights[0]*la+weights[1]*lf+weights[2]*lr,'anomaly_loss':la,'failure_loss':lf,'rca_loss':lr,
            'anomaly_supported':bool(anomaly),'failure_supported':bool(failure),'rca_graphs':len(losses)}


class MultiTaskLoss:
    """Callable multitask objective; labels stay separate from model inputs."""
    def __init__(self,weights=(1.,1.,1.),failure_class_weights=None,anomaly_pos_weight=None):
        self.weights=weights;self.failure_class_weights=failure_class_weights;self.anomaly_pos_weight=anomaly_pos_weight
    def __call__(self,outputs,labels):
        return multitask_loss(outputs,labels,self.weights,self.failure_class_weights,
                              labels.get('__rca_graph_status__'),self.anomaly_pos_weight)
