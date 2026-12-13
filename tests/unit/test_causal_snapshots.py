import tempfile,unittest
from pathlib import Path
from data_pipeline.graphs.trace_relationships import build_index,_sha
from data_pipeline.graphs.causal_snapshots import iter_case_snapshots,materialize_case
try:
 import pyarrow as pa
 import pyarrow.parquet as pq
except ImportError:pa=pq=None

@unittest.skipIf(pa is None,'pyarrow not installed')
class CausalSnapshotTests(unittest.TestCase):
 def test_edges_wait_for_both_spans_and_candidates_independent(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);start=1700000000000000
   trace={'traceID':['t','t'],'spanID':['p','c'],'parentSpanID':['','p'],'serviceName':['a','b'],
          'startTimeMillis':[start//1000]*2,'startTime':[start,start], 'duration':[900000,500000],'statusCode':[None,0]}
   pq.write_table(pa.table(trace),p/'traces.parquet');build_index(p/'traces.parquet',p/'trace.sqlite',_sha(p/'traces.parquet'))
   metrics={'time':[1700000000,1700000001,1700000002],'a_cpu':[0.,1.,2.],'b_mem':[None,50.,60.]}
   pq.write_table(pa.table(metrics),p/'metrics.parquet')
   snapshots=list(iter_case_snapshots(p/'metrics.parquet',p/'trace.sqlite','case'))
   self.assertEqual(len(snapshots[0]['edges']),0);self.assertEqual(len(snapshots[1]['edges']),1)
   self.assertTrue(all(n['candidate'] for s in snapshots for n in s['nodes']))
   self.assertFalse(snapshots[0]['nodes'][1]['available'][1])
   self.assertFalse(snapshots[1]['nodes'][0]['available'][-1])
   result=materialize_case(p/'metrics.parquet',p/'trace.sqlite','case',p/'out',_sha(p/'metrics.parquet'),_sha(p/'traces.parquet'))
   self.assertEqual(result['snapshots'],3);self.assertFalse(result['train_ready'])
   with self.assertRaises(FileExistsError):materialize_case(p/'metrics.parquet',p/'trace.sqlite','case',p/'out',_sha(p/'metrics.parquet'),_sha(p/'traces.parquet'))
