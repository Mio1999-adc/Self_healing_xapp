import json,tempfile,unittest
from pathlib import Path
import torch
from data_pipeline.synchronization.inventory import sha256
from research_ml import create_model
from research_ml.engine import save_checkpoint
from research_ml.interactive import pilot_fixture,load_partition,train_proposed,export_cpu,select_threshold,validate_result_records,benchmark_inference
from research_ml.readiness import REQUIRED_CHECKS

class InteractiveTests(unittest.TestCase):
 def test_fixture_gate_training_and_export(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);checks={}
   for name in REQUIRED_CHECKS:
    path=root/(name+'.json');path.write_text('{"synthetic_fixture":true}')
    checks[name]={'status':'PASS','path':path.name,'sha256':sha256(path)}
   entries=[];batch=pilot_fixture()[0]
   for split in ('train','validation','test'):
    p=root/(split+'.pt');torch.save(batch,p);entries.append({'path':p.name,'sha256':sha256(p),'source_group':split,'split':split,'kind':'gnn'})
   manifest={'status':'ACCEPTED','release_id':'synthetic-test-only','supported_tasks':{'anomaly':'PASS'},'checks':checks,'partitions':{s:[s] for s in ('train','validation','test')},'interactive_batches':entries}
   (root/'manifest.json').write_text(json.dumps(manifest));identity,train=load_partition(root,['anomaly'],'train');_,val=load_partition(root,['anomaly'],'validation')
   model=create_model('proposed',feature_dims={'xapp':2},hidden_dim=4,graph_depth=1);opt=torch.optim.Adam(model.parameters(),lr=.001)
   r=train_proposed(model,opt,train,val,root,['anomaly'],epochs=1);self.assertEqual(len(r['history']),1)
   chk=root/'checkpoint.pt';config={'feature_dims':{'xapp':2},'hidden_dim':4,'graph_depth':1};save_checkpoint(chk,model,opt,{'manifest_sha256':identity['manifest_sha256'],'model_config':config})
   artifacts={k:{'synthetic':True} for k in ('feature_schema','graph_schema','label_mapping','normalization','window_settings','candidate_rules','thresholds')};artifacts['code_commit']='synthetic-only'
   self.assertTrue(Path(export_cpu(chk,root/'model.pt',root,['anomaly'],artifacts)['path']).exists())
   self.assertGreater(benchmark_inference(model,train[0][0],repeats=1,warmup=0)['parameters'],0)
   data={'manifest_sha256':identity['manifest_sha256'],'split':'test','anomaly':[{'source_group':'train','label':1,'score':.8}]}
   with self.assertRaises(ValueError):validate_result_records(root,identity,data,'test')
   with self.assertRaises(ValueError):load_partition(root,['failure'],'train')
 def test_validation_threshold(self):
  self.assertEqual(select_threshold([{'label':1,'score':.9},{'label':0,'score':.4}],[.3,.5,.95]),.5)
 def test_notebook_import_cells_and_synthetic_pilot(self):
  names=('model_inspection','training_pilot','proposed_gnn_training','sage_training','baseline_diagnosis','model_evaluation','ablation_studies','runtime_benchmarking','result_visualization','model_export')
  base=Path(__file__).resolve().parents[2]
  with tempfile.TemporaryDirectory() as d:
   for name in names:
    namespace={}
    notebook=json.loads((base/'notebooks'/(name+'.ipynb')).read_text())
    for cell in notebook['cells']:
     if cell['cell_type']!='code':continue
     code=''.join(cell['source']);exec(compile(code,name,'exec'),namespace)
     if 'RUN = False' in code and name=='training_pilot':namespace.update(RUN=True,OUTPUT=Path(d))
    if name=='training_pilot':self.assertEqual(namespace['result']['data'],'synthetic engineering fixture')
