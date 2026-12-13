"""Synthetic unit fixtures only; these are not live RAN measurements."""
import importlib.util
import pathlib
import unittest
p = pathlib.Path(__file__).resolve().parents[2] / 'self-healing-xapps/common/algorithms.py'
spec = importlib.util.spec_from_file_location('algorithms', p)
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

class ResearchAlgorithms(unittest.TestCase):
    def test_input_validation(self):
        good = dict(schema_version='1.0', event_id='fixture', measurement_name='fixture', measurement_value=0, valid=True)
        self.assertTrue(a.measurement_valid(good))
        self.assertFalse(a.measurement_valid(dict(good, measurement_value=float('nan'))))
        self.assertFalse(a.measurement_valid(dict(good, measurement_value=True)))
    def test_zero_variance_and_short_history(self):
        self.assertEqual(a.anomaly(0, [0]*5)['decision'], 'NORMAL')
        self.assertEqual(a.anomaly(1, [0]*5)['decision'], 'KPI_ANOMALY')
        self.assertEqual(a.anomaly(0, [])['decision'], 'INSUFFICIENT_DATA')
    def test_predict_and_policy(self):
        self.assertFalse(a.predict([1])['valid'])
        self.assertEqual(a.predict([1,2,3,4,5])['predicted_value'], 3)
        self.assertEqual(a.steering({'valid':True}, {'valid':True})['decision'], 'NO_ACTION')
        self.assertFalse(a.steering({'valid':False}, {'valid':True})['valid'])
    def test_result_contract(self):
        result = dict(schema_version='1.0', result_id='fixture', source_measurement_event_id='measurement',
                      measurement_name='metric', processed_at='2020-01-01T00:00:00+00:00',
                      valid=True, source_component_id='xapp:anomaly-detection:001')
        self.assertTrue(a.analysis_result_valid(result, 'xapp:anomaly-detection:001'))
        self.assertFalse(a.analysis_result_valid(dict(result, valid='yes'), 'xapp:anomaly-detection:001'))
        self.assertFalse(a.analysis_result_valid(result, 'xapp:load-prediction:001'))

if __name__ == '__main__': unittest.main()
