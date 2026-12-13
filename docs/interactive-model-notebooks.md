# Interactive learning and evaluation notebooks

These notebooks are opt-in (`RUN = False` by default). They do not establish
scientific dataset acceptance, perform automatic experiment scheduling, or
reproduce the original MicroRCA, BARO or Sage methods. B2/B3/B6 remain
method-inspired approximations; see `core-baselines.md`.

## Order

1. Prepare and independently accept a graph dataset using the dataset notebooks.
2. Run `model_inspection.ipynb`, then the explicitly synthetic `training_pilot.ipynb`.
3. Configure paths and device in `proposed_gnn_training.ipynb` and, for the
   Sage-inspired model, `sage_training.ipynb`.
4. Use `baseline_diagnosis.ipynb`, `model_evaluation.ipynb`, and
   `ablation_studies.ipynb` on the same release and independent partitions.
   Select anomaly thresholds using validation results; enter the frozen
   threshold before test evaluation. A5 requires an explicit causal reference
   topology via `research_ml.ablation.static_topology`.
5. Run `runtime_benchmarking.ipynb`, `result_visualization.ipynb` and
   `model_export.ipynb` after actual results and checkpoint artifacts exist.

Formal training/evaluation is gated through `validate_release`. The notebooks
also require each accepted manifest to contain an `interactive_batches` list.
Each entry must have `path`, `sha256`, `split`, `source_group`, and `kind`
(`gnn` or `sage`); each group must belong to the corresponding manifest
partition. Each trusted, checksum-verified torch file contains a tuple of
`(inputs, labels)` in the existing model's contract, with task masks preserved.
Tensor loading is bounded and uses `weights_only=True`. This repository does
**not yet generate an accepted supervised dataset or this indexed batch format**:
these notebooks cannot run formal experiments until that producer is completed
and the release evidence is independently validated. Do not manufacture a
manifest to bypass the gate. Torch checkpoint files should only be accepted
from trusted sources.

Evaluation record JSON requires `manifest_sha256`, `split`, and per-record
`source_group` fields. RCA records use `candidates`, `scores` and `root`; all
methods need the same observable candidate policy. Result records and batch
metadata must be constructed by the future dataset/evaluation workflow, with
labels kept out of input features. The current helpers verify recorded group
membership but cannot establish scientific source-run independence by themselves.

For export, provide a preprocessing-artifacts JSON with nonempty
`feature_schema`, `graph_schema`, `label_mapping`, `normalization`,
`window_settings`, `candidate_rules`, `thresholds`, and `code_commit`. The
output includes the CPU-loaded state, model configuration, dataset identity,
preprocessing artifacts and a SHA-256 report. The export helper validates the
presence and dataset identity, not scientific correctness of those artifacts.
Sage save/load currently saves model parameters/configuration but not optimizer
state; proposed-model checkpoints save optimizer state. Offline inference timing
is not evidence of live Near-RT RIC latency compliance.
