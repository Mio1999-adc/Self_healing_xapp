import tempfile,unittest
from pathlib import Path
import numpy as np
import torch
from research_ml import create_model

class SelectedBaselines(unittest.TestCase):
 def test_baro_online_replay_and_causality(self):
  cfg={'metric_names':['a_cpu','b_mem'],'component_for_metric':{'a_cpu':'a','b_mem':'b'},'min_history':5}
  rng=np.random.default_rng(2)
  data=[(i,{'a_cpu':float(rng.normal(0,.1)+(4 if i>=20 else 0)),'b_mem':float(rng.normal(0,.1))}) for i in range(30)]
  a=create_model('B3',**cfg);r=a.replay(data)
  self.assertTrue(any(x['change_detected'] for x in r[20:]))
  self.assertEqual(a.diagnose(20).ranked_candidates[0],'a')
  b=create_model('baro',**cfg);self.assertEqual(r[:15],b.replay(data[:15]))
  with self.assertRaises(ValueError):b.update(16,{'a_cpu':None,'b_mem':0})
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'baro.json';a.save(p);c=a.load(p);self.assertEqual(a.diagnose(20).ranked_candidates,c.diagnose(20).ranked_candidates)
 def test_microrca_graph_and_empty(self):
  m=create_model('B2',birch_threshold=.03)
  x={'invocations':[{'source':'a','destination':'b','latency':[1,1,1,1,9,9,9,9]}, {'source':'b','destination':'c','latency':[1,1,1,1,2,2,2,2]}], 'resources':{'b':{'host1':[1,1,1,1,8,8,8,8]}},'candidates':['a','b','c']}
  r=m.diagnose(x);self.assertTrue(r.ranked_candidates);self.assertTrue(r.metadata['weighted_edges']);self.assertFalse(r.metadata['reference_equivalent'])
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'micro.json';m.save(p);self.assertEqual(m.load(p).diagnose(x).ranked_candidates,r.ranked_candidates)
  empty=m.diagnose({'invocations':[{'source':'a','destination':'b','latency':[1]*8}], 'candidates':['a','b']});self.assertEqual(empty.ranked_candidates,[])
 def test_sage_learning_and_counterfactual(self):
  cfg={'feature_dims':{'a':2,'b':1},'parents':{'a':[],'b':['a']},'output_service':'b','hidden_dim':4,'latent_dim':2}
  torch.manual_seed(3);m=create_model('B6',**cfg);opt=torch.optim.Adam(m.parameters(),lr=.01)
  f={'a':torch.tensor([[1.,.5],[.2,.3]]),'b':torch.tensor([[.2],[.4]])};y={'a':torch.tensor([[.2],[.3]]),'b':torch.tensor([[1.],[.8]])}
  before=m.models['a'].decoder[-1].weight.detach().clone();loss=m.train_epoch([(f,y)],opt)['loss'];self.assertTrue(np.isfinite(loss));self.assertFalse(torch.equal(before,m.models['a'].decoder[-1].weight))
  out=m.diagnose(f,{'a':torch.zeros_like(f['a']),'b':torch.zeros_like(f['b'])},['a','b']);self.assertEqual(set(out.ranked_candidates),{'a','b'});self.assertFalse(out.metadata['causal_effect_verified'])
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'sage.pt';m.save(p);other=m.load(p)
   self.assertEqual(m.diagnose(f,{'a':torch.zeros_like(f['a'])},['a']).root_cause_scores,other.diagnose(f,{'a':torch.zeros_like(f['a'])},['a']).root_cause_scores)
 def test_static_and_shared_relation_ablation(self):
  from test_temporal_relational import snapshot
  from research_ml.ablation import static_topology
  a=snapshot();b=snapshot();b['edges']={}
  with self.assertRaises(ValueError):static_topology([a,b],a,11,10)
  static=static_topology([a,b],a,9,10);self.assertTrue(static[-1]['edges']);self.assertFalse(b['edges'])
  cfg={'feature_dims':{'xapp':2,'container':1},'hidden_dim':4,'graph_depth':1}
  m=create_model('proposed',**cfg,relation_specific=False)
  self.assertTrue(torch.isfinite(m(static)['xapp']['anomaly_logits']).all())
