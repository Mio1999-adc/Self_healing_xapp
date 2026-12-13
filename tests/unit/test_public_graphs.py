import math
import unittest
from data_pipeline.graphs.public_graphs import FEATURES, metric_columns, snapshot


class PublicGraphTests(unittest.TestCase):
    def test_only_supported_raw_fields_and_no_invented_edges(self):
        mapping=metric_columns(['time','frontend_cpu','frontend_mem','frontend_latency-50','cache_mem'])
        self.assertEqual(mapping['frontend'],{'cpu':'frontend_cpu','memory':'frontend_mem'})
        graph=snapshot('case',10,{'frontend_cpu':3,'frontend_mem':math.nan,'cache_mem':5},mapping)
        self.assertEqual(graph['edges'],[])
        node=next(n for n in graph['nodes'] if n['id']=='public-service:frontend')
        self.assertEqual(node['values'][0],3)
        self.assertTrue(node['available'][0])
        self.assertFalse(node['available'][1])
        self.assertEqual(node['values'][1],0)
        self.assertTrue(all(not x for x in node['available'][2:]))
        self.assertEqual(node['source_type'],'microservice')
    def test_timestamp_must_be_integer_and_ground_truth_is_not_feature(self):
        with self.assertRaises(ValueError): snapshot('case',1.2,{}, {})
        self.assertNotIn('root_cause',snapshot('case',1,{'x_cpu':4},{'x':{'cpu':'x_cpu'}}))
        self.assertEqual(len(FEATURES),6)

class TemporalWindowsTests(unittest.TestCase):
    def test_causal_window_indices_do_not_cross_gaps(self):
        from data_pipeline.graphs.temporal_windows import windows
        result=list(windows([1,2,3,5,6,7],length=3,stride=1))
        self.assertEqual([(x['start_time'],x['reference_time']) for x in result],[(1,3),(5,7)])
        self.assertEqual(result[0]['end_index'],2)
    def test_rejects_duplicate_timestamps(self):
        from data_pipeline.graphs.temporal_windows import windows
        with self.assertRaises(ValueError): list(windows([1,1,2],length=2,stride=1))
