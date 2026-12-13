# Selected diagnosis methods

The active method set is B1 RIC-Rule, B2 MicroRCA, B3 BARO, B6 Sage, and the
proposed GNN. The earlier neural and tabular models remain available through
`available_legacy_models()` and `create_model()` for compatibility and
ablations; they are not the selected primary comparisons. The code is for
offline research; no method executes recovery actions.

## Scientific status and sources

* **B1 RIC-Rule:** research-defined rules, not a reproduction. It uses configured
  thresholds, consecutive observations, hysteresis and explicit boolean crash
  or dependency evidence. It returns deterministic candidates and suggested
  actions. Unknown measurements do not prove a failure. Detection onset is the
  timestamp at which a rule is confirmed, not necessarily the physical onset.
* **B2 MicroRCA-inspired:** an independent approximation, **not validated as a
  faithful MicroRCA implementation**. [Original paper](https://ieeexplore.ieee.org/document/9110353/)
  and [source](https://github.com/elastisys/MicroRCA), inspected at
  `de334b2815742a248225cf6e242840a9d5fedc9a`. No license file was present in
  that source checkout; no code from it is vendored. It uses smoothed invocation
  latencies, BIRCH, an anomalous directed subgraph and personalized PageRank.
  This adaptation differs in resource correlation, weighting, personalization,
  missing data and candidate treatment. Only explicitly supplied service/host
  edges are used. Reference-output comparison and full original weighting are
  outstanding. Requires NumPy, scikit-learn and NetworkX.
* **B3 BARO-inspired:** an independent approximation, **not validated as
  original BARO**. [Paper](https://arxiv.org/abs/2405.09330) and [authors'
  source](https://github.com/phamquiluan/baro), inspected at
  `e35f4ec1095e5cac891d52de9ad18a5b32a37ec8` (MIT). It uses multivariate
  Student-t online Bayesian run-length inference with a constant hazard, and
  a reference-window IQR deviation ranking. Its median/IQR maximum absolute deviation follows the paper's RobustScorer
  equation, with an explicit zero-IQR fallback; the repository's DataFrame
  path uses a signed maximum instead. Exact preprocessing and change-point
  selection have not been matched or reference-verified. Missing values are rejected;
  caller must choose a causal imputation policy. `max_run_length` truncates the
  posterior and history is bounded. Requires NumPy and SciPy.
* **B6 Sage-inspired:** dependency-structured per-service conditional VAEs and
  caller-supplied normal-feature interventions; **not a faithful Sage GVAE or
  evidence of causal effects**. [Original paper](https://people.csail.mit.edu/delimitrou/papers/2021.asplos.sage.pdf).
  No official source repository or license was verified. The paper describes
  a causal Bayesian network, graphical CVAEs, a hybrid GSNN/CVAE objective,
  latency distributions, and a two-level recovery procedure. This implementation
  does not reproduce all of those: it requires a caller-specified topological
  order, uses a simplified reconstruction/KL objective, predicts scalar outputs,
  and has no causal-graph discovery or infrastructure actuator. It needs
  genuine service feature, dependency and normal-intervention observations.

B2, B3 and B6 must not be described as verified reproductions or used as
publication-equivalent baseline results without resolving these differences.
The module metadata explicitly identifies each as an inspired approximation.

## Interfaces

```python
from research_ml import create_model, available_models, method_capabilities

rule = create_model('B1', thresholds={'cpu': .8}, consecutive=2)
result = rule.diagnose({'timestamp': 1, 'components': {'app': {'cpu': .9}},
                        'candidates': ['app']})
# A second consecutive sample confirms the violation.
result = rule.diagnose({'timestamp': 2, 'components': {'app': {'cpu': .9}},
                        'candidates': ['app']})
print(result.ranked_candidates, result.recommendations)
rule.save('rules.json')
```

`DiagnosisResult` has optional anomaly, classification, root scoring,
recommendation and metadata fields. An unavailable task is `None`, not a
fabricated score. RIC rules use explicit CPU/memory/latency thresholds and
boolean `crashed` / `dependency_failed`; `last_output_timestamp` can flag stale
telemetry. Calibration must use validation observations, never test labels.

```python
micro = create_model('B2', birch_threshold=.05)
result = micro.diagnose({'invocations': [
    {'source': 'frontend', 'destination': 'service',
     'latency': [1., 1., 1., 1., 8., 8., 8., 8.]}],
    'resources': {}, 'candidates': ['frontend', 'service']})

baro = create_model('B3', metric_names=['svc_cpu'],
                    component_for_metric={'svc_cpu': 'svc'})
# baro.update(timestamp, {'svc_cpu': value}); baro.diagnose(split_index)

sage = create_model('B6', feature_dims={'svc': 2}, parents={'svc': []},
                    output_service='svc')
# sage.train_epoch([(feature_dict, target_dict)], optimizer)
# sage.diagnose(current_features, known_normal_features, ['svc'])
```

B2 and B1 save/load configuration. B3 saves observations and reconstructs its
online posterior on load. B6 saves its model configuration and parameters; it
supports CPU load. See `tests/ml/test_selected_baselines.py` for executable
synthetic examples. Candidate identities must be observable and stable.
Evaluation functions live in `research_ml.metrics` and exclude unsupported
inputs; `detection_delay` reports missed and missing onset observations.

## Proposed model and ablations

See `core-model-library.md` for the GNN input contract. A1 disables temporal
encoding, A2 disables graph messaging, A3 uses `relation_specific=False` to
share a transformation and aggregation across relation families, A4 disables
edge weights, and A6 selects an individual head. A5 uses
`research_ml.ablation.static_topology` with an explicit reference no later than
the start of the window and exactly aligned identities; it deliberately fails
when node identities differ instead of inventing edges. A0 is the default model.
