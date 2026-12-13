# Dataset preparation interfaces

These are reusable offline engineering functions, not a dataset acceptance or
training pipeline. Supply verified source files and explicit paths. The release
readiness gate in `research_ml.readiness` is unchanged. Raw RCAEval annotations
are case-level; they do not establish node-level anomaly, pre-fault normal or
RIC-Fault labels.

`RCAEvalAdapter` streams raw metrics, logs and traces with bounded Parquet
batches, and provides case annotations separately. Use `predictive_metrics()`
for metric records without fault/root metadata. `accepted_records()` in
`data_pipeline.adapters.ric_fault_adapter` validates accepted, finalized episode
inventories and reads a declared JSONL observation file; it does not infer an
unknown RIC-Fault schema or create graph labels. No accepted real RIC-Fault
episodes are established by these utilities.

The existing `rcaeval_semantics.py` records the source queries and assumptions:
CPU is percent of one core, memory is working-set bytes, latency is request
latency in seconds, and HTTP error and workload fields are requests per second.
These are not normalized CPU/memory capacity, internal xApp processing time or
error fractions. Restart count is unavailable in the preview. Query-level
provenance remains incomplete, and observation timestamps approximate source
availability without ingestion timestamps. Raw native metrics remain accessible.

`features.temporal` offers bounded-age last-observation resampling, explicit
counter-reset handling and cutoff-checked summaries. `graphs.temporal_windows`
provides within-case gap-checked window indices. `features.normalization`
provides training-only standardization and bounded in-memory robust scaling,
optionally using log1p for nonnegative values. Persist returned statistics as
JSON; fit only on distinct training observations, not duplicated overlapping
windows. Callers must independently verify source-run grouping before splitting;
`grouped_split` accepts configurable ratios but cannot establish independence.

`graphs.trace_relationships` indexes completed parent-child associations. Span
completion is only the earliest availability approximation: ingestion times
are unavailable. Parent/child span order does not itself prove network direction
or causality. `graphs.causal_snapshots` and `graphs.pyg_snapshots` construct and
load the existing public-case preview; the preview is NOT_ACCEPTED for training.

## Method adapters

`data_pipeline.adapters.method_inputs` consumes a bounded sequence of common
snapshot records, rejects mixed cases and validates masks:

- `ric_rule_observations` requires explicit feature mapping; thresholds must use
  the same units. It does not invent lifecycle or health data.
- `microrca_observations` requires explicit acceptance of a completed-child-span
  duration proxy. This is not confirmed request latency or communication
  direction, and complete invocation histories and candidate coverage are
  required. It invents no resource associations.
- `baro_observations` emits aligned metric names, components and timestamped
  values, rejecting missing values rather than silently imputing them.
- `sage_inputs` requires an explicitly supplied topologically ordered DAG and
  observed feature selections. It does not infer causal relationships or
  normal interventions. The current Sage-inspired model is not the original
  Sage method.
- `proposed_sequence` uses the existing PyG adapter. Supervision and candidates
  must be supplied and validated separately.

On the local 12-snapshot RCAEval pilot, B1 adaptation succeeded. B3 adaptation
rejected missing CPU values, and B2 adaptation rejected insufficient complete
invocation histories. These rejections are expected safeguards, not dataset
acceptance results. Baseline algorithm limitations are in `core-baselines.md`.

## Interactive notebooks

From a cloned repository, use `notebooks/repository_setup.ipynb`,
`environment_check.ipynb`, and `dataset_download.ipynb` for setup and a
published raw release. Then configure source and output paths in the dataset
inspection, feature processing and graph construction notebooks. The new
`dataset_preparation.ipynb` and `dataset_visualization.ipynb` operate on an
explicit bounded existing snapshot file. No notebook automatically accepts a
release or trains a model. The raw GitHub release was not published when this
guide was written, so its downloader cannot yet be verified against it.
