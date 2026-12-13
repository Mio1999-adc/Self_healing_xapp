# RIC infrastructure implementation

The Docker RIC remains the reference deployment. `configs/ric/docker-overlay.yaml` changes E2Term's static route mount without editing the upstream checkout; it routes indications to the independent monitor at `10.0.2.21:4562`. To restore the original route mount, stop the research monitor with `make kpi-down`, then run `make reference-restore`. Starting the reference overlay and monitor uses `make reference-up` and `make kpi-up`.

The monitor exposes `/healthz`, `/readyz`, and `/status` on port 8080. Readiness requires RMR, a submitted subscription and a recent decoded indication; liveness does not depend on the E2 connection. `callback_ms` measures callback processing, not end-to-end latency. The Docker reference produced decoded KPM and survived a controlled reconnection; evidence is under `results/ric-infrastructure/docker-reference`.

The existing cluster is Minikube running in Docker, Kubernetes v1.35.1 with the Docker node runtime, shared with other projects. It is not a host kubeadm/containerd installation. The original `ric-plt-ric-dep` checkout was absent, so the migration adapts the existing lightweight Compose services and pinned images to Kubernetes manifests rather than claiming the official chart is deployed. The image import into the node Docker runtime is `docker save IMAGE | docker exec -i minikube docker load`. Rendering requires PyYAML; use `.runtime/kube-venv/bin/python infrastructure/kubernetes/ric/render.py`. Generated manifests are under `infrastructure/kubernetes/ric/`.

Apply manifests with `docker exec -i minikube /var/lib/minikube/binaries/v1.35.1/kubectl --kubeconfig=/var/lib/minikube/kubeconfig apply -f - < infrastructure/kubernetes/ric/ric-platform.yaml`, then repeat with `kpi-monitor.yaml`. The Kubernetes-specific native gNB configuration is `configs/ran/gnb-kubernetes.yaml`; run `srsRAN_Project/build/apps/gnb/gnb -c configs/ran/gnb-kubernetes.yaml` in its own terminal and stop it with Ctrl+C. It must not conflict with another gNB using the same radio endpoints. A later corrective run completed E2 Setup and KPM processing; see the results below.

The Kubernetes API abstraction uses the dependency in `platform/backend/requirements.txt`, an existing kubeconfig, and an explicit `(namespace, deployment)` allowlist for writes. `make test` runs its unit tests. The disposable lifecycle test is `./.runtime/kube-venv/bin/python scripts/verify-kubernetes-probe.py`. These do not prove recovery of actual KPM processing. Redis persistence, comprehensive startup probes, and rollback of the complete Kubernetes path remain to be tested. RMR behavior on one controlled KPI replacement and one resource update was verified. No 5G core or UE traffic has been introduced.

## Successful Kubernetes E2 and recovery checks

The corrective run observed E2 Setup, a CONNECTED node, a successful subscription and actual decoded indications. In a 66-second observation, the decoded count increased from 12 to 78 without decode errors. The first xApp replacement became functionally ready in 17.26 seconds; this is separate from its 2.71-second new-Pod observation and is not a performance benchmark. A disconnect/reconnect and resource update with restoration also recovered decoded KPM. See `results/ric-infrastructure/corrective-20261211T055840Z/` for records and packet captures.

Build and import the revised monitor without changing the Docker reference image:

```sh
docker build -t self-healing-kpi-monitor:corrective2 self-healing-xapps/kpi-monitor
docker save self-healing-kpi-monitor:corrective2 | docker exec -i minikube docker load
./scripts/deploy-kubernetes-ric.sh
docker exec -i minikube /var/lib/minikube/binaries/v1.35.1/kubectl --kubeconfig=/var/lib/minikube/kubeconfig apply -f - < infrastructure/kubernetes/ric/kpi-monitor.yaml
srsRAN_Project/build/apps/gnb/gnb -c configs/ran/gnb-kubernetes.yaml
```

Run the native gNB in its own terminal. The original gNB binary crashed during Ctrl+C shutdown with an active KPM subscription. A minimal srsRAN E2 indication teardown patch was applied and rebuilt; two Kubernetes runs and one Docker run then exited with code 0 after receiving real KPM. See `results/ric-infrastructure/recovery-20261211/gnb-gdb.log` and the saved source diff. Verify any gNB has stopped before restarting it. Test scripts `scripts/verify-kpi-replacement.py` and `scripts/verify-kpi-resources.py` use the Kubernetes Python virtual environment and operate on the single allowed research xApp; optionally set `EVIDENCE_DIR` to choose an output directory. These are disruptive tests.

Redis has AOF disabled and snapshot settings enabled, but its `/data` directory has no Kubernetes persistent volume. Pod replacement can lose state; the effect on subscriptions remains unverified. Metrics Server is unavailable, so capacity observations use Docker and host snapshots rather than Kubernetes usage metrics. Shared workloads and active swap mean no multi-node or multi-xApp capacity conclusion is justified.

```mermaid
flowchart LR
  G[Native srsRAN gNB, no-core] -- SCTP NodePort 31422 --> E[Kubernetes E2Term]
  E -- RMR --> M[E2Mgr]
  M --> D[Redis DBAAS]
  X[Independent KPI-monitor Pod] -- subscription REST --> S[SubMgr]
  S -- RMR --> E
  E -- KPM indications over RMR --> X
```

The RouteMgr simulator and AppMgr also run as independent Pods. This experiment did not verify multi-collector route isolation, Redis recovery, or complete AppMgr behavior.

A subsequent replacement using the final monitor image observed the new Pod after 3.10 seconds and functional readiness after 46.74 seconds; decoded indications continued at 48.97 seconds. Timing varied between runs and is not a benchmark. Three Kubernetes E2 startup/reconnect attempts after E2Term registration were observed to receive KPM. The deployment helper was run successfully against the existing cluster. All six compared RIC core images have identical filesystem layer hashes and matching execution configuration across the Docker host and Minikube node, despite different reported image IDs; see `results/ric-infrastructure/recovery-20261211/image-comparison.json`.

Run `EVIDENCE_DIR=results/ric-infrastructure/gnb-shutdown .runtime/kube-venv/bin/python scripts/verify-gnb-shutdown.py` to run a disruptive native gNB shutdown test. It refuses to start if another gNB is running. Run `scripts/assess-capacity.py` to collect a bounded host and owned-workload snapshot. Actual resource availability and I/O pressure vary with other workloads; a snapshot is not a scaling guarantee.

To switch to the Docker reference while preserving the live Kubernetes Redis state, stop the managed native gNB and run `./scripts/pause-kubernetes-ric.sh`; this pauses the Kubernetes xApp and non-database RIC services, leaving Redis running. Start the native gNB with `./scripts/start-native-gnb.sh` for Docker. To return, stop that gNB, run `./scripts/deploy-kubernetes-ric.sh`, apply `infrastructure/kubernetes/ric/kpi-monitor.yaml` as above, then start `./scripts/start-native-gnb.sh configs/ran/gnb-kubernetes.yaml`. This is a reversible service switch, not a test of Redis persistence or complete cluster removal.
