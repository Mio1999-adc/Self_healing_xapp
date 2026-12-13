#!/usr/bin/env bash
# Pause only the research workloads; keep Redis alive to preserve its in-memory state.
set -euo pipefail
k=(docker exec minikube /var/lib/minikube/binaries/v1.35.1/kubectl --request-timeout=20s --kubeconfig=/var/lib/minikube/kubeconfig)
"${k[@]}" -n ric-xapps scale deployment/ric-xapp --replicas=0
# Let the monitor unsubscribe before stopping subscription management.
for ((i=0; i<60; i++)); do
  count=$("${k[@]}" -n ric-xapps get pods -l app=ric-xapp -o name | wc -l)
  if [[ "$count" -eq 0 ]]; then break; fi
  sleep 2
done
[[ "$count" -eq 0 ]] || { echo 'KPI Pod did not terminate; leaving RIC services running.' >&2; exit 1; }
"${k[@]}" -n near-rt-ric scale deployment/ric-e2term deployment/ric-e2mgr deployment/ric-submgr deployment/ric-appmgr deployment/ric-rtmgr --replicas=0
for name in ric-e2term ric-e2mgr ric-submgr ric-appmgr ric-rtmgr; do
  for ((i=0; i<60; i++)); do
    count=$("${k[@]}" -n near-rt-ric get pods -l "app=$name" -o name | wc -l)
    if [[ "$count" -eq 0 ]]; then break; fi
    sleep 2
  done
  [[ "$count" -eq 0 ]] || { echo "$name did not terminate; inspect the deployment." >&2; exit 1; }
done
printf 'Research RIC paused; Redis was deliberately left running to preserve its state.\n'
