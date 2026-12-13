import importlib.util
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

spec=importlib.util.spec_from_file_location('operation_store', Path(__file__).resolve().parents[2]/'platform/backend/operations/store.py')
module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)

class OperationStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=module.OperationStore(Path(self.temp.name)/'operations.sqlite')

    def test_serialization_and_transitions(self):
        op=self.store.create('restart','xapp:one','test',{})
        with self.assertRaises(module.ConflictError):
            self.store.create('restart','xapp:two','test',{})
        for state in ('VALIDATING','EXECUTING','VERIFYING'):
            self.store.transition(op['id'],state)
        result=self.store.transition(op['id'],'SUCCEEDED',infrastructure={'ok':True},functional={'ok':True})
        self.assertTrue(result['functional']['ok'])
        self.assertIsNotNone(result['started_at'])
        self.assertIsNotNone(result['completed_at'])
        self.assertEqual(self.store.create('verify','xapp:two','test',{})['state'],'QUEUED')

    def test_reconciliation_does_not_reexecute(self):
        op=self.store.create('restart','xapp:one','test',{})
        self.store.transition(op['id'],'VALIDATING')
        self.store.transition(op['id'],'EXECUTING')
        self.assertEqual(self.store.mark_interrupted_after_restart(),1)
        self.assertEqual(self.store.get(op['id'])['state'],'FAILED')
        self.assertIn('manual reconciliation',self.store.get(op['id'])['error'])
        with self.assertRaises(module.ConflictError):
            self.store.create('restart','xapp:one','test',{})

    def test_ambiguous_submission_blocks_new_mutation(self):
        op=self.store.create('restart','xapp:one','test',{})
        self.store.transition(op['id'],'VALIDATING')
        self.store.transition(op['id'],'EXECUTING')
        self.store.transition(op['id'],'FAILED',error='Outcome may be ambiguous; inspect Docker. RuntimeError')
        with self.assertRaises(module.ConflictError):
            self.store.create('restart','xapp:one','test',{})

    def test_invalid_transition_and_pagination(self):
        op=self.store.create('restart','xapp:one','test',{})
        with self.assertRaises(ValueError): self.store.transition(op['id'],'SUCCEEDED')
        with self.assertRaises(ValueError): self.store.list(limit=201)
        self.assertEqual(len(self.store.list(limit=1)),1)

    def test_concurrent_operations_are_serialized(self):
        barrier=Barrier(2)
        def create(index):
            barrier.wait()
            try:
                return self.store.create('restart',str(index),'test',{})['state']
            except module.ConflictError:
                return 'CONFLICT'
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=list(executor.map(create,(1,2)))
        self.assertCountEqual(results,['QUEUED','CONFLICT'])

    def test_retention_preserves_active_and_latest_terminal(self):
        for i in range(3):
            op=self.store.create('verify',str(i),'test',{})
            self.store.transition(op['id'],'FAILED')
        active=self.store.create('verify','active','test',{})
        self.assertEqual(self.store.retain_latest(1),2)
        self.assertEqual(len(self.store.list()),2)
        self.assertEqual(self.store.get(active['id'])['state'],'QUEUED')

if __name__=='__main__': unittest.main()
