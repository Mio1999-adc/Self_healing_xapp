import json,tempfile,unittest
from pathlib import Path
from evaluation import evaluate_detection,evaluate_classification,evaluate_rca,evaluate_impact,evaluate_recovery,evaluate_reliability,aggregate_results,paired_comparison,detection_summary,RuntimeProfiler
from evaluation.measurement import event_record,event_duration,append_jsonl,atomic_summary,host_sample

class EvaluationTests(unittest.TestCase):
 def test_detection_and_classification(self):
  x=evaluate_detection([{'label':1,'score':.8},{'label':1,'score':.2},{'label':0,'score':.9},{'label':0,'score':.1}]);self.assertEqual(x['accuracy'],.5);self.assertEqual(x['false_negative_rate'],.5)
  self.assertIsNone(evaluate_detection([{'label':1,'score':.8}])['roc_auc'])
  c=evaluate_classification([{'label':'a','prediction':'a'},{'label':'b','prediction':'a'}],['a','b']);self.assertEqual(c['normalized_confusion_matrix'],[[1.,0.],[1.,0.]])
 def test_root_missing_and_normal(self):
  r=evaluate_rca([{'root':'a','candidates':['a','b'],'scores':[1,1]},{'root':'z','candidates':['a'],'scores':[1]},{'root':None,'candidates':[],'scores':[]}])
  self.assertEqual((r['missing_roots'],r['excluded'],r['hits']['1']),(1,1,.5));self.assertEqual(r['conditional_mrr'],1.)
 def test_impact_and_reliability(self):
  self.assertEqual(evaluate_impact(['a'],['a'],['a'])['status'],'INSUFFICIENT_DATA')
  self.assertAlmostEqual(evaluate_impact(['a','b'],['a'],['a','b'],independently_verified=True)['precision'],.5)
  x=evaluate_reliability([{'start':0,'end':10,'eligible':['a','b'],'healthy':['a'],'degraded':['b'],'unknown':[]}]);self.assertEqual(x['affected_xapp_seconds'],10);self.assertEqual(x['availability_known_time'],.5)
 def test_recovery_and_detection(self):
  with self.assertRaises(ValueError):evaluate_recovery([{'outcome':'success','verified_fault_onset':1,'functional_restoration':3}])
  x=evaluate_recovery([{'outcome':'success','verified_fault_onset':1,'functional_restoration':3,'stabilization_complete':4,'functional_verified':True},{'outcome':'timeout'}]);self.assertEqual(x['success_rate'],.5);self.assertEqual(x['timeouts'],1)
  d=detection_summary([{'verified_fault_onset':10,'first_valid_detection':12},{'verified_fault_onset':5,'first_valid_detection':3},{'verified_fault_onset':1,'censored':True}]);self.assertEqual((d['mean_delay'],d['missed'],d['censored']),(2,1,1))
 def test_aggregation(self):
  rows=[{'method':'m','case_id':'a','value':1},{'method':'m','case_id':'a','value':3},{'method':'m','case_id':'b','value':4}]
  x=aggregate_results(rows,['method'],bootstrap_samples=20);self.assertEqual(x[0]['mean'],3);self.assertEqual(x[0]['independent_units'],2)
  p=paired_comparison([{'case_id':'a','method':'b','value':0},{'case_id':'a','method':'p','value':1}],'b','p');self.assertIsNone(p['relative_change'])
 def test_events_storage_and_cpu(self):
  a=event_record('x','y','onset',monotonic_ns=10,clock_domain='process-1',provenance='fixture');b=event_record('x','y','done',monotonic_ns=20,clock_domain='process-1',provenance='fixture');self.assertEqual(event_duration(a,b),1e-8)
  b['clock_domain']='other'
  with self.assertRaises(ValueError):event_duration(a,b)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'events.jsonl';append_jsonl(p,a);self.assertEqual(len(p.read_text().splitlines()),1)
   s=Path(d)/'summary.json';atomic_summary(s,{'x':1})
   with self.assertRaises(FileExistsError):atomic_summary(s,{'x':2})
  self.assertGreater(host_sample()['host_available_memory_bytes'],0)
  with RuntimeProfiler() as profiler:sum(range(1000))
  self.assertGreaterEqual(profiler.results()['duration_seconds'],0)
 def test_export_and_capabilities(self):
  from evaluation.export import table_text
  from evaluation import capability
  self.assertIn('N/A',table_text([{'method':'m','score':None}],['method','score']))
  self.assertIn('method,score',table_text([{'method':'m','score':1}],['method','score'],'csv'))
  self.assertIn('tabular',table_text([{'a':'x'}],['a'],'latex'))
  self.assertEqual(capability('baro','recovery_execution')['status'],'NOT_APPLICABLE')
 def test_schema_and_stages(self):
  from evaluation.schemas import measurement_record
  from evaluation.measurement import StageTimer
  record=measurement_record(experiment_id='e',run_id='r',method='proposed',record_type='prediction',provenance='fixture',payload={'score':.4})
  self.assertEqual(record['schema_version'],'evaluation-measurement-v1')
  timer=StageTimer()
  with timer.measure('feature_extraction'):sum(range(10))
  self.assertGreaterEqual(timer.stages['feature_extraction'][0],0)
  with self.assertRaises(ValueError):measurement_record(experiment_id='e',run_id='r',method='m',record_type='prediction',provenance='x',validity='invented')
 def test_service_quality_and_cost(self):
  from evaluation.service_quality import observed_counter_rate,message_loss
  from evaluation.metrics import recovery_cost
  a={'runtime_id':'old','timestamp':1,'value':5};b={'runtime_id':'new','timestamp':2,'value':10}
  self.assertEqual(observed_counter_rate(a,b)['reason'],'runtime_changed')
  self.assertEqual(message_loss(['a','b'],['a','a'])['duplicates'],1)
  self.assertEqual(message_loss(None,None)['status'],'INSUFFICIENT_DATA')
  self.assertEqual(recovery_cost({'restart':.5},{'restart':2})['weighted_cost'],1.)
