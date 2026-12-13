import subprocess,tempfile,unittest
from pathlib import Path
from research_portable.repository import clone,status,update,checkout

def git(path,*args):
 return subprocess.run(['git',*args],cwd=path,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True).stdout.strip()

class RepositoryTests(unittest.TestCase):
 def test_clone_update_checkout_and_reject_dirty(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); origin=root/'origin';origin.mkdir();git(origin,'init','-b','main');git(origin,'config','user.email','tester@example.invalid');git(origin,'config','user.name','Test')
   (origin/'a').write_text('one');git(origin,'add','a');git(origin,'commit','-m','one'); first=git(origin,'rev-parse','HEAD')
   target=root/'clone'; self.assertEqual(clone(str(origin),target,github_only=False)['commit'],first)
   (origin/'a').write_text('two');git(origin,'commit','-am','two');second=git(origin,'rev-parse','HEAD')
   self.assertEqual(update(target)['commit'],second)
   (target/'unsaved').write_text('preserve')
   with self.assertRaises(RuntimeError): checkout(target,first)
   self.assertEqual((target/'unsaved').read_text(),'preserve');(target/'unsaved').unlink()
   self.assertEqual(checkout(target,first)['commit'],first)
 def test_reject_credentials(self):
  with self.assertRaises(ValueError): clone('https://user:secret@github.com/org/repo','unused')
