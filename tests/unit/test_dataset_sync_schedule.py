import importlib.util
from pathlib import Path
import unittest
path=Path(__file__).resolve().parents[2]/'scripts'/'schedule-dataset-sync.py'
spec=importlib.util.spec_from_file_location('schedule_dataset_sync',path)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class ResourceGuardTests(unittest.TestCase):
 def test_server_reserve_includes_transfer(self):
  gib=1024**3
  self.assertEqual(m.remote_space_required(1000*gib,51*gib,2*gib),(False,50*gib))
  self.assertEqual(m.remote_space_required(1000*gib,52*gib,2*gib),(True,50*gib))
 def test_desktop_guard_stops_memory_io_and_swap(self):
  def sample():return {'memory_available_bytes':4*1024**3,'disk_free_bytes':10*1024**3,'pressure':{'memory':{'full':{'avg10':0}},'io':{'full':{'avg10':0}}},'monotonic':10,'oom_kills_since_boot':0,'swap_out_pages':0,'page_size':4096}
  s=sample();self.assertIsNone(m.safety_reason(s))
  s['pressure']['memory']['full']['avg10']=1;self.assertIn('memory pressure',m.safety_reason(s))
  s=sample();s['pressure']['io']['full']['avg10']=10;self.assertIn('I/O pressure',m.safety_reason(s))
  old=sample();s=sample();s['monotonic']=11;s['swap_out_pages']=300;self.assertIn('swap-out',m.safety_reason(s,old))
if __name__=='__main__':unittest.main()
