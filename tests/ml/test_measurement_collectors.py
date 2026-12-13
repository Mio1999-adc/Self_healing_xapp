import json
import tempfile
import unittest
from pathlib import Path
import torch
from evaluation.collectors import MeasurementStore,PredictionCollector,TrainingCollector,annotation_record
from evaluation.collectors import collect_calibration,FaultEventAdapter,RecoveryEventAdapter,ServiceQualityAdapter
from research_ml import create_model
from research_ml.interactive import pilot_fixture,train_proposed,train_sage
from research_ml.readiness import REQUIRED_CHECKS
from data_pipeline.synchronization.inventory import sha256


class Collectors(unittest.TestCase):
 def test_actual_predictions(self):
  with tempfile.TemporaryDirectory() as d:
   store=MeasurementStore(d,'exp','run',{'fixture':True})
   rule=create_model('B1',thresholds={'cpu':1},consecutive=1)
   outputs={'ric_rule':rule.diagnose({'timestamp':1,'components':{'a':{'cpu':2}},'candidates':['a']})}
   micro=create_model('B2',birch_threshold=.03)
   outputs['microrca']=micro.diagnose({'invocations':[{'source':'a','destination':'b','latency':[1,1,1,1,9,9,9,9]}],'candidates':['a','b']})
   baro=create_model('B3',metric_names=['cpu'],component_for_metric={'cpu':'a'},min_history=4)
   baro.replay([(i,{'cpu':float(i)}) for i in range(8)]);outputs['baro']=baro.diagnose(4)
   sage=create_model('B6',feature_dims={'a':1},parents={'a':[]},output_service='a',hidden_dim=4,latent_dim=2)
   f={'a':torch.tensor([[1.]])};outputs['sage']=sage.diagnose(f,{'a':torch.zeros_like(f['a'])},['a'])
   for method,out in outputs.items():
    saved=PredictionCollector(store,method).record(out,{'case_id':method})[0]
    self.assertEqual(saved['outputs']['ranked_candidates'],out.ranked_candidates)
   model=create_model('proposed',feature_dims={'xapp':2},hidden_dim=4,graph_depth=1)
   result=PredictionCollector(store,'proposed').record(model(pilot_fixture()[0][0]),{0:{'case_id':'g0'},1:{'case_id':'g1'}})
   self.assertEqual(len(result),2);self.assertEqual(result[0]['outputs']['nodes'][0]['logical_id'],'a')
   annotation_record(store,{'case_id':'g0'},{'anomaly':1},'fixture')
   self.assertEqual(len(list(store.records('prediction'))),6)
   self.assertNotIn('annotation',result[0])
   self.assertEqual(store.finalize()['files']['prediction.jsonl']['records'],6)
 def test_resume_and_adapters(self):
  with tempfile.TemporaryDirectory() as d:
   s=MeasurementStore(d,'e','r',{'seed':1})
   f=FaultEventAdapter(s).record({'time':1},'request','episode','fixture')
   self.assertFalse(s.append(f))
   RecoveryEventAdapter(s).record({'status':'running'},'infrastructure_restored','episode','fixture')
   ServiceQualityAdapter(s).record({'counter':0},'kpm','fixture')
   collect_calibration(s,'ric_rule',lambda:1,reference_partition='validation')
   with self.assertRaises(ValueError):collect_calibration(s,'ric_rule',lambda:1,reference_partition='test')
   s=MeasurementStore(d,'e','r',{'seed':1},resume=True)
   self.assertEqual(len(list(s.records('fault_event'))),1)
   p=s.path/'fault_event.jsonl'
   with p.open('ab') as stream:stream.write(b'{"partial":')
   with self.assertRaises(ValueError):list(s.records('fault_event'))
   self.assertTrue(p.read_bytes().endswith(b'{"partial":'))
 def test_existing_source_records(self):
  import sys
  sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'platform'/'backend'))
  from operations.store import OperationStore
  from telemetry.session_store import SessionStore
  with tempfile.TemporaryDirectory() as d:
   store=MeasurementStore(d,'exp','run',{'fixture':True})
   operations=OperationStore(Path(d)/'operations.sqlite')
   operation=operations.create('replace','xapp:test:1','fixture',{})
   adapted=RecoveryEventAdapter(store).operation_store_record(operation,'ep1')
   self.assertEqual(adapted['payload']['source_record']['operation_id'],operation['id'])
   sessions=SessionStore(Path(d)/'sessions',minimum_free_bytes=0);session=sessions.create(10);sessions.start(session['session_id'])
   sessions.append(session['session_id'],{'observed_at':'2026-01-01T00:00:00+00:00','fixture':True})
   source=json.loads((Path(d)/'sessions'/session['session_id']/'observations.jsonl').read_text())
   observation=ServiceQualityAdapter(store).telemetry_session_observation(source)
   self.assertEqual(observation['payload']['source_record'],source)
 def test_training_hooks(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)/'release';root.mkdir();checks={}
   for name in REQUIRED_CHECKS:
    p=root/(name+'.json');p.write_text('{"synthetic_fixture":true}');checks[name]={'status':'PASS','path':p.name,'sha256':sha256(p)}
   manifest={'status':'ACCEPTED','release_id':'synthetic','supported_tasks':{'anomaly':'PASS'},'checks':checks,'partitions':{s:[s] for s in ('train','validation','test')}}
   (root/'manifest.json').write_text(json.dumps(manifest))
   store=MeasurementStore(d,'exp','run',{'synthetic':True})
   model=create_model('proposed',feature_dims={'xapp':2},hidden_dim=4,graph_depth=1);opt=torch.optim.Adam(model.parameters(),lr=.001)
   train_proposed(model,opt,pilot_fixture(),pilot_fixture(),root,['anomaly'],collector=TrainingCollector(store,'proposed'))
   sage=create_model('B6',feature_dims={'a':1},parents={'a':[]},output_service='a',hidden_dim=4,latent_dim=2)
   opt=torch.optim.Adam(sage.parameters(),lr=.001);batch=[({'a':torch.tensor([[1.]])},{'a':torch.tensor([[.2]])})]
   train_sage(sage,opt,batch,batch,root,['anomaly'],collector=TrainingCollector(store,'sage'))
   events=list(store.records('training'));self.assertEqual(len(events),6)
   self.assertEqual([x['payload']['optimizer_steps'] for x in events if x['payload']['event']=='epoch'],[1,1])
