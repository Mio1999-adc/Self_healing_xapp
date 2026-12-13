import tempfile,unittest
from pathlib import Path
import torch
from research_ml.temporal_relational import TemporalRelationalModel
from research_ml.engine import training_step,save_checkpoint,load_checkpoint
from research_ml.baselines import RecurrentBaseline,ThresholdBaseline


def snapshot(container_runtime='r1'):
 return {'nodes':{
  'xapp':{'x':torch.tensor([[1.,0.],[0.,1.]]),'feature_mask':torch.tensor([[1,0],[1,1]],dtype=torch.bool),'active':torch.ones(2,dtype=torch.bool),'ids':['a','b'],'batch':torch.tensor([0,1]),'candidate_mask':torch.ones(2,dtype=torch.bool)},
  'container':{'x':torch.tensor([[.5],[.7]]),'feature_mask':torch.ones(2,1,dtype=torch.bool),'active':torch.ones(2,dtype=torch.bool),'ids':['c','d'],'runtime_ids':[container_runtime,'r2'],'batch':torch.tensor([0,1]),'candidate_mask':torch.ones(2,dtype=torch.bool)}},
  'edges':{('container','dependency','xapp'):{'edge_index':torch.tensor([[0,1],[0,1]]),'weight':torch.tensor([.5,1.]),'weight_mask':torch.tensor([True,False])}}}


def labels():
 return {'xapp':{'anomaly':torch.tensor([1.,0.]),'anomaly_mask':torch.tensor([True,True]),'failure':torch.tensor([1,0]),'failure_mask':torch.tensor([True,True]),'rca_target':torch.tensor([True,False])},
         'container':{'rca_target':torch.tensor([False,True])}}


class ModelTests(unittest.TestCase):
 def test_forward_loss_gradient_and_reload(self):
  torch.manual_seed(7);model=TemporalRelationalModel({'xapp':2,'container':1},hidden_dim=8,graph_depth=1);opt=torch.optim.Adam(model.parameters(),lr=.01)
  seq=[snapshot(),snapshot('replacement')];out=model(seq)
  for graph in (0,1):
   p=sum(float(v['rca_probability'][v['batch']==graph].sum().detach()) for v in out.values());self.assertAlmostEqual(p,1.,places=6)
  before=model.anomaly.weight.detach().clone();res=training_step(model,opt,seq,labels());self.assertTrue(torch.isfinite(torch.tensor(res['loss'])));self.assertFalse(torch.equal(before,model.anomaly.weight))
  model.eval();expected=model(seq)['xapp']['anomaly_logits'].detach()
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'model.pt';meta={'manifest_sha256':'a'*64,'model_config':{'hidden_dim':8}}
   save_checkpoint(path,model,opt,meta);other=TemporalRelationalModel({'xapp':2,'container':1},hidden_dim=8,graph_depth=1);op2=torch.optim.Adam(other.parameters(),lr=.01)
   with self.assertRaises(ValueError):load_checkpoint(path,other,op2,'b'*64)
   load_checkpoint(path,other,op2,'a'*64);other.eval();self.assertTrue(torch.allclose(expected,other(seq)['xapp']['anomaly_logits']))
 def test_cross_graph_edge_rejected_and_empty_supervision(self):
  model=TemporalRelationalModel({'xapp':2,'container':1},hidden_dim=8);data=snapshot();data['edges'][('container','dependency','xapp')]['edge_index']=torch.tensor([[0],[1]])
  with self.assertRaisesRegex(ValueError,'crosses'):model([data])
  opt=torch.optim.Adam(model.parameters());
  with self.assertRaisesRegex(ValueError,'No supervised'):training_step(model,opt,[snapshot()],{})
 def test_replacement_does_not_reuse_previous_runtime_state(self):
  torch.manual_seed(5);model=TemporalRelationalModel({'xapp':2,'container':1},hidden_dim=8,graph_depth=0)
  a=model([snapshot('old'),snapshot('new')])['container']['representation'][0]
  b=model([snapshot('new')])['container']['representation'][0]
  self.assertTrue(torch.allclose(a,b))
 def test_baselines_fit_and_backward(self):
  threshold=ThresholdBaseline(.5).fit([1,2,3,4]);self.assertEqual(threshold.predict([1,4,None]),[False,True,None])
  for cell in ('gru','lstm'):
   model=RecurrentBaseline(2,hidden_dim=4,cell=cell);x=torch.randn(3,4,2);mask=torch.ones_like(x,dtype=torch.bool);active=torch.ones(3,4,dtype=torch.bool)
   optimizer=torch.optim.Adam(model.parameters());before=model.anomaly.weight.detach().clone()
   loss=model(x,mask,active)['anomaly_logits'].square().mean();loss.backward();optimizer.step()
   self.assertTrue(torch.isfinite(loss));self.assertFalse(torch.equal(before,model.anomaly.weight))
if __name__=='__main__':unittest.main()
