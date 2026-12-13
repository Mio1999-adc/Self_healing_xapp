import io
import tarfile
import tempfile
import unittest
from pathlib import Path
from data_pipeline.synchronization.inventory import seal, sha256
from research_portable.release_archives import package, verify_archive


class RawReleaseTests(unittest.TestCase):
    def test_package_verify_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'src'; (root/'case1').mkdir(parents=True)
            (root/'case1'/'metrics').write_bytes(b'metrics')
            p=root/'case1'/'metrics'
            inventory=seal('test','revision',[{'path':'case1/metrics','source_id':'case1','acceptance':'ACCEPTED','size':p.stat().st_size,'sha256':sha256(p)}])
            out=Path(tmp)/'release'
            m=package(root,inventory,out,version='v1',source_commit='abc',provenance='test',license_name='MIT')
            entry=m['archives'][0]; dest=Path(tmp)/'dest'
            self.assertEqual(verify_archive(out/entry['name'],entry,dest)['verified_files'],1)
            verify_archive(out/entry['name'],entry,dest)
            (dest/'case1'/'metrics').write_text('conflict')
            with self.assertRaises(FileExistsError): verify_archive(out/entry['name'],entry,dest)

    def test_reject_symlink_and_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bad.tar.gz'
            with tarfile.open(p,'w:gz') as t:
                m=tarfile.TarInfo('../escape'); m.size=1; t.addfile(m,io.BytesIO(b'x'))
            entry={'size':p.stat().st_size,'sha256':sha256(p),'extracted_size':1,'files':[{'path':'safe','size':1,'sha256':'0'*64}]}
            with self.assertRaises(ValueError): verify_archive(p,entry,Path(tmp)/'dest')
            with tarfile.open(p,'w:gz') as t:
                m=tarfile.TarInfo('safe'); m.type=tarfile.SYMTYPE; m.linkname='outside'; t.addfile(m)
            entry.update(size=p.stat().st_size,sha256=sha256(p))
            with self.assertRaises(ValueError): verify_archive(p,entry,Path(tmp)/'dest')
