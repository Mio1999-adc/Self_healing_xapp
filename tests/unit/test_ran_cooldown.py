import tempfile
import types
import unittest
from unittest.mock import patch
from ran_manager.process_manager import RanManager

class RanCooldownTests(unittest.TestCase):
    def test_manager_waits_for_recorded_protocol_interval(self):
        with tempfile.TemporaryDirectory() as root:
            manager=RanManager(root)
            manager.pidfile.parent.mkdir(parents=True)
            manager.disconnect_file.write_text('70')
            with patch.object(manager,'status',side_effect=[None,{'pid':42,'pgid':42}]), \
                 patch('ran_manager.process_manager.time.time',return_value=100), \
                 patch('ran_manager.process_manager.time.sleep') as sleep, \
                 patch('ran_manager.process_manager.subprocess.run',return_value=types.SimpleNamespace(returncode=1)), \
                 patch('ran_manager.process_manager.subprocess.Popen',return_value=types.SimpleNamespace(pid=42)):
                self.assertEqual(manager.start()['pid'],42)
                sleep.assert_called_once_with(30.0)

    def test_start_waits_for_process_identity_after_exec_race(self):
        with tempfile.TemporaryDirectory() as root:
            manager = RanManager(root)
            process = types.SimpleNamespace(pid=42, poll=lambda: None)
            with patch.object(manager, 'status', side_effect=[None, None, {'pid': 42, 'pgid': 42}]), \
                 patch('ran_manager.process_manager.time.sleep') as sleep, \
                 patch('ran_manager.process_manager.subprocess.run', return_value=types.SimpleNamespace(returncode=1)), \
                 patch('ran_manager.process_manager.subprocess.Popen', return_value=process):
                self.assertEqual(manager.start()['pid'], 42)
                sleep.assert_called_once_with(.05)
