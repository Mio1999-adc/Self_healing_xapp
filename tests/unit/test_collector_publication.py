"""Exercise the collector event buffer with synthetic data, not live evidence."""
import importlib.util
import pathlib
import sys
import types
import unittest

lib = types.ModuleType('lib')
base = types.ModuleType('lib.xAppBase')
class XAppBase:
    start_function = staticmethod(lambda f: f)
base.xAppBase = XAppBase
sys.modules['lib'] = lib
sys.modules['lib.xAppBase'] = base
path = pathlib.Path(__file__).resolve().parents[2] / 'self-healing-xapps/kpi-monitor/monitor.py'
spec = importlib.util.spec_from_file_location('monitor', path)
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)

class Publication(unittest.TestCase):
    def test_realistic_measurements_and_bounded_buffer(self):
        monitor.measurement_events.clear()
        monitor.publish_measurements('test-node', 7, {'metric':[0.0, float('nan'), None]}, '2020-01-01T00:00:00+00:00')
        event = monitor.measurement_events[-1]
        self.assertEqual(event['measurement_value'], 0.0)
        self.assertIsNone(event['cell_id'])
        self.assertIsNone(event['measurement_unit'])
        self.assertEqual(len(monitor.measurement_events), 1)
        monitor.publish_measurements('test-node', 7, {'metric':list(range(300))}, '2020-01-01T00:00:00+00:00')
        self.assertEqual(len(monitor.measurement_events), 256)
        self.assertEqual(len({e['event_id'] for e in monitor.measurement_events}), 256)

if __name__ == '__main__': unittest.main()
