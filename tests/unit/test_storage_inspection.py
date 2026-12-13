import tempfile,unittest
from pathlib import Path
from research_portable.storage import inspect_storage
class StorageInspectionTests(unittest.TestCase):
 def test_only_named_dirs_and_no_symlink_traversal(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'raw').mkdir();(p/'raw'/'x').write_bytes(b'123');(p/'secret').mkdir();(p/'secret'/'private').write_bytes(b'not scanned');(p/'graphs').symlink_to(p/'secret',target_is_directory=True)
   result=inspect_storage(p,max_entries=100)['roots'][0]['research_directories']
   self.assertEqual(result['raw']['bytes'],3);self.assertIn('error',result['graphs']);self.assertNotIn('secret',result)
