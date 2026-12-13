# Offline research implementation audit

This is an engineering status, not evidence of scientific validity. Actual
RCAEval preview data is not an accepted training release. Formal training must
pass `research_ml.readiness.validate_release`; test mocks are restricted to
synthetic engineering fixtures. GPU/server tests have not been performed here.

| Module | Inputs → outputs | Status and verification | Remaining work |
|---|---|---|---|
| `data_pipeline/synchronization/inventory.py` | source files and original checksums → sealed inventory | RCAEval inventory exists; sync unit tests | Release publication and server verification |
| `data_pipeline/features/rcaeval_semantics.py` | public metric names/values → mapped units and masks | source mappings and unit tests | full-corpus coverage and source-specific provenance |
| `data_pipeline/graphs/trace_relationships.py`, `causal_snapshots.py` | metric and completed span records → cutoff-based snapshots | actual pilot and unit tests | missing ingestion-time evidence and full-corpus validation |
| `data_pipeline/partitioning/`, `features/normalization.py` | source groups and train observations → splits and fitted transforms | primitives tested | integrate into accepted full release and prove all leakage checks end-to-end |
| `data_pipeline/graphs/pyg_snapshots.py`, `research_ml/pyg_adapter.py` | indexed preview windows → PyG batches and model input | real preview batching and forward tested | general heterogeneous accepted-release loader, label batching and full case coverage |
| `research_ml/temporal_relational.py` | ordered per-type nodes, identities and relations → task logits | CPU forward/backward and runtime isolation tests | manuscript audit, production release integration, expanded ablations |
| `research_ml/losses.py` | logits, node labels and masks → task losses | synthetic unit tests, optional explicit graph root status | propagate validated source-specific graph statuses through production loader |
| `research_ml/engine.py` | accepted release, batches and optimizer → history and validation-selected model | synthetic optimizer/validation tests; release gate preserved | full checkpoint resume orchestration, scheduling, CUDA and server execution |
| `research_ml/baselines.py` | temporal values/masks → threshold or recurrent outputs | synthetic fits | graph baselines, comparable task/data evaluation |
| `research_ml/metrics.py` | supervised predictions → classification, binary and RCA metrics | small deterministic tests | independent-case aggregation, detection delay, uncertainty |
| `notebooks/` | configurable server paths → selected offline workflow stages | existing notebooks and raw download client | complete executable training, evaluation and experiment notebooks |

## RCA supervision contract

When graph-level meaning is known, pass `__rca_graph_status__` in the label
mapping as `{graph_id: 'root' | 'normal' | 'unsupervised'}`. A `root` graph must
have exactly one supervised candidate; `normal` and `unsupervised` graphs may
not carry a positive supervised root. An annotated root outside the candidate
set is rejected. If the mapping is omitted, the legacy interface continues to
interpret graphs with no root as having no RCA loss; that legacy behavior does
not establish that a graph is healthy. This contract has not yet been wired to
an accepted dataset loader.

Graph message passing in the existing model occurs at the last snapshot after
GRU history accumulation. That behavior has not been scientifically audited
against the manuscript and has not been silently changed.

## Acceptance gate snapshot

Status definitions: PASS means the specifically scoped engineering check was
observed locally; BLOCKED means required inputs or implementation are missing;
NOT_RUN means no relevant execution was performed. Partial implementations are
not treated as complete gates.

| Gate | Status | Evidence or limitation |
|---|---|---|
| D01 | PASS | Local 90-case RCAEval source inventory; no server transfer claimed |
| D02–D08 | BLOCKED | Primitives/pilot exist; full accepted-release integration and evidence incomplete |
| D09–D10 | BLOCKED | PyG preview executes locally; full required heterogeneous dataset and batching contract incomplete |
| D11 | BLOCKED | No accepted graph release |
| M01–M03 | PASS | Synthetic CPU forward, backward and optimizer tests |
| M04 | BLOCKED | Explicit status checks exist; production label integration not established |
| M05–M06 | PASS | Synthetic logical identity and runtime replacement checks |
| M07 | PASS | CPU checkpoint roundtrip; full resume workflow incomplete |
| T01–T04 | BLOCKED | Basic gated loop/validation exist; complete training and resume orchestration missing |
| T05 | PASS | Synthetic CPU PyG-to-checkpoint smoke test |
| T06 | BLOCKED | Complete device/GPU resource readiness implementation missing |
| T07 | NOT_RUN | No server CUDA execution |
| E01 | BLOCKED | Only threshold and recurrent synthetic baseline checks; requested comparison suite incomplete |
| E02–E03 | PASS | Deterministic tests of binary and classification metric primitives; full research reporting incomplete |
| E04 | PASS | RCA ranking primitive and missing-root test |
| E05–E08 | BLOCKED | Full ablation, benchmarking, visualization and independent-case evaluation missing |
| P01 | BLOCKED | Required complete executable notebook suite absent |
| P02 | NOT_RUN | Fresh checkout not yet verified |
| P03 | BLOCKED | Full portable workflow not yet complete |
| P04 | NOT_RUN | Commit/push pending for this iteration |
| P05–P08 | BLOCKED | Dataset release unpublished; graph acceptance, GPU training and model export incomplete |
