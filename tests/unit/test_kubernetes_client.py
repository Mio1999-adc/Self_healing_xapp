import importlib.util
import pathlib
import unittest
from unittest.mock import Mock

path = pathlib.Path(__file__).resolve().parents[2] / 'platform/backend/orchestration/kubernetes_client.py'
spec = importlib.util.spec_from_file_location('research_k8s_client', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.core, self.apps = Mock(), Mock()
        self.backend = module.KubernetesBackend({('ric-xapps', 'monitor')}, self.core, self.apps)

    def test_reads_namespaced_pods(self):
        self.backend.list_pods('ric-xapps')
        self.core.list_namespaced_pod.assert_called_once_with('ric-xapps')

    def test_rejects_unlisted_workload_and_invalid_replica_count(self):
        with self.assertRaises(PermissionError):
            self.backend.scale_deployment('default', 'other', 1)
        with self.assertRaises(ValueError):
            self.backend.scale_deployment('ric-xapps', 'monitor', 4)
        self.apps.patch_namespaced_deployment_scale.assert_not_called()

    def test_approved_scale(self):
        self.backend.scale_deployment('ric-xapps', 'monitor', 1)
        self.apps.patch_namespaced_deployment_scale.assert_called_once()

    def test_unowned_pod_rejected(self):
        self.core.read_namespaced_pod.return_value.metadata.owner_references = []
        with self.assertRaises(ValueError):
            self.backend.replace_owned_pod('ric-xapps', 'monitor', 'pod')
        self.core.delete_namespaced_pod.assert_not_called()

    def test_resource_update_rejects_unbounded_and_unknown_workloads(self):
        with self.assertRaises(PermissionError):
            self.backend.update_container_resources('other', 'monitor', 'app', {'cpu':'100m', 'memory':'64Mi'}, {'cpu':'200m', 'memory':'128Mi'})
        with self.assertRaises(ValueError):
            self.backend.update_container_resources('ric-xapps', 'monitor', 'app', {'cpu':'100m', 'memory':'64Mi'}, {'cpu':'9000m', 'memory':'128Mi'})
        self.apps.patch_namespaced_deployment.assert_not_called()

if __name__ == '__main__':
    unittest.main()
