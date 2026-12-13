import unittest
from unittest.mock import Mock
from orchestration.recovery import restore_after_failed_recovery


class RecoveryFallbackTests(unittest.TestCase):
    def test_restores_only_resources_changed_from_running(self):
        manager=Mock();manager.inspect_service.return_value={'Spec':{'Mode':{'Replicated':{'Replicas':0}}}}
        ran=Mock();ran.status.return_value=None
        self.assertEqual(restore_after_failed_recovery(manager,ran,e2term_update_attempted=True,ran_was_running=True),[])
        manager.scale_service.assert_called_once_with('ricresearch_e2term',1)
        ran.start.assert_called_once()
    def test_does_not_start_unaffected_or_already_running(self):
        manager=Mock();manager.inspect_service.return_value={'Spec':{'Mode':{'Replicated':{'Replicas':1}}}}
        ran=Mock();ran.status.return_value={'pid':1}
        restore_after_failed_recovery(manager,ran,e2term_update_attempted=True,ran_was_running=True)
        manager.scale_service.assert_not_called();ran.start.assert_not_called()
    def test_records_failure_and_still_restores_ran(self):
        manager=Mock();manager.inspect_service.side_effect=RuntimeError('sensitive detail')
        ran=Mock();ran.status.return_value=None
        errors=restore_after_failed_recovery(manager,ran,e2term_update_attempted=True,ran_was_running=True)
        self.assertEqual(errors,['E2Term replica restore: RuntimeError'])
        ran.start.assert_called_once()
