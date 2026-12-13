import tempfile,unittest
from pathlib import Path
from research_ml import available_models,create_model,method_capabilities

class RuleTests(unittest.TestCase):
 def test_rule_hysteresis_and_unknown(self):
  m=create_model('B1',thresholds={'cpu':.8,'memory':.8,'latency':10,'stale_seconds':10},consecutive=2,clear_consecutive=2)
  def obs(t,**v):return {'timestamp':t,'components':{'a':v},'candidates':['a']}
  self.assertFalse(m.diagnose(obs(1,cpu=.9)).anomaly_predictions['a'])
  result=m.diagnose(obs(2,cpu=.9));self.assertEqual(result.failure_predictions['a'],'CPU_OVERLOAD');self.assertEqual(result.ranked_candidates,['a'])
  self.assertIsNone(m.diagnose(obs(3)).anomaly_predictions['a'])
  m.diagnose(obs(4,cpu=.5));self.assertFalse(m.diagnose(obs(5,cpu=.5)).anomaly_predictions['a'])
  self.assertIsNone(m.diagnose(obs(6,last_output_timestamp=0)).failure_predictions['a'])
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'rules.json';m.save(p);self.assertEqual(m.load(p).thresholds,m.thresholds)
 def test_failures_and_ambiguity(self):
  m=create_model('ric_rule',thresholds={'cpu':1,'memory':1,'latency':1},consecutive=1)
  x={'timestamp':1,'components':{'b':{'crashed':True},'a':{'cpu':2,'dependency_failed':True}},'candidates':['a','b']}
  r=m.diagnose(x);self.assertEqual(r.failure_predictions['a'],'AMBIGUOUS');self.assertEqual(r.failure_predictions['b'],'CRASH');self.assertEqual(r.recommendations['a']['action'],'escalate')
 def test_registry(self):
  self.assertEqual(available_models(),('proposed','ric_rule','microrca','baro','sage'));self.assertEqual(method_capabilities()['sage']['id'],'B6')
 def test_detection_delay(self):
  from research_ml.metrics import detection_delay
  r=detection_delay([{'onset':10,'detected':13},{'onset':10,'detected':None},{}])
  self.assertEqual((r['mean_delay'],r['missing'],r['unsupported']),(3.,1,1))
 def test_calibration_and_supported_failures(self):
  m=create_model('B1',consecutive=1)
  m.calibrate([{'components':{'x':{'cpu':.2,'memory':.3,'latency':2}}},{'components':{'x':{'cpu':.4,'memory':.5,'latency':3}}}],.5)
  result=m.diagnose({'timestamp':1,'components':{
   'c':{'cpu':1},'m':{'memory':1},'l':{'latency':10},'d':{'dependency_failed':True},'x':{'crashed':True}},'candidates':['c','m','l','d','x']})
  self.assertEqual(result.failure_predictions,{'c':'CPU_OVERLOAD','d':'DEPENDENCY_FAILURE','l':'LATENCY_DEGRADATION','m':'MEMORY_EXHAUSTION','x':'CRASH'})
  self.assertTrue(all(not r['execute'] for r in result.recommendations.values()))
 def test_missing_breaks_consecutive_violation(self):
  m=create_model('B1',thresholds={'cpu':1},consecutive=2)
  def obs(t,c):return {'timestamp':t,'components':{'a':c}}
  m.diagnose(obs(1,{'cpu':2}));m.diagnose(obs(2,{}))
  self.assertNotEqual(m.diagnose(obs(3,{'cpu':2})).failure_predictions['a'],'CPU_OVERLOAD')
