"""Small interactive helpers. Formal operations require accepted release evidence."""
import copy
import json
from pathlib import Path
import random
import time
import torch
from .readiness import validate_release
from .engine import train_epoch, evaluate, save_checkpoint
from .losses import MultiTaskLoss
from data_pipeline.synchronization.inventory import safe_file, sha256


def device_for(name):
    device=torch.device(name)
    if device.type not in ('cpu','cuda'):raise ValueError('Choose CPU or a CUDA device')
    if device.type=='cuda' and (not torch.cuda.is_available() or (device.index is not None and device.index>=torch.cuda.device_count())):raise RuntimeError('Requested CUDA device unavailable')
    return device


def load_partition(root,tasks,split,kind='gnn',max_files=128,max_total_bytes=256*1024**2):
    """Load indexed tensor files only from a hash-bound accepted manifest.

    Each entry must declare its source group, split, path and SHA-256. Dataset
    producers still have to construct and scientifically validate these files.
    Do not use untrusted torch files, even with weights_only enabled.
    """
    root=Path(root);identity=validate_release(root,tasks);manifest=json.loads((root/'manifest.json').read_text())
    if split not in ('train','validation','test'):raise ValueError('Invalid split')
    entries=manifest.get('interactive_batches')
    if not isinstance(entries,list) or not entries or len(entries)>max_files:raise ValueError('Accepted manifest lacks a bounded interactive_batches index')
    partitions=manifest['partitions'];seen=set();selected=[];total_bytes=0
    for e in entries:
        path=e['path'];group=e['source_group'];which=e['split']
        if path in seen or which not in partitions or group not in partitions[which]:raise ValueError('Duplicate path or partition mismatch')
        seen.add(path)
        if which==split and e.get('kind')==kind:
            f=safe_file(root,path)
            total_bytes+=f.stat().st_size
            if total_bytes>max_total_bytes:raise ValueError('Batch memory bound exceeded; select smaller artifacts')
            if sha256(f)!=e['sha256']:raise ValueError('Batch checksum mismatch')
            obj=torch.load(f,map_location='cpu',weights_only=True)
            if not isinstance(obj,(tuple,list)) or len(obj)!=2:raise ValueError('Batch must contain inputs and labels')
            selected.append((obj[0],obj[1]))
    if not selected:raise ValueError('No indexed batches for requested split and kind')
    return identity,selected


def train_proposed(model,optimizer,train_batches,validation_batches,release,tasks,*,device='cpu',epochs=1,patience=5,seed=0,collector=None):
    identity=validate_release(release,tasks)
    if epochs<1 or patience<1:raise ValueError('Positive epochs and patience required')
    device=device_for(device);torch.manual_seed(seed);random.seed(seed);criterion=MultiTaskLoss();best=None;state=None;optim_state=None;stale=0;history=[]
    if collector: collector.event('run_start',device=str(device),seed=seed)
    for epoch in range(epochs):
        begin=time.perf_counter();tr=train_epoch(model,train_batches,optimizer,criterion,device)
        val=evaluate(model,validation_batches,criterion,device)
        if device.type=='cuda':torch.cuda.synchronize(device)
        record={'epoch':epoch+1,'train_loss':tr['mean_loss'],'validation_loss':val['mean_loss'],'seconds':time.perf_counter()-begin};history.append(record)
        if collector: collector.epoch(**record,training_batches=tr['batches'],validation_batches=val['batches'],optimizer_steps=tr['batches'],loss_semantics='mean of batch means')
        if best is None or val['mean_loss']<best:
            best=val['mean_loss'];state=copy.deepcopy(model.state_dict());optim_state=copy.deepcopy(optimizer.state_dict());stale=0
        else:stale+=1
        if stale>=patience:break
    model.load_state_dict(state);optimizer.load_state_dict(optim_state)
    if collector: collector.event('run_complete',epochs=len(history),best_validation_loss=best)
    return {'dataset':identity,'history':history,'best_validation_loss':best,'device':str(device),'seed':seed}


def pilot_fixture():
    """Two tiny synthetic graphs; exclusively for engineering smoke tests."""
    node={'x':torch.tensor([[1.,0.],[0.,1.]]),'feature_mask':torch.tensor([[True,False],[True,True]]),
          'active':torch.tensor([True,True]),'ids':['a','b'],'batch':torch.tensor([0,1]),'candidate_mask':torch.tensor([True,True])}
    seq=[{'nodes':{'xapp':node},'edges':{}}]
    labels={'xapp':{'anomaly':torch.tensor([1.,0.]),'anomaly_mask':torch.tensor([True,True]),
                    'failure':torch.tensor([1,0]),'failure_mask':torch.tensor([True,True]),'rca_target':torch.tensor([True,True])}}
    return [(seq,labels)]


def benchmark_inference(model,sequence,*,device='cpu',warmup=2,repeats=10):
    from .engine import _move
    if warmup<0 or repeats<1:raise ValueError('Invalid benchmark counts')
    device=device_for(device);model.to(device);model.eval();sequence=_move(sequence,device);times=[]
    def sync():
        if device.type=='cuda':torch.cuda.synchronize(device)
    if device.type=='cuda':torch.cuda.reset_peak_memory_stats(device)
    with torch.no_grad():
        for _ in range(warmup):model(sequence)
        sync()
        for _ in range(repeats):
            sync();start=time.perf_counter();model(sequence);sync();times.append(time.perf_counter()-start)
    return {'device':str(device),'repeats':repeats,'seconds':times,'mean_seconds':sum(times)/len(times),
            'parameters':sum(p.numel() for p in model.parameters()),
            'peak_cuda_bytes':torch.cuda.max_memory_allocated(device) if device.type=='cuda' else None,
            'scope':'model-only; not a Near-RT deployment latency'}


