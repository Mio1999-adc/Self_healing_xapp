import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('dependencies',Path(__file__).resolve().parents[2]/'platform/backend/registry/dependencies.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class DependencyRegistryTests(unittest.TestCase):
    def test_edges_are_configured_not_claimed_as_observed(self):
        edges=module.configured_dependencies()
        self.assertEqual(len(edges),8)
        self.assertTrue(all(e['observed'] is None and e['availability']=='UNKNOWN' for e in edges))
        self.assertTrue(all(e['direction']=='provider_to_consumer' for e in edges))
        self.assertEqual(len({(e['source'],e['target'],e['relation']) for e in edges}),len(edges))

if __name__=='__main__':unittest.main()
