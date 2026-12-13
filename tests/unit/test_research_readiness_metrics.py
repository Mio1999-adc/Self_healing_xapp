import hashlib,json,tempfile,unittest
from pathlib import Path
from research_ml.metrics import root_cause_metrics
from research_ml.readiness import validate_release,REQUIRED_CHECKS

class ReadinessMetricsTests(unittest.TestCase):
 def test_ranking_ties_and_missing_root(self):
  result=root_cause_metrics([{'candidates':['b','a'],'scores':[1,1],'root':'a'}, {'candidates':['x'],'scores':[.5],'root':'missing'}])
  self.assertEqual(result['hits']['1'],.5);self.assertEqual(result['mrr'],.5);self.assertEqual(result['candidate_recall'],.5)
 def test_release_refuses_missing_overlap_and_tampering(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'evidence.json').write_text('{}');digest=hashlib.sha256(b'{}').hexdigest()
   m={'status':'ACCEPTED','release_id':'test','supported_tasks':{'anomaly':'PASS'},'checks':{k:{'status':'PASS','path':'evidence.json','sha256':digest} for k in REQUIRED_CHECKS},'partitions':{'train':['a'],'validation':['b'],'test':['c']}}
   (root/'manifest.json').write_text(json.dumps(m));self.assertEqual(validate_release(root,['anomaly'])['release_id'],'test')
   with self.assertRaises(ValueError):validate_release(root,['rca'])
   m['partitions']['test']=['a'];(root/'manifest.json').write_text(json.dumps(m))
   with self.assertRaises(ValueError):validate_release(root,['anomaly'])
   m['partitions']['test']=['c'];(root/'manifest.json').write_text(json.dumps(m));(root/'evidence.json').write_text('changed')
   with self.assertRaises(ValueError):validate_release(root,['anomaly'])
if __name__=='__main__':unittest.main()
