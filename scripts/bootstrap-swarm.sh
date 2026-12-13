#!/usr/bin/env bash
set -euo pipefail
state=$(docker info --format '{{.Swarm.LocalNodeState}}')
if [[ "$state" == inactive ]]; then
  address=${RIC_HOST_IP:-$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="src") {print $(i+1); exit}}')}
  docker swarm init --advertise-addr "$address"
elif [[ "$state" != active ]]; then
  echo "Swarm is in unexpected state: $state" >&2; exit 1
fi
docker network inspect ric-research-overlay >/dev/null 2>&1 || docker network create --driver overlay --attachable ric-research-overlay
docker node ls
