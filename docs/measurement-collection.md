# Measurement collection: implementation and source coverage

This is a partial implementation. No live faults, service restarts, formal
training, or GPU tests were performed. `evaluation.collectors` imports no live
infrastructure dependencies. It does not start collectors or services.

## Offline use

```python
from evaluation.collectors import MeasurementStore, PredictionCollector

store = MeasurementStore('results', 'experiment-1', 'run-1', {'seed': 1})
# result = existing_method.diagnose(observation)
# PredictionCollector(store, 'ric_rule').record(result, {'case_id': 'case-1'})
# records = list(store.records('prediction'))  # stream instead for large files
# store.finalize('complete')
```

`PredictionCollector` consumes the existing `DiagnosisResult` for the four
baselines. Proposed-model output is grouped by graph index and node identity,
then tensors are detached and moved to CPU. Sample metadata maps graph indices
to independent case IDs. Annotation records are stored separately with
`annotation_record`; callers are responsible for preventing leakage into
inference and calibration. Scores are labeled as method-specific scores or raw
logits, not calibrated probabilities. Baseline implementation classifications
are retained in `evaluation.capabilities`.

`TrainingCollector` is optional on `research_ml.interactive.train_proposed`
and `train_sage`. Current events include run start, epoch losses, batch and
optimizer-step counts, and successful run completion. They report the existing
mean-of-batch-means semantics. A checkpoint event can be recorded explicitly,
but is not yet wired automatically to checkpoint save/restore. The collector
does not yet report separate phase durations, task losses, interruption,
complete early-stopping details or per-epoch resource usage.
`collect_calibration` times a caller-supplied operation and rejects test-set
calibration; it does not extract fitted parameters automatically.

`MeasurementStore` keeps a configuration identity, streams JSONL records,
checks duplicate IDs by scanning a file, and preserves malformed or incomplete
trailing records while refusing further append. It supports explicit resume
with matching configuration and non-overwriting final manifests containing
counts and hashes. It has a **single-writer contract**, no concurrent-write
safety guarantee, and no automatic repair. Its deduplication scan has bounded
memory but is linear per append and is unsuitable for very high-rate streams.
A finalized manifest cannot be modified or resumed. `complete`, `failed`, and
`interrupted` are distinct outcomes.

## Source mapping and limitations

| Source | Mapping | Verification | Limitation |
|---|---|---|---|
| `research_ml/research_baselines/common.py` | DiagnosisResult fields and metadata to prediction record | Actual method execution on synthetic inputs | Output-specific optional fields and full timing/configuration capture remain incomplete. |
| `research_ml/temporal_relational.py` | Per-node outputs and graph membership to graph-specific records | Actual small batched model execution | More node-type, missing-head and identity edge cases need tests. |
| `research_ml/interactive.py` | Optional epoch observer | Actual one-epoch proposed and Sage execution on synthetic inputs | No automatic checkpoint, failure, resource, or task-loss collection. |
| `platform/backend/operations/store.py` | Operation state, IDs, times, runtime identity, infrastructure and functional payload | Actual OperationStore-produced engineering fixture | A stored state is not independent proof of functional restoration. No historical or live source verified. |
| `platform/backend/telemetry/session_store.py` | Raw observation including `observed_at` retained as service-quality observation | Actual SessionStore-produced engineering fixture | Record type is a caller-supplied observation, not proof of KPM or functional health. No historical or live source verified. |
| Caller-provided fault/recovery/service records | Preserve source payload and provenance | Engineering fixture | Generic wrapper only; source-specific validation and event mapping are missing. |

UTC collection timestamps are recorded; source timestamps are retained in their
source payload. Clock-domain validation is not yet integrated into all new
collector records. Do not derive cross-host durations without verified clocks.
The existing `evaluation.measurement.event_duration` requires matching clock
domains and episode identities.
