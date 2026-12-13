import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'platform/backend'))
from telemetry.session_store import SessionStore

class SessionStoreTests(unittest.TestCase):
    def test_record_finalize_and_verify(self):
        with tempfile.TemporaryDirectory() as directory:
            s=SessionStore(directory, minimum_free_bytes=0); m=s.create(1); sid=m['session_id']
            s.start(sid); s.append(sid,{'observed_at':'2026-01-01T00:00:00Z','value':1})
            result=s.finalize(sid)
            self.assertEqual(result['record_count'],1); self.assertEqual(result['state'],'COMPLETED')
            self.assertEqual(result['acceptance'],'NOT_ASSESSED')
            with self.assertRaises(ValueError): s.append(sid,{'observed_at':'later'})

    def test_restart_marks_recording_interrupted(self):
        with tempfile.TemporaryDirectory() as directory:
            s=SessionStore(directory, minimum_free_bytes=0); sid=s.create(5)['session_id'];s.start(sid)
            self.assertEqual(s.reconcile_interrupted(),[sid]); self.assertEqual(s._get(sid)['state'],'INTERRUPTED')

    def test_bad_identity_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            s=SessionStore(directory, minimum_free_bytes=0)
            with self.assertRaises(ValueError): s.start('../bad')
            with self.assertRaises(ValueError): s.create(0)
            sid=s.create(1)['session_id'];s.start(sid)
            with self.assertRaises(ValueError): s.append(sid,{'observed_at':'now','value':float('nan')})
if __name__ == '__main__': unittest.main()
