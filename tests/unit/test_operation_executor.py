import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'platform/backend'))
from operations.executor import Executor, TARGET
from operations.store import ConflictError


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.manager = Mock()
        self.task = 'old'
        self.count = 0
        def registry(_):
            return [{'logical_id': TARGET, 'runtime_state': 'running', 'desired_replicas': 1,
                     'swarm_task_id': self.task, 'swarm_service_id': 'service'}]
        def replace(_): self.set_task('new')
        self.manager.restart_service.side_effect = replace
        def pipeline():
            self.count += 1
            return {'recommendation': {'ready': True, 'output_count': self.count}, 'collector': {'ready': True}}
        self.executor = Executor(Path(self.tmp.name)/'operations.db', pipeline,
            safety_observe=lambda **_: ([], {'state':'SAFE'}), manager_factory=lambda:self.manager,
            registry=registry, timeout=1, interval=0.001)
    def set_task(self, task): self.task = task
    def await_terminal(self, ident):
        for _ in range(2000):
            result = self.executor.store.get(ident)
            if result['state'] in ('SUCCEEDED','FAILED','BLOCKED','TIMED_OUT'): return result
            time.sleep(.001)
        self.fail('operation did not finish')
    def test_success_requires_new_task_and_advancing_output(self):
        op = self.executor.submit('replace', TARGET)
        result = self.await_terminal(op['id'])
        self.assertEqual(result['state'], 'SUCCEEDED')
        self.assertEqual(result['previous_identity'], 'old')
        self.assertEqual(result['new_identity'], 'new')
        self.assertGreater(result['functional']['later_outputs'], result['functional']['initial_outputs'])
    def test_unsafe_blocks_before_mutation(self):
        self.executor.safety_observe=lambda **_: ([], {'state':'WARNING'})
        result=self.await_terminal(self.executor.submit('replace', TARGET)['id'])
        self.assertEqual(result['state'], 'BLOCKED')
        self.manager.restart_service.assert_not_called()
    def test_unknown_target_and_action_rejected(self):
        for action, target in [('replace','unrelated'),('delete',TARGET)]:
            with self.assertRaises(ValueError): self.executor.submit(action,target)
        self.manager.restart_service.assert_not_called()
    def test_conflict_rejected(self):
        self.executor.store.create('replace', TARGET, 'test', {})
        with self.assertRaises(ConflictError): self.executor.submit('replace',TARGET)
    def test_timeout_does_not_claim_functional_success(self):
        self.executor.pipeline=lambda: {'recommendation': {'ready': True, 'output_count': 1}, 'collector': {'ready': True}}
        self.executor.timeout=.02
        result=self.await_terminal(self.executor.submit('replace',TARGET)['id'])
        self.assertEqual(result['state'], 'TIMED_OUT')
        self.assertFalse(result['functional']['verified'])
    def test_ambiguous_submission_is_not_retried(self):
        self.manager.restart_service.side_effect=RuntimeError('transport lost')
        result=self.await_terminal(self.executor.submit('replace',TARGET)['id'])
        self.assertEqual(result['state'], 'FAILED')
        self.assertIn('ambiguous',result['error'])
        self.manager.restart_service.assert_called_once()
