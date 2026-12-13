import tempfile,unittest
from pathlib import Path
from data_pipeline.graphs.trace_relationships import build_index,relations_between,_sha
try:
 import pyarrow as pa
 import pyarrow.parquet as pq
except ImportError:
 pa=pq=None

@unittest.skipIf(pa is None,'pyarrow not installed')
class TraceTests(unittest.TestCase):
 def test_completion_cutoff_and_checksum(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d);source=path/'trace.parquet';index=path/'out.sqlite';start=1700000000000000
   data={'traceID':['t','t'],'spanID':['p','c'],'parentSpanID':['','p'],'serviceName':['front','backend'],
         'startTimeMillis':[start//1000,(start+100)//1000],'startTime':[start,start+100],
         'duration':[300,100],'statusCode':[None,1]}
   pq.write_table(pa.table(data),source)
   with self.assertRaisesRegex(ValueError,'checksum'):build_index(source,index,'0'*64)
   report=build_index(source,index,_sha(source));self.assertEqual(report['cross_service_links'],1);self.assertEqual(report['spans_without_status'],1)
   self.assertEqual(relations_between(index,start,start+300),[])
   edges=relations_between(index,start,start+301);self.assertEqual(edges[0]['source'],'front');self.assertEqual(edges[0]['completed_error_count'],1)
 def test_duplicate_spans_fail_closed(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);f=p/'t.parquet';start=1700000000000000
   row={'traceID':['t','t'],'spanID':['x','x'],'parentSpanID':['',''],'serviceName':['a','b'],'startTimeMillis':[start//1000]*2,'startTime':[start]*2,'duration':[1,1],'statusCode':[0,0]}
   pq.write_table(pa.table(row),f)
   with self.assertRaisesRegex(ValueError,'Duplicate'):build_index(f,p/'out.sqlite',_sha(f))
   self.assertFalse((p/'out.sqlite').exists())
if __name__=='__main__':unittest.main()
