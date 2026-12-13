import unittest
from pathlib import Path
import torch
from data_pipeline.graphs.pyg_snapshots import SnapshotStore,temporal_batch
from research_ml.pyg_adapter import temporal_batch_from_pyg
from research_ml.temporal_relational import TemporalRelationalModel

class ActualPreviewIntegration(unittest.TestCase):
 def test_actual_data_batch_and_model(self):
  root=Path(__file__).resolve().parents[2];base=root/'results/dataset-acquisition/causal-snapshots/re2ob_checkoutservice_cpu_1'
  if not Path(str(base)+'.index.json').is_file():self.skipTest('Actual public snapshot artifact unavailable')
  store=SnapshotStore(str(base)+'.jsonl',str(base)+'.index.json',cache_size=2)
  batch=temporal_batch([[store[0],store[1]],[store[10],store[11]]]);sequence=temporal_batch_from_pyg(batch)
  model=TemporalRelationalModel({'xapp':6},hidden_dim=8);model.eval()
  with torch.no_grad():out=model(sequence)['xapp']
  self.assertTrue(torch.isfinite(out['anomaly_logits']).all())
  for graph in (0,1):
   self.assertTrue(torch.allclose(out['rca_probability'][out['batch']==graph].sum(),torch.tensor(1.0),atol=1e-6))
if __name__=='__main__':unittest.main()
