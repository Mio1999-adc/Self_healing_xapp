# Swarm RIC verification

The full gate-by-gate result and test evidence are in [verification.json](../results/swarm-infrastructure/run-20261211/verification.json) and [summary.md](../results/swarm-infrastructure/run-20261211/summary.md). These results describe a single-node experiment, not a validated autonomous self-healing system.

The native srsRAN gNB, six O-RAN SC RIC services and independent KPM collector completed E2 Setup, subscription and real KPM decoding. The final collector image remained connected and decoded 60 additional indications during a 60-second observation, without task changes or new decode errors. There is no 5G core or UE traffic, so zero downlink throughput is not a realistic traffic benchmark.

Controlled checks passed for collector forced replacement, abrupt collector termination with subscription journal cleanup, deactivation/reactivation, CPU limit change and restoration, service specification rollback, and an E2Mgr task replacement. Detailed timings and identities are in the result JSON files. These are observations under one set of conditions, not proof of reliability across repeated startup cycles.

An immediate gNB restart failed with E2 Setup Failure despite an established SCTP association. The bundled RIC requires a 60-second E2 time-to-wait; a direct restart after this interval restored fresh KPM, and the RAN manager enforces it for recorded graceful stops. A Redis task replacement reloaded the append-only file, but E2Term registration disappeared and E2Mgr reported the node disconnected. The explicitly invoked `scripts/recover-e2.py` restored the E2 path and KPM after those failures in the tested sequences. It does not solve the underlying registration defect or constitute an automatic recovery policy.

The shared Minikube runtime cannot be removed safely for this project. The project Kubernetes RIC and collector were paused; their Redis remains running, and its RDB snapshot is preserved. The Compose reference remains running. A host sample with the native gNB active showed 4.8 GiB available memory and approximately 3.0 GiB swap in use; the gNB used approximately 2.34 GiB RSS. These are snapshots, not a controlled comparison of Swarm and Kubernetes overhead.

Three full startup repetitions, automatic recovery for the failures above, comprehensive operation/event interfaces and several acceptance tests remain incomplete. Read the JSON gates before using this environment for further experiments.
