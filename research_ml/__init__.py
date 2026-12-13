"""Offline model library. Optional PyG and XGBoost imports are lazy."""

def available_models():
    return ('proposed','threshold','xgboost','gru','lstm','gcn','graphsage','gat','rgcn','hgt','gru_gcn','gru_rgcn')


def create_model(name,**config):
    if name=='proposed':
        from .temporal_relational import TemporalRelationalModel
        return TemporalRelationalModel(**config)
    if name=='threshold':
        from .baselines import ThresholdBaseline
        return ThresholdBaseline(**config)
    if name=='xgboost':
        from .baselines import XGBoostBaseline
        return XGBoostBaseline(**config)
    if name in ('gru','lstm'):
        from .baselines import SequenceGraphBaseline
        return SequenceGraphBaseline(cell=name,**config)
    if name in ('gcn','graphsage','gat','rgcn','hgt','gru_gcn','gru_rgcn'):
        from .graph_baselines import GraphBaseline
        return GraphBaseline(kind=name,**config)
    raise ValueError('Unknown model: '+str(name))

# Lazy exports keep optional heavy dependencies out of a plain package import.
def __getattr__(name):
    if name in ('train_epoch','evaluate','predict'):
        from . import engine
        return getattr(engine,name)
    if name=='MultiTaskLoss':
        from .losses import MultiTaskLoss
        return MultiTaskLoss
    raise AttributeError(name)
