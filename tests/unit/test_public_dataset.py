import hashlib
import tempfile
import unittest
from pathlib import Path
from data_pipeline.dataset_downloader import CASE, acquire, case_files
from data_pipeline.label_mapper import map_rcaeval_fault


class DatasetTests(unittest.TestCase):
    def test_case_path_allowlist(self):
        self.assertTrue(CASE.fullmatch('re2ob_checkoutservice_cpu_1'))
        self.assertTrue(CASE.fullmatch('re2tt_ts-auth-service_cpu_1'))
        with self.assertRaises(ValueError): case_files('../../etc/passwd')
        with self.assertRaises(ValueError): acquire({'path':'../escape','size':1,'oid':'x'}, '/tmp')
    def test_reuse_requires_official_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            data=b'1234567890'; path=Path(d)/'re2ob_checkoutservice_cpu_1'/'inject_time.txt'
            path.parent.mkdir();path.write_bytes(data)
            digest=hashlib.sha1(b'blob 10\0'+data).hexdigest()
            entry={'path':'re2ob_checkoutservice_cpu_1/inject_time.txt','size':10,'oid':digest}
            self.assertTrue(acquire(entry,d)['verified'])
            path.write_bytes(b'xxxxxxxxxx')
            with self.assertRaises(ValueError): acquire(entry,d)
            self.assertEqual(path.read_bytes(),b'xxxxxxxxxx')
    def test_labels_preserve_uncertainty(self):
        self.assertEqual(map_rcaeval_fault('mem')['compatibility'],'conditional')
        self.assertIsNone(map_rcaeval_fault('socket')['mapped'])
        self.assertEqual(map_rcaeval_fault('f1')['compatibility'],'unsupported')
