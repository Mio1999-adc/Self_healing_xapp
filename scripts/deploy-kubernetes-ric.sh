#!/usr/bin/env bash
# Apply this project's RIC only; ensure E2Mgr has registered E2Term before gNB startup.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
k=(docker exec -i minikube /var/lib/minikube/binaries/v1.35.1/kubectl --request-timeout=20s --kubeconfig=/var/lib/minikube/kubeconfig)
"${k[@]}" apply -f - < "$root/infrastructure/kubernetes/namespaces/namespaces.yaml"
previous_replicas=$("${k[@]}" -n near-rt-ric get deployment ric-e2term --ignore-not-found -o jsonpath='{.spec.replicas}')
"${k[@]}" apply -f - < "$root/infrastructure/kubernetes/ric/ric-platform.yaml"
for name in ric-dbaas ric-e2mgr ric-submgr ric-appmgr ric-rtmgr ric-e2term; do
  "${k[@]}" -n near-rt-ric rollout status "deployment/$name" --timeout=120s
done
registered() {
  "${k[@]}" -n near-rt-ric exec deployment/ric-dbaas -- redis-cli EXISTS '{e2Manager},E2TInstance:10.107.0.10:38000' | tr -d '\r' | grep -qx 1
}
stable_registered() {
  # E2Mgr can clear a stale Redis entry after its own startup. A single
  # EXISTS response is therefore not evidence of a live E2Term registration.
  for ((j=0; j<10; j++)); do
    registered || return 1
    sleep 2
  done
}
if [[ -z "$previous_replicas" || "$previous_replicas" == 0 ]] || ! stable_registered; then
  echo 'Fresh deployment or unstable E2Term registration; restarting E2Term once after E2Mgr readiness.' >&2
  "${k[@]}" -n near-rt-ric rollout restart deployment/ric-e2term
  "${k[@]}" -n near-rt-ric rollout status deployment/ric-e2term --timeout=120s
fi
for ((i=0; i<30; i++)); do
  if registered && stable_registered; then echo 'E2Term registration confirmed stable.'; exit 0; fi
  sleep 2
done
echo 'E2Term registration not confirmed; inspect E2Mgr, Redis and RMR before starting the gNB.' >&2
exit 1
