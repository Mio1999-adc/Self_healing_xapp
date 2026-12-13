# Research management interface

`orchestration.swarm_manager.SwarmManager` uses the Docker Python SDK and restricts service operations to the `ricresearch` stack. It exposes service/task inspection, activation and deactivation, forced replacement, resource snapshot/update/restoration, rollback, logs and container statistics. Docker API version conflicts surface to the caller; structured operation records, retry policy and a complete public API contract are still incomplete. Rollback uses the documented Docker Engine service update endpoint because this version of the SDK does not expose its rollback parameter.

`orchestration.service_registry.snapshot()` maps stable logical IDs to current service, task, container and node identities. `orchestration.event_monitor.collect()` records project service events, while `scripts/collect-swarm-metrics.py --count 12 --interval 5 --output <file>` collects bounded samples without a persistent monitoring daemon. Event correlation, OOM handling and full monitoring coverage remain incomplete.

`ran_manager.process_manager.RanManager` manages only the gNB it started. The cloned RIC documents a 60-second E2 time-to-wait following disconnect. For a graceful stop recorded by this manager, the next start waits out the remaining interval. A crash, an external stop, a stale PID record or a clock change is not yet fully reconciled.

`./.runtime/swarm-venv/bin/python scripts/recover-e2.py` is an explicit, disruptive recovery action for the observed missing E2Term registration. It stops the managed gNB, requires the collector to observe disconnection, replaces E2Term, waits for the prior registration to disappear and the new one to appear, and requires a new decoded indication. It is not an autonomous decision maker and must not be assumed to recover every state.

The collector's optional durable subscription journal records a pending request before sending it and records the returned subscription ID after success. On restart it removes a known old subscription before creating a new one. An ambiguous interrupted request fails closed and requires operator reconciliation; this prevents the collector from silently generating a second subscription. The journal stores subscription ownership, not an experiment dataset.

The native gNB manager waits briefly for the spawned executable's identity
to appear in `/proc` before reporting its PID. If it exits during that
window, the manager reports failure; if identity is still ambiguous after
five seconds, inspect the PID and log before retrying. Process existence by
itself does not establish E2 connectivity or KPM readiness.
