import tempfile,unittest
from pathlib import Path
import torch
from research_ml import available_legacy_models,create_model
from research_ml.engine import training_step,save_checkpoint,load_checkpoint
from test_temporal_relational import snapshot,labels

class LibraryTests(unittest.TestCase):
 def test_all_neural_models(self):
  for name in available_legacy_models():
   if name in ('threshold','xgboost'):continue
   with self.subTest(model=name):
    torch.manual_seed(3)
    cfg={'feature_dims':{'xapp':2,'container':1},'hidden_dim':4,'num_failure_classes':3}
    if name not in ('gru','lstm'):cfg.update(graph_depth=1)
    model=create_model(name,**cfg);opt=torch.optim.Adam(model.parameters(),lr=.01)
    seq=[snapshot(),snapshot('replacement')]
    before={k:p.detach().clone() for k,p in model.named_parameters()}
    result=training_step(model,opt,seq,labels());self.assertTrue(torch.isfinite(torch.tensor(result['loss'])))
    self.assertTrue(any(not torch.equal(before[k],p) for k,p in model.named_parameters()))
    model.eval()
    with torch.no_grad():out=model(seq)
    for t,v in out.items():
     self.assertTrue(torch.isfinite(v['anomaly_logits']).all());self.assertEqual(len(v['anomaly_logits']),2)
    for g in (0,1):self.assertAlmostEqual(sum(float(v['rca_probability'][v['batch']==g].sum()) for v in out.values()),1.,places=5)
    with tempfile.TemporaryDirectory() as d:
     p=Path(d)/'m.pt';save_checkpoint(p,model,opt,{'manifest_sha256':'a'*64,'model_config':cfg})
     other=create_model(name,**cfg);o=torch.optim.Adam(other.parameters(),lr=.01);load_checkpoint(p,other,o,'a'*64);other.eval()
     with torch.no_grad():otherout=other(seq)
     self.assertTrue(torch.allclose(out['xapp']['anomaly_logits'],otherout['xapp']['anomaly_logits']))
 def test_traditional(self):
  m=create_model('threshold',quantile=.5).fit([1,2,3,4]);self.assertEqual(m.predict([1,4]),[False,True])
  import numpy as np
  x=np.array([[0.,0.],[0.,1.],[1.,0.],[1.,1.]]*3);y=np.array([0,0,1,1]*3)
  m=create_model('xgboost',n_estimators=3,max_depth=2,learning_rate=.5).fit(x,y)
  self.assertEqual(len(m.predict(x)),len(y));self.assertEqual(m.predict_proba(x).shape,(len(y),2))
  self.assertGreater(len(set(m.predict(x).tolist())),1)
  multiclass=create_model('xgboost',task='failure',n_estimators=3,max_depth=2).fit([[0],[1],[2]]*8,[0,1,2]*8)
  self.assertEqual(multiclass.predict_proba([[0],[1],[2]]).shape,(3,3))
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'xgb.json';m.save(p);other=create_model('xgboost').load(p)
   self.assertTrue((m.predict(x)==other.predict(x)).all())
 def test_missing_types_and_empty_edges(self):
  for name in available_legacy_models():
   if name in ('threshold','xgboost'):continue
   with self.subTest(model=name):
    cfg={'feature_dims':{'xapp':2,'container':1},'hidden_dim':4,'num_failure_classes':3}
    if name not in ('gru','lstm'):cfg['graph_depth']=1
    m=create_model(name,**cfg);s=snapshot();s['nodes'].pop('container');s['edges']={}
    out=m([s]);self.assertEqual(len(out['xapp']['anomaly_logits']),2)
 def test_ablation_configuration(self):
  seq=[snapshot(),snapshot('replacement')]
  for options in ({'use_temporal':False},{'use_graph':False},{'use_edge_weights':False},
                  {'disabled_relations':('dependency',)},{'residual':False},
                  {'temporal_depth':2},{'enabled_heads':('anomaly',)}):
   m=create_model('proposed',feature_dims={'xapp':2,'container':1},hidden_dim=4,graph_depth=1,**options)
   out=m(seq)
   self.assertTrue(torch.isfinite(out['xapp']['anomaly_logits']).all())
   if 'enabled_heads' in options:self.assertNotIn('rca_logits',out['xapp'])
 def test_basic_learning_functions(self):
  from research_ml import train_epoch,evaluate,predict,MultiTaskLoss
  cfg={'feature_dims':{'xapp':2,'container':1},'hidden_dim':4,'graph_depth':1}
  m=create_model('proposed',**cfg);opt=torch.optim.Adam(m.parameters(),lr=.01);data=[([snapshot()],labels())]
  self.assertEqual(train_epoch(m,data,opt,MultiTaskLoss(),'cpu')['batches'],1)
  self.assertEqual(evaluate(m,data,MultiTaskLoss(),'cpu')['batches'],1)
  self.assertEqual(len(predict(m,data,'cpu')),1)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'checkpoint.pt';save_checkpoint(p,m,opt,{'manifest_sha256':'a'*64,'model_config':cfg})
   with self.assertRaisesRegex(ValueError,'configuration'):load_checkpoint(p,m,None,'a'*64,{'bad':1})
 def test_real_preview_forward_only(self):
  from data_pipeline.graphs.pyg_snapshots import SnapshotStore,temporal_batch
  from research_ml.pyg_adapter import temporal_batch_from_pyg
  base=Path(__file__).resolve().parents[2]/'results/dataset-acquisition/causal-snapshots/re2ob_checkoutservice_cpu_1'
  if not Path(str(base)+'.index.json').exists():self.skipTest('Preview not in clean checkout')
  store=SnapshotStore(str(base)+'.jsonl',str(base)+'.index.json',cache_size=1)
  seq=temporal_batch_from_pyg(temporal_batch([[store[0],store[1]],[store[10],store[11]]]))
  for name in available_legacy_models():
   if name in ('threshold','xgboost'):continue
   with self.subTest(model=name):
    cfg={'feature_dims':{'xapp':6},'hidden_dim':4,'num_failure_classes':3}
    if name not in ('gru','lstm'):cfg['graph_depth']=1
    m=create_model(name,**cfg);m.eval()
    with torch.no_grad():out=m(seq)
    self.assertTrue(torch.isfinite(out['xapp']['anomaly_logits']).all())
 def test_independent_graphs(self):
  for name in available_legacy_models():
   if name in ('threshold','xgboost'):continue
   with self.subTest(model=name):
    cfg={'feature_dims':{'xapp':2,'container':1},'hidden_dim':4,'num_failure_classes':3}
    if name not in ('gru','lstm'):cfg['graph_depth']=1
    torch.manual_seed(9);m=create_model(name,**cfg);m.eval();a=snapshot();b=snapshot()
    b['nodes']['xapp']['x'][0]=torch.tensor([200.,300.]);b['nodes']['container']['x'][0]=100.
    with torch.no_grad():one=m([a]);two=m([b])
    self.assertTrue(torch.allclose(one['xapp']['anomaly_logits'][1],two['xapp']['anomaly_logits'][1],atol=1e-6))
 def test_ablation_changes_computation(self):
  seq=[snapshot(),snapshot('replacement')];cfg={'feature_dims':{'xapp':2,'container':1},'hidden_dim':4,'graph_depth':1}
  torch.manual_seed(9);base=create_model('proposed',**cfg);base.eval()
  with torch.no_grad():expected=base(seq)['xapp']['representation']
  for options in ({'use_temporal':False},{'use_graph':False},{'disabled_relations':('dependency',)},{'residual':False}):
   variant=create_model('proposed',**cfg,**options);variant.load_state_dict(base.state_dict());variant.eval()
   with torch.no_grad():actual=variant(seq)['xapp']['representation']
   self.assertFalse(torch.allclose(expected,actual),str(options))
  # Weight ablation uses the same parameters and edge list with different aggregation.
  # A destination needs multiple incoming edges for normalized weights to matter.
  graph=snapshot();graph['nodes']['container']['batch']=torch.tensor([0,0]);graph['nodes']['xapp']['batch']=torch.tensor([0,1])
  graph['edges'][('container','dependency','xapp')]={'edge_index':torch.tensor([[0,1],[0,0]]),'weight':torch.tensor([.1,2.])}
  variant=create_model('proposed',**cfg,use_edge_weights=False);variant.load_state_dict(base.state_dict());variant.eval()
  with torch.no_grad():a=base([graph])['xapp']['representation'];b=variant([graph])['xapp']['representation']
  self.assertFalse(torch.allclose(a,b))
 def test_enabled_single_task_heads(self):
  from research_ml.losses import multitask_loss
  seq=[snapshot()]
  for task in ('anomaly','failure','rca'):
   with self.subTest(task=task):
    m=create_model('proposed',feature_dims={'xapp':2,'container':1},hidden_dim=4,graph_depth=1,enabled_heads=(task,))
    labs=labels()
    if task!='anomaly':
     for x in labs.values():x.pop('anomaly_mask',None)
    if task!='failure':
     for x in labs.values():x.pop('failure_mask',None)
    if task!='rca':
     for x in labs.values():x.pop('rca_target',None)
    losses=multitask_loss(m(seq),labs);losses['loss'].backward()
    self.assertTrue(torch.isfinite(losses['loss']))
