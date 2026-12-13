import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from data_pipeline.synchronization.inventory import seal
from data_pipeline.synchronization.local import plan,synchronize

class SyncTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.src=self.root/'src'; self.dst=self.root/'dst'; self.src.mkdir(); (self.src/'case').mkdir(); (self.src/'case'/'x').write_bytes(b'abcdefgh')
  self.item={'path':'case/x','size':8,'sha256':hashlib.sha256(b'abcdefgh').hexdigest(),'source_id':'case','acceptance':'ACCEPTED'}
  self.inv=seal('test','1',[self.item])
 def run_sync(self): return synchronize(self.inv,self.src,self.dst,self.root/'history.jsonl',minimum_free_bytes=0)
 def test_initial_and_incremental(self):
  self.assertEqual(plan(self.inv,self.dst)['missing'],['case/x']);self.assertEqual(self.run_sync()['transferred'],['case/x'])
  self.assertEqual(self.run_sync()['transferred'],[]);self.assertEqual(len((self.root/'history.jsonl').read_text().splitlines()),2)
 def test_conflict_is_preserved(self):
  (self.dst/'case').mkdir(parents=True);(self.dst/'case'/'x').write_text('other')
  with self.assertRaises(FileExistsError): self.run_sync()
  self.assertEqual((self.dst/'case'/'x').read_text(),'other')
 def test_manifest_tampering_and_corrupt_source(self):
  bad=dict(self.inv);bad['dataset']='other'
  with self.assertRaises(ValueError): plan(bad,self.dst)
  (self.src/'case'/'x').write_bytes(b'badbytes')
  with self.assertRaisesRegex(ValueError,'checksum'): self.run_sync()
 def test_resume_partial_and_reject_corrupt_partial(self):
  partial=self.dst/'.dataset-sync-partials';partial.mkdir(parents=True)
  key=hashlib.sha256((self.inv['inventory_sha256']+'\0case/x').encode()).hexdigest()+'.part';p=partial/key
  p.write_bytes(b'abc'); self.run_sync(); self.assertEqual((self.dst/'case'/'x').read_bytes(),b'abcdefgh')
  (self.dst/'case'/'x').unlink();p.write_bytes(b'BAD')
  with self.assertRaisesRegex(ValueError,'Partial file conflicts'):self.run_sync()
  self.assertEqual(p.read_bytes(),b'BAD')
 def test_reject_symlink_destination(self):
  self.dst.mkdir();(self.dst/'case').symlink_to(self.src/'case',target_is_directory=True)
  with self.assertRaises(ValueError):self.run_sync()

class EpisodeInventoryTests(unittest.TestCase):
 def test_reject_unaccepted_and_missing_episode(self):
  from data_pipeline.synchronization.inventory import accepted_episode_inventory
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); manifest=root/'episode.json';manifest.write_text(json.dumps({'episode_id':'e1','state':'RECORDING','acceptance_status':'ACCEPTED','files':[]}))
   with self.assertRaises(ValueError):accepted_episode_inventory(root,[manifest],'1')
   manifest.write_text(json.dumps({'episode_id':'e1','state':'FINALIZED','acceptance_status':'REJECTED','files':[]}))
   with self.assertRaises(ValueError):accepted_episode_inventory(root,[manifest],'1')
