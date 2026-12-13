import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from research_portable.transfer import export, import_archive, MANIFEST

class TransferTests(unittest.TestCase):
    def test_roundtrip_and_reimport_preserve_existing(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); (p/'source').mkdir(); (p/'source'/'data.txt').write_text('real data')
            result=export(p/'source',['data.txt'],p/'bundle.zip','test')
            report=import_archive(p/'bundle.zip',p/'output',result['sha256'])
            self.assertEqual(report['verified_files'],1)
            self.assertEqual((p/'output'/'data.txt').read_text(),'real data')
            import_archive(p/'bundle.zip',p/'output',result['sha256'])
            (p/'output'/'data.txt').write_text('different')
            with self.assertRaises(FileExistsError): import_archive(p/'bundle.zip',p/'output')

    def test_reject_wrong_archive_digest(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); (p/'x').write_text('x'); export(p,['x'],p/'a.zip','test')
            with self.assertRaisesRegex(ValueError,'checksum'): import_archive(p/'a.zip',p/'out','0'*64)

    def test_reject_traversal_and_extra_entries(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); (p/'x').write_text('x'); export(p,['x'],p/'a.zip','test')
            with zipfile.ZipFile(p/'a.zip','a') as z: z.writestr('../escape','bad')
            with self.assertRaises(ValueError): import_archive(p/'a.zip',p/'out')
            self.assertFalse((p/'escape').exists())

    def test_reject_changed_content(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); manifest={'schema_version':'research-transfer-v1','files':[{'path':'x','size':3,'sha256':'0'*64}]}
            with zipfile.ZipFile(p/'a.zip','w') as z:
                z.writestr(MANIFEST,json.dumps(manifest)); z.writestr('x','bad')
            with self.assertRaisesRegex(ValueError,'checksum'): import_archive(p/'a.zip',p/'out')
            self.assertFalse((p/'out'/'x').exists())
if __name__ == '__main__': unittest.main()
