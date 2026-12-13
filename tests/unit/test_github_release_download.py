import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from research_portable.github_release import download

class Response(io.BytesIO):
    def __init__(self, data, status=200, headers=None):
        super().__init__(data); self.status=status; self.headers=headers or {}

class DownloadTests(unittest.TestCase):
    def test_resume_and_existing_conflict(self):
        data=b'abcdefgh'; digest=hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'archive'; dest.with_name('archive.partial').write_bytes(data[:3])
            with patch('research_portable.github_release._open', return_value=Response(data[3:],206,{'Content-Range':'bytes 3-7/8'})) as op:
                self.assertEqual(download({'url':'https://api.github.com/test'},dest,len(data),digest),dest)
                self.assertEqual(op.call_args.args[2]['Range'],'bytes=3-')
            self.assertEqual(dest.read_bytes(),data)
            dest.write_bytes(b'different')
            with self.assertRaises(FileExistsError): download({'url':'x'},dest,len(data),digest)

    def test_bad_checksum_is_not_finalized(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'archive'
            with patch('research_portable.github_release._open', return_value=Response(b'bad')):
                with self.assertRaises(ValueError): download({'url':'x'},dest,3,'0'*64)
            self.assertFalse(dest.exists())
