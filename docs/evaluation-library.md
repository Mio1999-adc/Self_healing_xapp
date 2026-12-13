# Offline evaluation and measurement interfaces

`evaluation` is an offline library. It imports no Docker, SCTP or RIC runtime
services, and it never injects faults or performs recovery. The functions
consume caller-supplied measurements; they do not establish that a measurement
or a method has been scientifically validated. Do not treat synthetic fixtures
as experimental results. B2/B3/B6 are inspired approximations, not validated
reproductions; see `core-baselines.md`.

```python
from evaluation import evaluate_detection, evaluate_classification, evaluate_rca
from evaluation import evaluate_impact, evaluate_recovery, evaluate_reliability
from evaluation import aggregate_results, paired_comparison, RuntimeProfiler

scores = evaluate_detection([{'label': 1, 'score': .8}, {'label': 0, 'score': .2}])
with RuntimeProfiler(device='cpu') as profiler:
    # Execute a measured operation here.
    pass
measurements = profiler.results()
```

`evaluate_detection`, `evaluate_classification` and `evaluate_rca` reuse
`research_ml.metrics` and report undefined quantities as `None`. Average
precision is the step-wise precision-recall area, not trapezoidal PR-AUC.
Only supervised labels are included. RCA ties sort by candidate ID; missing
annotated roots contribute zero to unconditional hits and reciprocal rank,
while present-root statistics and candidate coverage are separate. Normal
records with no root are excluded.

`evaluate_impact` requires the caller to confirm independent affected-component
observations. `evaluate_recovery` only accepts a successful outcome with a
caller-verified functional restoration and stabilization time; it preserves
failed, timeout and ongoing counts. The boolean evidence is not independently
validated by this function. `evaluate_reliability` integrates explicitly
healthy, degraded and unknown component sets over nonoverlapping intervals;
availability uses known component-time and reports unknown coverage. These
helpers cannot infer actual propagation, recovery or functional health from a
container's status.

`evaluation.measurement` contains bounded JSONL event recording, monotonic
clock-domain checks, no-overwrite atomic summaries, read-only Linux host/process
samples, `RuntimeProfiler`, and explicit synchronous `StageTimer` scopes.
CPU time is process time; memory is process RSS/PSS, host available memory and
host swap counters. The CUDA path synchronizes work and reports PyTorch
process allocator peaks; it does not yet collect NVML utilization or power.
The profiler's CPU sample requires Linux `/proc`. No continuous background
sampling is started. Existing functional health and telemetry services remain
separate; no live integration or live event collection has been verified.

`aggregate_results` averages repeated windows within an independent case before
bootstrapping case means; one case yields no confidence interval.
`paired_comparison` uses matched case IDs and explicitly reports unmatched
coverage and undefined zero-denominator ratios. Correct source-run grouping
remains the caller's responsibility. `evaluation.export.table_text` produces
basic CSV, Markdown and LaTeX tables; `evaluation.visualization.plot_series`
plots only caller-supplied data. Neither claims statistical significance.

This is an initial evaluation library, not the complete requested measurement
system. In particular, it does not yet implement full live fault/recovery and
service-quality collectors, complete recovery-action/cost and censoring analysis,
full runtime overhead and dataset-characterization interfaces, all requested
figures, or GPU utilization collection. The existing dataset inspection and
model profiling modules remain available. Real GPU, live RIC and formal research
measurements have not been performed for this implementation.

For partial offline collection interfaces and source limitations, see [measurement-collection.md](measurement-collection.md).
