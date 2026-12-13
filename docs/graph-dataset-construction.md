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
