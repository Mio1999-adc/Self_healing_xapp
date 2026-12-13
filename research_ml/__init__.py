"""Offline model library. Optional PyG and XGBoost imports are lazy."""

def available_models():
    return ('proposed','ric_rule','microrca','baro','sage')

def available_legacy_models():
    return ('proposed','threshold','xgboost','gru','lstm','gcn','graphsage','gat','rgcn','hgt','gru_gcn','gru_rgcn')

def method_capabilities():
    return {
        'ric_rule': {'id':'B1','kind':'rule','training':False,'calibration':True,'tasks':['anomaly','failure','rca','recommendation'],'incremental':True,'required_inputs':['timestamp','components','observable candidates']},
        'microrca': {'id':'B2','kind':'graph','training':False,'calibration':False,'tasks':['rca'],'incremental':False,'classification':'inspired approximation','required_inputs':['invocation latency histories','observed dependencies','candidates']},
        'baro': {'id':'B3','kind':'statistical','training':False,'calibration':False,'tasks':['anomaly','rca'],'incremental':True,'classification':'inspired approximation','required_inputs':['timestamped multivariate metrics','component mapping']},
        'sage': {'id':'B6','kind':'gradient-trained','training':True,'calibration':False,'tasks':['rca'],'incremental':False,'classification':'inspired approximation','required_inputs':['dependency DAG','features','training targets','normal intervention features']},
        'proposed': {'kind':'gradient-trained','training':True,'tasks':['anomaly','failure','rca']}
    }


def create_model(name,**config):
    name={'B1':'ric_rule','B2':'microrca','B3':'baro','B6':'sage'}.get(name,name)
    if name=='ric_rule':
        from .research_baselines.ric_rule import RicRule
        return RicRule(**config)
    if name=='microrca':
        from .research_baselines.microrca import MicroRCA
        return MicroRCA(**config)
    if name=='baro':
        from .research_baselines.baro import Baro
        return Baro(**config)
    if name=='sage':
        from .research_baselines.sage import Sage
        return Sage(**config)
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
