"""Synthetic tests for processing and correlation, never live evidence."""
import importlib.util
import os
import pathlib
import subprocess
import sys
import unittest
from datetime import datetime, timezone, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[2] / 'self-healing-xapps/common'
sys.path.insert(0, str(ROOT))

def service(role):
    os.environ['ROLE'] = role
    os.environ['INPUT_URLS'] = 'http://one,http://two' if role == 'traffic-steering' else 'http://one'
    spec = importlib.util.spec_from_file_location('service_' + role.replace('-', '_'), ROOT / 'service.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

class Pipeline(unittest.TestCase):
    def test_bad_configuration_rejected(self):
        env = dict(os.environ, ROLE='anomaly-detection', INPUT_URLS='http://one', HISTORY_WINDOW='2', MIN_SAMPLES='5')
        proc = subprocess.run([sys.executable, str(ROOT / 'service.py')], env=env, capture_output=True, text=True, timeout=20)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('Invalid port or freshness threshold', proc.stderr)
    def test_correlation_and_duplicate_handling(self):
        detector, predictor, policy = (service(x) for x in ('anomaly-detection','load-prediction','traffic-steering'))
        for i in range(8):
            event = dict(schema_version='1.0', event_id=f'fixture:{i}', measurement_name='metric',
                         measurement_value=0.0, valid=True, received_timestamp=datetime.now(timezone.utc).isoformat())
            detector.process_measurement(event)
            predictor.process_measurement(event)
            policy.process_steering(0, detector.OUTPUTS[-1])
            policy.process_steering(1, predictor.OUTPUTS[-1])
            detector.process_measurement(event)
        self.assertEqual(detector.METRICS['processed_count'], 8)
        self.assertEqual(policy.OUTPUTS[-1]['source_measurement_event_id'], 'fixture:7')
        self.assertEqual(policy.OUTPUTS[-1]['decision'], 'NO_ACTION')
        self.assertTrue(policy.OUTPUTS[-1]['valid'])
    def test_stale_is_rejected(self):
        detector = service('anomaly-detection')
        event = dict(schema_version='1.0', event_id='old', measurement_name='metric',
                     measurement_value=0, valid=True,
                     received_timestamp=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat())
        detector.process_measurement(event)
        self.assertEqual(detector.METRICS['invalid_input_count'], 1)
        self.assertEqual(len(detector.OUTPUTS), 0)

if __name__ == '__main__': unittest.main()
