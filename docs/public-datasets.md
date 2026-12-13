# Public benchmark dataset

The upstream RCAEval repository is cloned at `third_party/RCAEval`, revision
`3c3e25f3f50a511beb777117b63ead4acb8fdf5a` (MIT license). Its code has not
been installed into the RIC management environment or executed.

The official Hugging Face release is pinned to revision
`8b6c06a7a15bcecdbf70b611a13b789c5925dc17`. Two RE2 Online Boutique
cases were selectively downloaded: `re2ob_checkoutservice_cpu_1` and
`re2ob_checkoutservice_delay_1`. Each contains raw metrics, logs, traces and
an injection timestamp. Original official Git blob or LFS checksums were
verified; raw files are under `datasets/raw/rcaeval/<revision>/`.

The selected two cases are a pilot, not the complete 90-case RE2-OB release.
Their CPU and delay annotations describe injected faults; mapping to the
project's failure taxonomy is conditional on verified semantics and impact.
The metrics have not been assigned units where source documentation does not
establish them. The microservice domain is not an O-RAN environment.

The Parquet reader uses a separate `.runtime/benchmark-venv` containing
PyArrow; it is not the management runtime. Existing downloaded files are
verified on reuse and are never overwritten if their content differs.

```bash
python3 scripts/download-public-cases.py re2ob_checkoutservice_cpu_1 re2ob_checkoutservice_delay_1
.runtime/benchmark-venv/bin/python scripts/inspect-public-cases.py
```

The adapter streams metric and raw span records in bounded batches. It does
not yet correlate spans into observed communication edges, map all metrics or
units, validate all cases, or create graph tensors. No RIC-Fault episodes have
been collected. The current host's E2 manager status conflicts with continued
KPM indications, and runtime telemetry and experiment safety are incomplete;
controlled failure experiments are blocked pending those prerequisites.
