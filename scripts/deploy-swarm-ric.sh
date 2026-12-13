#!/usr/bin/env bash
# Dependency gates fail closed: a running task alone does not prove E2 readiness.
set -euo pipefail
cd "$(dirname "$0")/.."
./scripts/bootstrap-swarm.sh
# Avoid resetting replicas of a running experiment during a repeated invocation.
if docker service inspect ricresearch_e2term >/dev/null 2>&1; then
  echo 'Research stack already exists; inspect it before redeployment.' >&2; exit 1
fi
python3 infrastructure/swarm/render.py
python3 - <<'PY'
import yaml
p='infrastructure/swarm/stack.yaml'
d=yaml.safe_load(open(p))
for n,v in d['services'].items(): v['deploy']['replicas']=1 if n=='dbaas' else 0
yaml.safe_dump(d,open('infrastructure/swarm/bootstrap-stack.yaml','w'),sort_keys=False)
PY
docker stack deploy --resolve-image never -c infrastructure/swarm/bootstrap-stack.yaml ricresearch
for ((i=0;i<90;i++)); do
  cid=$(docker ps -q --filter label=com.docker.swarm.service.name=ricresearch_dbaas)
  [[ -n "$cid" ]] && docker exec "$cid" redis-cli ping 2>/dev/null | grep -qx PONG && break
  sleep 2
done
[[ -n "${cid:-}" ]] && docker exec "$cid" redis-cli ping | grep -qx PONG || { echo 'Redis readiness failed' >&2; exit 1; }
docker service scale --detach ricresearch_e2mgr=1 ricresearch_submgr=1 ricresearch_rtmgr=1 ricresearch_appmgr=1
host=${RIC_HOST_IP:-$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="src") {print $(i+1); exit}}')}
for ((i=0;i<90;i++)); do
  if curl -fsS --max-time 2 "http://$host:3800/v1/nodeb/states" >/dev/null && curl -sS --max-time 2 "http://$host:12020/ric/v1/handles/" >/dev/null; then break; fi
  sleep 2
done
curl -fsS --max-time 2 "http://$host:3800/v1/nodeb/states" >/dev/null || { echo 'E2Mgr readiness failed' >&2; exit 1; }
key="{e2Manager},E2TInstance:$host:38000"
if [[ $(docker exec "$cid" redis-cli EXISTS "$key" | tr -d "\r") != 0 ]]; then
  echo "Existing E2Term registration requires reconciliation; refusing to start." >&2; exit 1
fi
docker service scale --detach ricresearch_e2term=1
for ((i=0;i<90;i++)); do
  if [[ $(docker exec "$cid" redis-cli EXISTS "$key" | tr -d '\r') == 1 ]]; then
    sleep 20
    [[ $(docker exec "$cid" redis-cli EXISTS "$key" | tr -d '\r') == 1 ]] && { echo 'E2Term registration present after stability interval; verify current task and E2 Setup before use.'; exit 0; }
  fi
  sleep 2
done
echo 'E2Term registration not verified; gNB and collector not started' >&2
exit 1
