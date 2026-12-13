#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Gracefully terminate the collector while SubMgr is available, then stop only
# this project's managed gNB and services. Keep the named Redis volume.
scale_down() {
  local name=$1 desired
  if ! docker service inspect "ricresearch_$name" >/dev/null 2>&1; then return 0; fi
  docker service scale --detach "ricresearch_$name=0"
  for ((i=0;i<90;i++)); do
    desired=$(docker ps -q --filter "label=com.docker.swarm.service.name=ricresearch_$name")
    [[ -z "$desired" ]] && return 0
    sleep 2
  done
  echo "Timed out waiting for $name to stop; leaving dependencies running" >&2
  return 1
}
for name in steering prediction anomaly xapp; do scale_down "$name"; done
.runtime/swarm-venv/bin/python -c 'from ran_manager.process_manager import RanManager; print("gNB stopped:", RanManager().stop())'
for name in e2term e2mgr submgr appmgr rtmgr dbaas; do scale_down "$name"; done
