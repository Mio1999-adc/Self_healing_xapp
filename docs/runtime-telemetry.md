# Runtime telemetry foundations

The experimental platform has not passed its acceptance gates. No telemetry
collector, background process, new API endpoint, or dashboard integration is
started by this code. The following components are offline primitives and are
not proof of live telemetry or dynamic dependency discovery.

`platform/backend/telemetry/counters.py` computes counter rates and Docker CPU
percentages only across valid samples from the same runtime identity. Missing
values, resets, invalid intervals, and replacements do not become zeros or
negative rates.

`platform/backend/telemetry/data_quality.py` validates timestamp, identity,
unit, numerical and missing-value fields; summarizes bounded batches; and
selects observations into timezone-aware half-open windows without imputation.
Out-of-order records are reported, not silently reassigned. Expected sample
counts must be supplied by the future collection session.

`platform/backend/telemetry/topology.py` builds structural relationships from
supplied Swarm snapshots and configured edges. A local host placement is added
only when the observed node ID matches the known host node ID. Configured
relationships are not represented as observed communication. Shared placement
is not evidence of interference or failure causation. Runtime change comparison
requires complete snapshots and labels the initiator unattributed.

These primitives do not provide session management, actual collectors, event
streaming, communication tracking, storage, live topology updates, or a metric
catalog. They have only been unit tested; no telemetry acceptance gate should be
passed based solely on their existence. Existing health, host-safety, service
registry, Swarm metrics and event code remains the integration starting point.
