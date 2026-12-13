# Historical Kubernetes implementation

The Minikube cluster is shared with unrelated workloads and must not be stopped or removed for this project. Existing manifests, scripts, source, documentation, and results under `results/ric-infrastructure/` are preserved in place. The project-owned Redis remains running until its in-memory state is safely backed up. Historical networking and limitations are described in `docs/kubernetes-networking.md` and the recovery evidence directories.
