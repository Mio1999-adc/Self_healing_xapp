import unittest
from data_pipeline.partitioning.leakage import validate_partitions
class LeakageTests(unittest.TestCase):
 def test_unknown_group_and_future_are_rejected(self):
  cases=[{'case_id':'a','source_run_id':None}];wins=[{'case_id':'a','split':'train','snapshot_times':[1,4],'cutoff':3,'candidate_source':'observable_eligibility','contains_ground_truth_features':False}]
  r=validate_partitions(cases,{'a':'train'},wins);self.assertEqual(r['status'],'FAIL');self.assertTrue(any('source-run' in e for e in r['errors']));self.assertTrue(any('future' in e for e in r['errors']))
 def test_duplicate_across_split_rejected(self):
  cases=[{'case_id':'a','source_run_id':'g1','observation_hashes':['same']},{'case_id':'b','source_run_id':'g2','observation_hashes':['same']}]
  self.assertEqual(validate_partitions(cases,{'a':'train','b':'test'},[])['status'],'FAIL')
 def test_independent_groups_can_pass(self):
  cases=[{'case_id':'a','source_run_id':'g1'},{'case_id':'b','source_run_id':'g2'}]
  self.assertEqual(validate_partitions(cases,{'a':'train','b':'test'},[])['status'],'PASS')
