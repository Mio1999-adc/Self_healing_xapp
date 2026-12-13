import unittest
from data_pipeline.features.rcaeval_semantics import map_column,extract_value
class SemanticsTests(unittest.TestCase):
 def test_metrics_do_not_claim_unsupported_units(self):
  self.assertEqual(map_column('cartservice_cpu')['unit'],'percent_of_one_core')
  self.assertEqual(map_column('cartservice_mem')['unit'],'bytes')
  self.assertEqual(map_column('cartservice_error')['feature'],'http_5xx_rate')
  self.assertIn('not internal',map_column('cartservice_latency-90')['semantics'])
  self.assertIsNone(map_column('cartservice_restart'))
 def test_missing_values_and_masks(self):
  self.assertFalse(extract_value({'x_mem':float('nan')},'x_mem')['available'])
  self.assertEqual(extract_value({'x_mem':0},'x_mem')['value'],0)
