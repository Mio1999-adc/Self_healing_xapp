# Resource stabilization and rollback

The active experiment uses the singleton `ricresearch` Swarm stack and a native
gNB. The older Compose reference is independent: it uses the
`oran-sc-ric_ric_network` bridge and its own Redis container, while the Swarm
stack uses `ric-research-overlay` and a separate persistent Redis volume.
The reference containers were stopped, not deleted. Existing images, volumes,
network, manifests, and historical results were retained. To restore the
reference, stop the Swarm experiment first if ports or node identities would
conflict, then use `make reference-restore` and `make reference-verify`.

The shared Minikube cluster was retained. Its old `near-rt-ric/ric-dbaas`
deployment was scaled to zero after an RDB snapshot was checked and loaded in
an isolated Redis 6.2.14 container (five keys). The deployment does not have a
persistent volume, so scaling it back up does not itself restore its previous
contents. The RDB and checksum are in the timestamped resource audit; restore
the data explicitly to a suitable isolated Redis instance before reusing it.
Do not load this old RDB into the active Swarm Redis.

The resource audit includes a compressed rollback snapshot of project scripts,
Swarm configuration, collector source and previous verification, plus the
current Swarm service specifications and collector image identity. The
`self-healing-kpi-monitor:swarm-journal2` image remains available. Restore
files and the captured service specification deliberately, preserving the live
subscription journal and Redis volume; do not delete either as a shortcut.
`scripts/recover-e2.py` performs an assisted, explicit E2 reset. It stops the
managed gNB, scales E2Term to zero, waits for the old registration to disappear,
starts E2Term, verifies the new registration and reconnects the gNB respecting
the recorded time-to-wait. It does not fix automatic recovery after Redis
replacement, and ambiguous subscription journals still require reconciliation.

Swarm host-mode publishing listens on all host interfaces. SCTP 36421 is used by
the native gNB; several TCP RIC, RMR and collector endpoints are also exposed
on the LAN. Redis has no published host port. Existing route configuration
depends on host-address endpoints, so no untested port removal or host firewall
change was made. Restrict the host network with an appropriately authorized,
tested network policy before operating on an untrusted LAN.

Use `bash scripts/resource-audit.sh OUTPUT_DIRECTORY` to record memory, swap,
processes, Docker usage, pressure and 30 seconds of `vmstat`. Nonzero swap
usage alone is not proof of current pressure. Avoid parallel builds and defer
heavy work if available memory drops or sustained swap activity and pressure
increase; do not clear caches or disable swap merely to change reported usage.
For this host, postpone builds and disruptive restarts if available memory is
below 2 GiB, memory full-pressure `avg10` reaches 5%, or I/O full-pressure
`avg10` reaches 20% while active swap-in exceeds 1 MiB/s. Resume only after
those conditions have cleared for at least one minute. These are conservative
operating thresholds for this experiment, not universal Linux limits.

## Sustained host safety observation

Run `python3 scripts/check-resource-safety.py --output PATH` to capture a
60-second observation in JSON. The script returns exit code 0 only for SAFE;
WARNING, UNSAFE and UNKNOWN return nonzero. The reusable assessment is in
`platform/backend/resources/host_safety.py`. It samples `/proc/meminfo`,
`/proc/vmstat`, PSI and filesystem space without changing system settings.
The default thresholds extend the earlier policy conservatively: either
swap-in or swap-out above 1 MiB/s together with 20% I/O full pressure is
unsafe; elevated memory or I/O full pressure below the unsafe threshold is a
warning. Any warning blocks this CLI's approval of intensive operations.
Thresholds can be overridden by callers of `assess`. Swap occupancy alone
never makes the state unsafe. A 60-second safe window is not a guarantee
against subsequent spikes; resample immediately before each operation.

This initial checker is not yet a complete operational safety gate. It records
OOM-kill changes during its observation window, but does not collect earlier
OOM events or project container and gNB resource statistics,
and the management API does not yet enforce it. The dedicated CPU-limit,
collector replacement, and environment restart verification scripts run a
sustained check before mutation; other existing lifecycle scripts do not.
Inspect missing evidence independently and do not assume an exit code of zero
authorizes an operation. Resource-reducing and emergency shutdown operations must not be
blocked by this checker.
