import unittest
from unittest.mock import Mock

try:
    from orchestration.swarm_manager import SwarmManager
except ImportError:
    SwarmManager = None


@unittest.skipIf(SwarmManager is None, 'Docker SDK is not installed')
class SwarmManagerSafetyTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.service = self.client.services.get.return_value
        self.service.attrs = {'Spec': {'Labels': {'com.docker.stack.namespace': 'ricresearch'}}}
        self.manager = SwarmManager(client=self.client)

    def test_log_tail_is_bounded_before_docker_access(self):
        for tail in (0, -1, 1001, 'all', True, 1.5):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                self.manager.get_service_logs('service', tail=tail)
        self.client.services.get.assert_not_called()

    def test_logs_are_restricted_to_project(self):
        self.service.attrs['Spec']['Labels']['com.docker.stack.namespace'] = 'unrelated'
        with self.assertRaises(ValueError):
            self.manager.get_service_logs('other', tail=10)
        self.service.logs.assert_not_called()

    def test_valid_logs_pass_restricted_tail(self):
        self.manager.get_service_logs('service', tail=42)
        self.service.logs.assert_called_once_with(stdout=True, stderr=True, tail=42)


if __name__ == '__main__':
    unittest.main()
