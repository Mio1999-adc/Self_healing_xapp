# Research services and KPM data flow

The native srsRAN gNB connects over SCTP/E2 to the O-RAN SC RIC. Its KPM
collector subscribes using RMR and the existing subscription journal. The
collector publishes decoded measurements to a bounded, 256-event in-memory
HTTP buffer. Two independent research services poll that endpoint through
Swarm service discovery: anomaly detection uses a rolling z-score with explicit
zero-variance handling, and load prediction uses a moving average. The
recommendation service polls both and correlates results by measurement event
ID. It reports `NO_ACTION` when the inputs are valid because no verified
destination cell or supported E2 control is available. No E2 control request
is sent. These research services do not implement O-RAN SC xApp registration.

The collector builds on the existing Python KPM and RMR implementation in the
`oran-sc-ric` reference and retains its subscription handling. The cloned
`ric-app-ad-cell` implementation expects InfluxDB and includes NumPy, pandas
and scikit-learn dependencies; it is not a drop-in component for this RIC and
the no-core measurement stream. The statistical detector here is new research
code, not a claim to reproduce that upstream xApp. The Go KPM implementation
and Python xApp framework remain available in their cloned repositories.

The measurement schema uses `schema_version`, `event_id`, source component and
runtime IDs, node and subscription IDs, name, numeric value, receive and
publish timestamps, sequence, validity and quality. Missing cell, unit and
source timestamp are null. Results include their own IDs and upstream event or
result IDs. Buffers are bounded; the oldest event is evicted when full. Polling
is independent, so a slow or unavailable consumer cannot block RMR reception.
Measurements can be missed during long outages; this is not a durable stream.
Historical values and correlation state are not persisted across replacement.

Each research service exposes `/healthz`, `/readyz`, `/status` and `/events`
within the overlay. Readiness depends on fresh input, fresh output and reachable
dependencies; a dependency outage does not cause a liveness restart. The
collector exposes the same health endpoints and `/events` on its existing
management port. The default history is 20 samples with a minimum of five,
15-second freshness, three standard deviations for detection, and a one-second
forecast horizon. `HISTORY_WINDOW`, `MIN_SAMPLES`, `FRESH_SECONDS`,
`ANOMALY_THRESHOLD` and `PREDICTION_HORIZON_SECONDS` configure these values.
The moving average is a baseline algorithm, not evidence of predictive accuracy.

For an already created stack, `scripts/stop-swarm-ric.sh` stops the research
services, collector, managed gNB and core while preserving Redis data.
`scripts/start-swarm-integrated.sh` starts the existing services in dependency
order with bounded checks. `scripts/recover-e2.py` is an explicitly invoked,
assisted E2 reset; consult [resource stabilization](resource-stabilization.md)
for its limitations and network exposure. The generated Swarm configuration is
maintained by `infrastructure/swarm/render.py`. Never start a second native gNB
or clear the subscription journal to work around an ambiguous subscription.

The no-core, no-UE experiment produces valid zero-valued KPM measurements, but
it cannot establish traffic forecasting performance, handover, or real traffic
steering. The GNN and autonomous recovery policy have not been implemented.
