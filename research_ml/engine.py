"""Explicit offline training and resumable checkpoints; never launches on import."""
import os
from pathlib import Path
import tempfile
import torch
from .losses import multitask_loss
from .readiness import validate_release


def training_step(model,optimizer,snapshots,labels,weights=(1.,1.,1.),clip_norm=1.):
    model.train();optimizer.zero_grad(set_to_none=True)
    result=multitask_loss(model(snapshots),labels,weights,rca_graph_status=labels.get('__rca_graph_status__'))
    if not (result['anomaly_supported'] or result['failure_supported'] or result['rca_graphs']):
        raise ValueError('No supervised task is available in this batch')
    if not torch.isfinite(result['loss']):raise ValueError('Nonfinite loss')
    result['loss'].backward()
    for p in model.parameters():
        if p.grad is not None and not torch.isfinite(p.grad).all():raise ValueError('Nonfinite gradient')
    if clip_norm is not None:torch.nn.utils.clip_grad_norm_(model.parameters(),clip_norm,error_if_nonfinite=True)
    optimizer.step()
    return {k:(float(v.detach()) if isinstance(v,torch.Tensor) else v) for k,v in result.items()}


def evaluate(model, batches, weights=(1., 1., 1.), criterion=None, device=None):
    """Compute a validation loss without optimizer updates; reject empty data."""
    if callable(weights):
        if criterion is not None and device is None: device=criterion
        criterion=weights;weights=(1.,1.,1.)
    if device is not None:model.to(device)
    was_training = model.training
    model.eval()
    total = 0.; count = 0
    try:
        with torch.no_grad():
            for snapshots, labels in batches:
                if device is not None:snapshots,labels=_move(snapshots,device),_move(labels,device)
                result = criterion(model(snapshots),labels) if criterion else multitask_loss(model(snapshots), labels, weights, rca_graph_status=labels.get('__rca_graph_status__'))
                if not (result['anomaly_supported'] or result['failure_supported'] or result['rca_graphs']):
                    raise ValueError('No supervised task is available in validation batch')
                if not torch.isfinite(result['loss']): raise ValueError('Nonfinite validation loss')
                total += float(result['loss']); count += 1
    finally:
        model.train(was_training)
    if not count: raise ValueError('Empty or exhausted validation batches')
    return {'mean_loss': total / count, 'batches': count}


def fit(model,optimizer,training_batches,release_dir,tasks,epochs=1,weights=(1.,1.,1.),
        validation_batches=None,patience=None,min_delta=0.):
    """Train on an accepted release, selecting epochs only by validation loss.

    Batch inputs must be re-iterable (e.g. a DataLoader) or a zero-argument
    factory; an exhausted iterator fails explicitly instead of silently training.
    """
    import copy
    identity=validate_release(release_dir,tasks)
    if not isinstance(epochs,int) or epochs<1:raise ValueError('epochs must be positive')
    if patience is not None and (not isinstance(patience,int) or patience<1 or validation_batches is None):
        raise ValueError('Positive patience requires validation batches')
    if min_delta < 0: raise ValueError('min_delta must be nonnegative')
    history=[]; best=None; best_state=None; best_optimizer=None; stale=0
    def batches(source): return source() if callable(source) else iter(source)
    for epoch in range(epochs):
        count=0;total=0.
        for snapshots,labels in batches(training_batches):
            result=training_step(model,optimizer,snapshots,labels,weights);total+=result['loss'];count+=1
        if not count:raise ValueError('Empty or exhausted training batches')
        record={'epoch':epoch+1,'mean_loss':total/count,'batches':count}
        if validation_batches is not None:
            validation=evaluate(model,batches(validation_batches),weights)
            record['validation_loss']=validation['mean_loss']
            if best is None or validation['mean_loss'] < best-min_delta:
                best=validation['mean_loss'];stale=0
                best_state=copy.deepcopy(model.state_dict());best_optimizer=copy.deepcopy(optimizer.state_dict())
                record['best']=True
            else: stale+=1;record['best']=False
        history.append(record)
        if patience is not None and stale>=patience: break
    if best_state is not None:
        model.load_state_dict(best_state);optimizer.load_state_dict(best_optimizer)
    return {'dataset':identity,'history':history,'best_validation_loss':best,
            'early_stopped':len(history)<epochs}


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


def load_checkpoint(path,model,optimizer,expected_manifest_sha256,expected_model_config=None):
    obj=torch.load(path,map_location='cpu',weights_only=True)
    if obj['metadata'].get('manifest_sha256')!=expected_manifest_sha256:raise ValueError('Dataset release mismatch')
    if expected_model_config is not None and obj['metadata'].get('model_config') != expected_model_config:raise ValueError('Model configuration mismatch')
    model.load_state_dict(obj['model'])
    if optimizer is not None:optimizer.load_state_dict(obj['optimizer'])
    torch.set_rng_state(obj['torch_rng_state'])
    return obj['metadata']


def _move(value,device):
    if torch.is_tensor(value):return value.to(device)
    if isinstance(value,dict):return {k:_move(v,device) for k,v in value.items()}
    if isinstance(value,list):return [_move(v,device) for v in value]
    if isinstance(value,tuple):return tuple(_move(v,device) for v in value)
    return value


def train_epoch(model,loader,optimizer,criterion,device='cpu',clip_norm=1.):
    """Low-level epoch primitive; formal training must use an accepted release."""
    model.to(device);model.train();total=0.;count=0
    for snapshots,labels in loader:
        snapshots,labels=_move(snapshots,device),_move(labels,device)
        optimizer.zero_grad(set_to_none=True);result=criterion(model(snapshots),labels)
        if not (result['anomaly_supported'] or result['failure_supported'] or result['rca_graphs']):raise ValueError('No supervised task is available')
        loss=result['loss']
        if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
        loss.backward()
        for p in model.parameters():
            if p.grad is not None and not torch.isfinite(p.grad).all():raise ValueError('Nonfinite gradient')
        if clip_norm is not None:torch.nn.utils.clip_grad_norm_(model.parameters(),clip_norm,error_if_nonfinite=True)
        optimizer.step();total+=float(loss.detach());count+=1
    if not count:raise ValueError('Empty training loader')
    return {'mean_loss':total/count,'batches':count}


def predict(model,loader,device='cpu'):
    """Return structured detached CPU predictions, one dictionary per batch."""
    was_training=model.training;model.to(device);model.eval();result=[]
    try:
        with torch.no_grad():
            for item in loader:
                snapshots=item[0] if isinstance(item,tuple) else item
                out=model(_move(snapshots,device))
                result.append({t:{k:(v.detach().cpu() if torch.is_tensor(v) else v) for k,v in fields.items()} for t,fields in out.items()})
    finally:model.train(was_training)
    return result
