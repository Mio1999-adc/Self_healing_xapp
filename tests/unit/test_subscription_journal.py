import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

stub = types.ModuleType('lib.xAppBase')
class Base:
    @classmethod
    def start_function(cls, fn): return fn
stub.xAppBase = Base
sys.modules.setdefault('lib', types.ModuleType('lib'))
sys.modules['lib.xAppBase'] = stub
source=Path(__file__).resolve().parents[2]/'self-healing-xapps/kpi-monitor/monitor.py'
spec=importlib.util.spec_from_file_location('monitor_under_test',source)
monitor=importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)

class JournalTests(unittest.TestCase):
    def test_previous_subscription_is_deleted_before_reuse(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'SUBSCRIPTION_JOURNAL':directory+'/journal.json'}):
            monitor.journal_write({'state':'active','subscription_id':'owned-id'})
            calls=[]
            subscriber=types.SimpleNamespace(UnSubscribe=lambda value: (calls.append(value) or (None,None,204)))
            self.assertTrue(monitor.reconcile_journal(types.SimpleNamespace(subscriber=subscriber)))
            self.assertEqual(calls,['owned-id'])
            self.assertEqual(monitor.journal_read(),{'state':'empty'})
    def test_ambiguous_request_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'SUBSCRIPTION_JOURNAL':directory+'/journal.json'}):
            monitor.journal_write({'state':'pending'})
            self.assertFalse(monitor.reconcile_journal(types.SimpleNamespace()))
            self.assertEqual(monitor.journal_read()['state'],'pending')

if __name__ == '__main__': unittest.main()
