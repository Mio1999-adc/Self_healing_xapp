#!/usr/bin/env bash
# Starts the existing singleton stack in dependency order; never deletes state.
set -euo pipefail
cd "$(dirname "$0")/.."
host=${RIC_HOST_IP:-$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="src") {print $(i+1); exit}}')}
wait_redis() {
  for ((i=0;i<90;i++)); do
    cid=$(docker ps -q --filter label=com.docker.swarm.service.name=ricresearch_dbaas)
    [[ -n "$cid" ]] && docker exec "$cid" redis-cli ping 2>/dev/null | grep -qx PONG && return
    sleep 2
  done
  return 1
}
wait_url() {
  local url=$1
  for ((i=0;i<90;i++)); do curl -fsS --max-time 2 "$url" >/dev/null 2>&1 && return; sleep 2; done
  return 1
}
wait_app() {
  local name=$1 cid
  for ((i=0;i<90;i++)); do
    cid=$(docker ps -q --filter "label=com.docker.swarm.service.name=ricresearch_$name")
    if [[ -n "$cid" ]] && docker exec "$cid" python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8080/readyz",timeout=2)' 2>/dev/null; then return; fi
    sleep 2
  done
  echo "$name did not become functionally ready" >&2
  return 1
}
docker service scale --detach ricresearch_dbaas=1
wait_redis || { echo 'Redis did not start' >&2; exit 1; }
docker service scale --detach ricresearch_e2mgr=1 ricresearch_submgr=1 ricresearch_appmgr=1 ricresearch_rtmgr=1
wait_url "http://$host:3800/v1/nodeb/states" || { echo 'E2Mgr did not start' >&2; exit 1; }
key="{e2Manager},E2TInstance:$host:38000"
for ((i=0;i<90;i++)); do
  [[ $(docker exec "$cid" redis-cli EXISTS "$key" | tr -d '\r') == 0 ]] && break
  sleep 2
done
[[ $(docker exec "$cid" redis-cli EXISTS "$key" | tr -d '\r') == 0 ]] || { echo 'Stale E2Term registration; manual reconciliation required' >&2; exit 1; }
docker service scale --detach ricresearch_e2term=1
for ((i=0;i<90;i++)); do
  [[ $(docker exec "$cid" redis-cli EXISTS "$key" | tr -d '\r') == 1 ]] && break
  sleep 2
done
[[ $(docker exec "$cid" redis-cli EXISTS "$key" | tr -d '\r') == 1 ]] || { echo 'E2Term registration missing' >&2; exit 1; }
./scripts/start-ran.sh
for ((i=0;i<90;i++)); do
  if curl -fsS --max-time 2 "http://$host:3800/v1/nodeb/states" | python3 -c 'import json,sys; a=json.load(sys.stdin); sys.exit(0 if any(x.get("connectionStatus")=="CONNECTED" for x in a) else 1)' 2>/dev/null; then break; fi
  sleep 2
done
curl -fsS --max-time 2 "http://$host:3800/v1/nodeb/states" | python3 -c 'import json,sys; sys.exit(0 if any(x.get("connectionStatus")=="CONNECTED" for x in json.load(sys.stdin)) else 1)'
./scripts/start-kpi-monitor.sh
for name in anomaly prediction steering; do
  docker service scale --detach "ricresearch_$name=1"
  wait_app "$name"
done
printf '%s\n' 'Integrated RIC and research services are functionally ready.'
