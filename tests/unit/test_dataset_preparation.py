import unittest
from data_pipeline.features.temporal import resample_last,counter_rate
from data_pipeline.features.normalization import fit_robust_training,transform_robust
from data_pipeline.labels import rcaeval_case_annotation
from data_pipeline.inspection import inspect_snapshots
from data_pipeline.adapters.method_inputs import ric_rule_observations,baro_observations,microrca_observations


def snapshot(t):
 return {'case_id':'case','timestamp':t,'features':['cpu','latency'],'nodes':[
  {'id':'a','values':[1.,2.],'available':[True,True],'candidate':True,'active':True},
  {'id':'b','values':[3.,4.],'available':[True,True],'candidate':True,'active':True}],
  'edges':[{'source':0,'destination':1,'relation':'communication','evidence':'completed_parent_child_span_association','mean_child_span_duration_us':1e6*t}]}

class PreparationTests(unittest.TestCase):
 def test_causal_resampling_and_resets(self):
  rows=list(resample_last([(1,1.),(5,5.)],[0,2,4,5],max_age=2))
  self.assertEqual([x['value'] for x in rows],[None,1.,None,5.])
  self.assertEqual(counter_rate((1,3),(3,9))['value'],3.)
  self.assertEqual(counter_rate((1,9),(3,3))['reason'],'counter_reset')
 def test_normalization_is_training_only(self):
  train=[{'episode_id':'train','feature':'cpu','value':v} for v in (1,2,3)]
  stats=fit_robust_training(train,['train'],log_features=['cpu'])
  self.assertAlmostEqual(transform_robust(2,'cpu',stats)['value'],0.)
  self.assertFalse(transform_robust(None,'cpu',stats)['available'])
  with self.assertRaises(ValueError):fit_robust_training(train+[{'episode_id':'test','feature':'cpu','value':100}],['train'])
 def test_case_labels_do_not_create_node_labels(self):
  l=rcaeval_case_annotation({'case':'a','root_cause_service':'x','fault':'cpu'},['a','b'])
  self.assertFalse(l['root_in_candidates']);self.assertFalse(l['supervision']['node_anomaly'])
 def test_adapters_and_inspection(self):
  ss=[snapshot(i) for i in (1,2,3)]
  self.assertEqual(next(ric_rule_observations(ss,{'cpu':'cpu'}))['components']['a']['cpu'],1.)
  baro=baro_observations(ss,['cpu']);self.assertEqual(baro['metric_names'],['a|cpu','b|cpu'])
  with self.assertRaises(ValueError):microrca_observations(ss)
  self.assertEqual(microrca_observations(ss,span_duration_proxy=True)['invocations'][0]['latency'],[1.,2.,3.])
  self.assertEqual(inspect_snapshots(ss)['counts']['nodes'],6)
  ss[1]['case_id']='other'
  with self.assertRaises(ValueError):baro_observations(ss,['cpu'])
 def test_grouped_ratios_and_independence(self):
  from data_pipeline.partitioning.grouped_split import grouped_split
  cases=[{'episode_id':str(i),'source_group':'g'+str(i//2)} for i in range(12)]
  split=grouped_split(cases,seed=2,ratios=(.5,.25,.25))
  self.assertEqual(split['ratios'],[.5,.25,.25])
  self.assertEqual(sum(len(x) for x in split['episodes'].values()),12)
  self.assertTrue(all(len(set(split['groups'][a]) & set(split['groups'][b]))==0 for a,b in [('train','test'),('train','validation'),('validation','test')]))
 def test_accepted_ric_fault_stream(self):
  import json,tempfile,hashlib
  from pathlib import Path
  from data_pipeline.adapters.ric_fault_adapter import accepted_records
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);(root/'e1').mkdir();p=root/'e1'/'metrics.jsonl';p.write_text('{"t":1}\n')
   manifest=root/'manifest.json';record={'episode_id':'e1','state':'FINALIZED','acceptance_status':'ACCEPTED','files':[{'path':'e1/metrics.jsonl','size':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}]};manifest.write_text(json.dumps(record))
   self.assertEqual(list(accepted_records(root,manifest,'v1','e1/metrics.jsonl'))[0]['raw_observation'],{'t':1})
   p.write_text('{"t":2}\n')
   with self.assertRaises(ValueError):list(accepted_records(root,manifest,'v1','e1/metrics.jsonl'))
 def test_temporal_summaries_reject_future(self):
  from data_pipeline.features.temporal import summarize_window
  result=summarize_window([(1,1.),(2,None),(3,5.)],3)
  self.assertEqual((result['mean'],result['missing']),(3.,1))
  with self.assertRaises(ValueError):summarize_window([(4,1.)],3)
