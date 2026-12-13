# E2 state reconciliation

On 2026-12-12, the E2 Manager inventory reported the gNB disconnected. The
collector journal still named its previous subscription while SubMgr returned
an empty list and the expected E2Term registration key was absent. At the same
time, a local SCTP association was established and decoded indication counts
increased. The collector's status loop copies the E2 Manager state, while its
indication callback independently accepts indications associated with the
subscription object retained in memory. These observations establish a
control-plane/data-plane inconsistency; they do not establish why registration
was lost or prove the provenance of every indication.

After a sustained safety precheck, an explicit controlled recovery stopped the
native gNB, replaced E2Term, waited for registration and the E2 time-to-wait,
restarted the gNB, and reconciled the subscription. Post-recovery E2 Manager
reported CONNECTED, the registration key was present, SubMgr returned one
subscription, and a fresh linked KPM-to-recommendation event was observed.
This was explicitly assisted recovery, not native automatic recovery. Resource
pressure rose during recovery and the cause of the earlier lost registration
remains unproven.

`scripts/recover-e2.py` now attempts to restore the E2Term replica and the
previously running native gNB on error, without repeating the recovery or
deleting Redis data. Its fallback has unit tests but failure-path runtime
verification is still outstanding. The offline
`orchestration/e2_consistency.py` classifier reports conflicting observations
without asserting the cause; it is not yet wired into the API or dashboard.

Do not start fault experiments based on the recovery result alone: final
stability, telemetry, experiment isolation, cleanup, and ownership checks remain
required. Evidence is under `results/infrastructure-reconciliation/20261212/`.
