"""Explicit offline training and resumable checkpoints; never launches on import."""
import os
from pathlib import Path
import tempfile
import torch
from .losses import multitask_loss
from .readiness import validate_release


def training_step(model,optimizer,snapshots,labels,weights=(1.,1.,1.),clip_norm=1.):
    model.train();optimizer.zero_grad(set_to_none=True)
    result=multitask_loss(model(snapshots),labels,weights)
    if not (result['anomaly_supported'] or result['failure_supported'] or result['rca_graphs']):
        raise ValueError('No supervised task is available in this batch')
    if not torch.isfinite(result['loss']):raise ValueError('Nonfinite loss')
    result['loss'].backward()
    for p in model.parameters():
        if p.grad is not None and not torch.isfinite(p.grad).all():raise ValueError('Nonfinite gradient')
    if clip_norm is not None:torch.nn.utils.clip_grad_norm_(model.parameters(),clip_norm,error_if_nonfinite=True)
    optimizer.step()
    return {k:(float(v.detach()) if isinstance(v,torch.Tensor) else v) for k,v in result.items()}


def fit(model,optimizer,training_batches,release_dir,tasks,epochs=1,weights=(1.,1.,1.)):
    """Training is gated on explicit accepted release evidence; no implicit execution."""
    identity=validate_release(release_dir,tasks)
    if not isinstance(epochs,int) or epochs<1:raise ValueError('epochs must be positive')
    history=[]
    for epoch in range(epochs):
        count=0;total=0.
        for snapshots,labels in training_batches:
            result=training_step(model,optimizer,snapshots,labels,weights);total+=result['loss'];count+=1
        if not count:raise ValueError('Empty or exhausted training batches')
        history.append({'epoch':epoch+1,'mean_loss':total/count,'batches':count})
    return {'dataset':identity,'history':history}


def save_checkpoint(path,model,optimizer,metadata):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise FileExistsError(path)
    if not metadata.get('manifest_sha256') or not metadata.get('model_config'):raise ValueError('Dataset identity and model configuration required')
    fd,temp=tempfile.mkstemp(prefix='.checkpoint-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as handle:
            torch.save({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'metadata':metadata,'torch_rng_state':torch.get_rng_state()},handle)
            handle.flush();os.fsync(handle.fileno())
        # Link rather than replace: a concurrently created checkpoint is never overwritten.
        os.link(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)


def load_checkpoint(path,model,optimizer,expected_manifest_sha256):
    obj=torch.load(path,map_location='cpu',weights_only=True)
    if obj['metadata'].get('manifest_sha256')!=expected_manifest_sha256:raise ValueError('Dataset release mismatch')
    model.load_state_dict(obj['model']);optimizer.load_state_dict(obj['optimizer']);torch.set_rng_state(obj['torch_rng_state'])
    return obj['metadata']
