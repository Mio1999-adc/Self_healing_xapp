import unittest
from unittest.mock import patch
import torch
from research_ml.engine import fit
from research_ml.losses import multitask_loss
from research_ml.temporal_relational import TemporalRelationalModel
from test_temporal_relational import snapshot, labels

class TrainingValidationTests(unittest.TestCase):
    def test_validation_and_restored_best(self):
        torch.manual_seed(7)
        model=TemporalRelationalModel({'xapp':2,'container':1},hidden_dim=4,graph_depth=0)
        optimizer=torch.optim.Adam(model.parameters(),lr=.001)
        samples=[([snapshot()],labels())]
        # A mock acceptance only for this synthetic engineering fixture.
        with patch('research_ml.engine.validate_release',return_value={'release_id':'synthetic'}):
            with patch('research_ml.engine.evaluate',side_effect=[{'mean_loss':1.,'batches':1},{'mean_loss':2.,'batches':1}]):
                result=fit(model,optimizer,samples,'unused',['anomaly'],epochs=4,validation_batches=samples,patience=1)
        self.assertEqual(len(result['history']),2)
        self.assertTrue(result['early_stopped'])
        self.assertEqual(result['best_validation_loss'],1.)

    def test_explicit_root_supervision(self):
        model=TemporalRelationalModel({'xapp':2,'container':1},hidden_dim=4,graph_depth=0)
        out=model([snapshot()]); lab=labels()
        result=multitask_loss(out,lab,rca_graph_status={0:'root',1:'root'})
        self.assertEqual(result['rca_graphs'],2)
        lab['xapp']['rca_target'][0]=False
        with self.assertRaisesRegex(ValueError,'exactly one'):
            multitask_loss(out,lab,rca_graph_status={0:'root',1:'root'})
        with self.assertRaisesRegex(ValueError,'conflicts'):
            multitask_loss(out,labels(),rca_graph_status={0:'normal'})
        out['xapp']['candidate_mask'][0]=False
        with self.assertRaisesRegex(ValueError,'absent'):
            multitask_loss(out,labels(),rca_graph_status={0:'root'})

class FullSyntheticPipeline(unittest.TestCase):
    def test_pyg_optimizer_validation_and_checkpoint(self):
        import tempfile
        from pathlib import Path
        from torch_geometric.data import HeteroData
        from data_pipeline.graphs.pyg_snapshots import temporal_batch
        from research_ml.pyg_adapter import temporal_batch_from_pyg
        from research_ml.engine import training_step, evaluate, save_checkpoint, load_checkpoint
        from research_ml.metrics import anomaly_metrics
        def snapshot_data(case,t):
            d=HeteroData();d.case_id=case;d.timestamp=t
            d['xapp'].x=torch.tensor([[float(t), 0.],[0.,1.]])
            d['xapp'].feature_mask=torch.tensor([[True,False],[True,True]])
            d['xapp'].active=torch.ones(2,dtype=torch.bool)
            d['xapp'].candidate_mask=torch.ones(2,dtype=torch.bool)
            d['xapp'].logical_id=['a','b']
            d['xapp','communication','xapp'].edge_index=torch.tensor([[0],[1]])
            return d
        pyg=temporal_batch([[snapshot_data('one',1),snapshot_data('one',2)],
                            [snapshot_data('two',1),snapshot_data('two',2)]])
        seq=temporal_batch_from_pyg(pyg)
        labs={'xapp':{'anomaly':torch.tensor([1.,0.,0.,1.]),'anomaly_mask':torch.ones(4,dtype=torch.bool),
                      'rca_target':torch.tensor([True,False,False,True])}}
        torch.manual_seed(3);m=TemporalRelationalModel({'xapp':2},hidden_dim=4,graph_depth=1)
        opt=torch.optim.Adam(m.parameters(),lr=.001)
        result=training_step(m,opt,seq,labs);self.assertTrue(result['anomaly_supported'])
        self.assertEqual(result['rca_graphs'],2)
        self.assertTrue(torch.isfinite(torch.tensor(evaluate(m,[(seq,labs)])['mean_loss'])))
        m.eval()
        with torch.no_grad(): expected=m(seq)['xapp']['anomaly_logits']
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'checkpoint.pt';save_checkpoint(path,m,opt,{'manifest_sha256':'a'*64,'model_config':{'hidden_dim':4}})
            other=TemporalRelationalModel({'xapp':2},hidden_dim=4,graph_depth=1);opt2=torch.optim.Adam(other.parameters(),lr=.001)
            load_checkpoint(path,other,opt2,'a'*64);other.eval()
            with torch.no_grad(): actual=other(seq)['xapp']['anomaly_logits']
            self.assertTrue(torch.allclose(expected,actual))
            metrics=anomaly_metrics([{'score':float(torch.sigmoid(x)),'label':int(y)} for x,y in zip(actual,labs['xapp']['anomaly'])])
            self.assertEqual(metrics['support'],4)
