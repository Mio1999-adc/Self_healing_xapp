# Core offline diagnosis models

The active research baseline selection is defined in [core-baselines.md](core-baselines.md). The additional models below are retained as legacy components for compatibility and ablations.

Importing `research_ml` does not start training or require a running RIC.
The models consume observations, never ground-truth labels as inputs. They are
engineering implementations; synthetic tests do not establish scientific validity.

| ID | Mechanism | Tasks |
|---|---|---|
| proposed | type encoders, identity-aligned GRU, weighted directed relation aggregation on the last snapshot | anomaly, failure, RCA |
| threshold | one fitted or validation-calibrated scalar threshold | anomaly |
| xgboost | XGBoost classifier on caller-supplied tabular features | anomaly or failure; RCA unsupported |
| gru, lstm | independent-node recurrent sequences, no graph messaging | anomaly, failure, RCA |
| gcn, graphsage, gat | PyG GCNConv, SAGEConv, GATConv on the latest snapshot | anomaly, failure, RCA |
| rgcn, hgt | PyG RGCNConv or HGTConv on the latest snapshot | anomaly, failure, RCA |
| gru_gcn, gru_rgcn | identity-aligned GRU followed by unweighted PyG graph convolution | anomaly, failure, RCA |

Graph baselines are controlled adaptations, not paper reproductions. Homogeneous
models flatten node types after type-specific projection and retain directed
edges; GCN, GraphSAGE and GAT discard relation identity. R-GCN preserves the
three relation families; HGT uses source and destination types plus relation.
GAT uses `GATConv`; HGT uses `HGTConv`. The temporal graph baselines do not use
performance-aware weights. R-GCN's standard operator is distinct from the
proposed weighted per-relation mean. The latest snapshot is the prediction
cutoff; the caller must ensure all inputs existed at that time.

## Snapshot contract

A sequence is an ordered nonempty list of dictionaries with `nodes` and
`edges`. `nodes[type]` contains `x` (float `[N,F]`), `feature_mask` (bool
`[N,F]`), `active` (bool `[N]`), `ids` (unique strings within graph and type),
`batch` (integer `[N]`) and optional `candidate_mask` (bool `[N]`). Containers
also require `runtime_ids` (nonempty strings). `edges[(source,relation,dest)]`
contains `edge_index` (integer `[2,E]`); `weight` and `weight_mask` (each `[E]`)
are optional. Cross-graph edges are rejected. Relations are `dependency`,
`communication`, and `resource`. Allowed types are `xapp`, `container`,
`ric_service`, and `resource`. Dimensions and actual units are dataset-defined;
missing features must have a false mask. The PyG adapter can convert HeteroData
snapshots to this contract. Nodes and edges may be absent; container runtime
identity prevents state inheritance across replacement. Multiple graphs are
identified by their batch numbers, which must remain stable across snapshots.

Neural output is keyed by node type and contains anomaly logits `[N]`, failure
logits `[N,C]`, RCA logits `[N]`, `batch`, `candidate_mask` and candidate-only
per-graph normalized `rca_probability`. Proposed and graph models also return
representations. Labels and supervision masks are separate dictionaries; see
`research_ml.losses.multitask_loss` and `docs/offline-research-implementation.md`
for explicit graph-level RCA status. Some heads can be disabled in the proposed
model via `enabled_heads`.

```python
from research_ml import available_models, create_model, MultiTaskLoss
from research_ml import train_epoch, evaluate, predict
import torch

model = create_model('proposed', feature_dims={'xapp': 6}, hidden_dim=64,
                     graph_depth=2, temporal_depth=1, num_failure_classes=4)
optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
criterion = MultiTaskLoss(weights=(1., 1., 1.))
# loader yields (snapshot_sequence, label_dict) batches.
# Low-level train_epoch is for engineering use; for formal training use
# research_ml.engine.fit, which checks the accepted dataset release.
# train_epoch(model, loader, optimizer, criterion, device='cpu')
# validation = evaluate(model, validation_loader, criterion, 'cpu')
# predictions = predict(model, test_loader, device='cpu')
```

Use `research_ml.metrics.anomaly_metrics`, `classification_metrics`, and
`root_cause_metrics` on explicit supervised prediction records. Anomaly
average precision is the step-wise PR area; undefined metrics return `None`.
Use `research_ml.engine.save_checkpoint` and `load_checkpoint` with a dataset
manifest hash and model configuration. Loading maps tensors to CPU; pass
`expected_model_config` to verify the configuration, and pass an optimizer to
restore its state. Checkpoints are only for trusted inputs and do not implement
full experiment resumption.

Proposed-model ablations include `use_temporal=False`, `use_graph=False`,
`use_edge_weights=False`, `disabled_relations=(...)`, `residual=False`, and
`enabled_heads=(...)`. Set `window_length` to enforce a maximum sequence length.

## Dependencies

Python 3.9+, PyTorch, PyG, NumPy, scikit-learn and XGBoost are needed for the
complete library. PyG and XGBoost imports are lazy and only needed for their
models. The local CPU tests used Python 3.9, PyTorch 2.8.0, PyG 2.6.1 and
XGBoost 2.1.4. Choose PyTorch/CUDA and PyG builds compatible with the target
server; do not replace its working CUDA installation automatically. Run CPU
smoke tests with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`.
