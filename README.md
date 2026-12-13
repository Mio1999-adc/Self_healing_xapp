# O-RAN self-healing research platform

This workspace contains an O-RAN SC RIC reference deployment, native srsRAN, and experimental orchestration and analysis services. The active experiment uses a single-node Docker Swarm. It has demonstrated E2 Setup, real KPM decoding, and a measurement-to-recommendation trace. The statistical analysis and recommendation services are research components, not fully registered O-RAN SC xApps. Integrated recovery and stability acceptance remains under verification.

See [Swarm deployment and limitations](docs/swarm-deployment.md), [the verification results](results/swarm-infrastructure/run-20261211/summary.md), and [individual gate statuses](results/swarm-infrastructure/run-20261211/verification.json). The Kubernetes cluster on this host is shared and must not be removed for this experiment. The Docker Compose reference remains available.

The cleanup, rollback and current network exposure are described in [resource stabilization](docs/resource-stabilization.md). In the no-core, no-UE setup, a zero throughput measurement does not demonstrate realistic traffic prediction, handover, or traffic redistribution. Traffic steering produces recommendations only.