def export_cpu(checkpoint,output,release,tasks,artifacts):
    """Create a CPU portable model file with explicit preprocessing provenance."""
    identity=validate_release(release,tasks)
    required=('feature_schema','graph_schema','label_mapping','normalization','window_settings','candidate_rules','thresholds','code_commit')
    if any(k not in artifacts or artifacts[k] is None or artifacts[k]=='' or artifacts[k]=={} for k in required):raise ValueError('Missing required preprocessing artifacts')
    obj=torch.load(checkpoint,map_location='cpu',weights_only=True)
    if obj['metadata'].get('manifest_sha256')!=identity['manifest_sha256']:raise ValueError('Checkpoint dataset mismatch')
    output=Path(output)
    if output.exists():raise FileExistsError(output)
    torch.save({'format':'cpu-model-v1','model':obj['model'],'model_config':obj['metadata']['model_config'],
                'dataset':identity,'artifacts':artifacts},output)
    return {'path':str(output),'sha256':sha256(output),'dataset':identity}


def train_sage(model,optimizer,train_batches,validation_batches,release,tasks,*,device='cpu',epochs=1,seed=0,collector=None):
    """Train and select a Sage-inspired checkpoint using validation loss."""
    identity=validate_release(release,tasks);device=device_for(device);model.to(device);torch.manual_seed(seed)
    if epochs<1:raise ValueError('epochs must be positive')
    history=[];best=None;state=None;optim_state=None
    if collector: collector.event('run_start',device=str(device),seed=seed)
    for epoch in range(epochs):
        begin=time.perf_counter();train=model.train_epoch(train_batches,optimizer,device=device);model.eval();loss=[]
        with torch.no_grad():
            for features,targets in validation_batches:
                features={k:v.to(device) for k,v in features.items()};targets={k:v.to(device) for k,v in targets.items()}
                v=model.objective(features,targets)
                if not torch.isfinite(v):raise ValueError('Nonfinite validation loss')
                loss.append(float(v))
        if not loss:raise ValueError('Empty validation set')
        value=sum(loss)/len(loss)
        if device.type=='cuda':torch.cuda.synchronize(device)
        history.append({'epoch':epoch+1,'train_loss':train['loss'],'validation_loss':value,'seconds':time.perf_counter()-begin})
        if collector: collector.epoch(**history[-1],training_batches=train['batches'],validation_batches=len(loss),optimizer_steps=train['batches'],loss_semantics='mean of batch means')
        if best is None or value<best:best=value;state=copy.deepcopy(model.state_dict());optim_state=copy.deepcopy(optimizer.state_dict())
    model.load_state_dict(state);optimizer.load_state_dict(optim_state)
    if collector: collector.event('run_complete',epochs=len(history),best_validation_loss=best)
    return {'dataset':identity,'history':history,'best_validation_loss':best,'device':str(device),'seed':seed,
            'limitation':'Sage-inspired approximation; not verified against the original method'}


def select_threshold(records,candidates):
    from .metrics import anomaly_metrics
    if not records or not candidates:raise ValueError('Validation observations and candidate thresholds required')
    scored=[(anomaly_metrics(records,threshold=x)['f1'],float(x)) for x in candidates]
    valid=[(f,t) for f,t in scored if f is not None]
    if not valid:raise ValueError('No defined validation F1')
    return max(valid,key=lambda x:(x[0],-x[1]))[1]


def validate_result_records(release,identity,data,split):
    """Require result records to identify the same release and assigned group."""
    if split not in ('train','validation','test') or data.get('manifest_sha256')!=identity['manifest_sha256'] or data.get('split')!=split:
        raise ValueError('Result release or split mismatch')
    manifest=json.loads((Path(release)/'manifest.json').read_text());allowed=set(manifest['partitions'][split])
    for name in ('anomaly','classification','rca'):
        task={'anomaly':'anomaly','classification':'failure','rca':'rca'}[name]
        if data.get(name) and task not in identity['tasks']:raise ValueError('Evaluation task not validated by release gate')
        for record in data.get(name,[]):
            if record.get('source_group') not in allowed:raise ValueError('Result group not assigned to requested split')
    return data


def single_task_batches(batches,task):
    """Remove only labels and graph status irrelevant to the selected task."""
    if task not in ('anomaly','failure','rca'):raise ValueError('Unknown task')
    result=[]
    for snapshots,labels in batches:
        reduced={}
        for kind,entry in labels.items():
            if kind=='__rca_graph_status__':
                if task=='rca':reduced[kind]=entry
                continue
            prefixes={'anomaly':('anomaly','anomaly_mask'),'failure':('failure','failure_mask'),'rca':('rca_target','rca_supervision_mask')}
            reduced[kind]={k:v for k,v in entry.items() if k in prefixes[task]}
        result.append((snapshots,reduced))
    return result
