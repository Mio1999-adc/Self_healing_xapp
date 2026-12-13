import importlib.util
import os
from pathlib import Path
import sys
import time
import types
import unittest
from unittest.mock import patch

# Load health state without importing the native RMR client into the test process.
module=types.ModuleType('lib.xAppBase')
class Stub:
    @classmethod
    def start_function(cls, fn): return fn
module.xAppBase=Stub
with patch.dict(sys.modules, {'lib':types.ModuleType('lib'), 'lib.xAppBase':module}):
    spec=importlib.util.spec_from_file_location('test_monitor', Path(__file__).resolve().parents[2]/'self-healing-xapps/kpi-monitor/monitor.py')
    monitor=importlib.util.module_from_spec(spec); spec.loader.exec_module(monitor)

class HealthTests(unittest.TestCase):
    def test_readiness_requires_fresh_decoded_indication(self):
        state=monitor.Status(); state.set(rmr_ready=True,subscription_state='active',functional_state='SUBSCRIBING')
        self.assertFalse(state.snapshot()['ready'])
        state.set(last_indication_monotonic=time.monotonic(),functional_state='ACTIVE')
        self.assertTrue(state.snapshot()['ready'])
        state.set(last_indication_monotonic=time.monotonic()-100)
        self.assertEqual(state.snapshot()['functional_state'],'DEGRADED')
        self.assertFalse(state.snapshot()['ready'])
    def test_waiting_keeps_process_alive_but_not_ready(self):
        state=monitor.Status(); state.set(subscription_state='disconnected',functional_state='WAITING_FOR_E2')
        self.assertTrue(state.snapshot()['process_alive'])
        self.assertFalse(state.snapshot()['ready'])

if __name__=='__main__': unittest.main()
