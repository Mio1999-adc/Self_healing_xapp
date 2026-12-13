# Public graph preview

The project has two official RCAEval RE2 Online Boutique cases and no
RIC-Fault episodes. The manuscript describes xApps, containers, RIC services,
computing resources, and execution, communication and resource relationships.
Public microservices are not O-RAN xApps; in this preview their original source
type remains `microservice` and `xapp` is only the abstract logical-application
schema role. No containers, RIC services, resource nodes or edges are invented.

The preview is immutable and marked `NOT_TRAIN_READY`. It holds two independent
cases and 2,882 actual one-second metric snapshots. Only raw CPU and memory
fields are included; their source units have not been fully validated. Four
additional feature slots are unavailable. All unavailable values use zero as a
finite placeholder with an explicit false availability mask. There are no
labels, fitted normalization statistics, train/validation/test splits, or PyG
loader. The public fault annotations are not part of the graph features.

The separate window preview indexes existing snapshots without duplicating them.
Each window contains 12 consecutive snapshots with stride five, ending at its
reference time, and never crosses a case or timestamp gap. There are 572 windows
in total but only two independent cases; this is not sufficient to establish a
valid grouped training/validation/test partition.

```bash
.runtime/benchmark-venv/bin/python scripts/validate-public-graph-preview.py
```

The builder and indexer are `scripts/build-public-graph-preview.py` and
`scripts/index-public-graph-windows.py`; they refuse to overwrite an existing
preview. To change source, schema, or settings, choose a new explicit version
and update the builder safely. The current runtime E2 registration discrepancy
and missing RIC-Fault evidence remain unresolved. No training is authorized or
claimed by this preview.

## Public source semantics and completed-span pilot

The upstream RCAEval `docs/CONVERT.md` and `docs/examples/prometheus_queries.json` describe RE2/RE3 source queries. `data_pipeline/features/rcaeval_semantics.py` preserves CPU as percentage of one core, memory as working-set bytes, request rate and HTTP 5xx request rate as requests/second, and request latency percentiles as seconds. These are not normalized resource utilization, an error fraction, or internal xApp processing latency. The exact query configuration is not embedded in individual released Parquet files, so this documentation is evidence rather than a complete per-case provenance audit. Restart count remains unavailable. Missing or nonfinite values retain masks.

A checksum-verified pilot for `re2ob_checkoutservice_cpu_1` indexes actual trace parent-child associations using completion times from both spans as an approximation to earliest observation availability. Actual ingestion timestamps are unavailable and may be later; this is not proof of real-time causality. Parent-child orientation is a span hierarchy, not proof of network direction or failure propagation. Missing status is kept missing. Duplicate span IDs cause a failure rather than silent deduplication.

The corrected pilot indexed 391,997 spans and 168,676 cross-service parent-child associations. Its 1,441 snapshots contain 3,733 mapped edge instances; 150,431 source associations could not be mapped by exact service identity and were omitted rather than guessed. These figures are source-specific, not experimental performance results. The pilot remains NOT_ACCEPTED and must not be used for formal training. Metrics, labels, shared source-run grouping, full-corpus processing, normalization provenance and PyG validation remain incomplete.
