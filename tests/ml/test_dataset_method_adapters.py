import unittest
import torch
from data_pipeline.adapters.method_inputs import ric_rule_observations,baro_observations,microrca_observations,sage_inputs,proposed_sequence
from research_ml import create_model
from tests.unit.test_dataset_preparation import snapshot
from test_temporal_relational import snapshot as model_snapshot

class MethodAdapterTests(unittest.TestCase):
 def test_all_four_native_method_inputs(self):
  records=[snapshot(i) for i in (1,2,3,4)]
  b1=create_model('B1',thresholds={'cpu':2},consecutive=1)
  for observation in ric_rule_observations(records,{'cpu':'cpu'}):result=b1.diagnose(observation)
  self.assertEqual(result.failure_predictions['b'],'CPU_OVERLOAD')
  b2=create_model('B2',birch_threshold=.03);result=b2.diagnose(microrca_observations(records,span_duration_proxy=True));self.assertIsInstance(result.ranked_candidates,list)
  inputs=baro_observations(records,['cpu','latency']);b3=create_model('B3',metric_names=inputs['metric_names'],component_for_metric=inputs['component_for_metric'])
  self.assertEqual(len(b3.replay(inputs['observations'])),4)
  parents={'a':[],'b':['a']};features=sage_inputs(records[-1],{'a':['cpu'],'b':['latency']},parents)
  b6=create_model('B6',feature_dims={'a':1,'b':1},parents=parents,output_service='b',hidden_dim=4,latent_dim=2)
  output=b6(features,sample=False)[0];self.assertTrue(torch.isfinite(output['b']).all())
  with self.assertRaises(ValueError):sage_inputs(records[-1],{'a':['cpu'],'b':['unknown']},parents)
 def test_proposed_adapter(self):
  from torch_geometric.data import HeteroData
  from data_pipeline.graphs.pyg_snapshots import temporal_batch
  d=HeteroData();d.case_id='case';d.timestamp=1;d['xapp'].x=torch.tensor([[1.,2.]])
  d['xapp'].feature_mask=torch.ones((1,2),dtype=torch.bool);d['xapp'].active=torch.ones(1,dtype=torch.bool);d['xapp'].candidate_mask=torch.ones(1,dtype=torch.bool);d['xapp'].logical_id=['a']
  seq=proposed_sequence(temporal_batch([[d]]));out=create_model('proposed',feature_dims={'xapp':2},hidden_dim=4)(seq)
  self.assertEqual(out['xapp']['anomaly_logits'].shape,(1,))
