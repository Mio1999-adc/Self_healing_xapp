#!/usr/bin/env bash
set -euo pipefail
host=${RIC_HOST_IP:-$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="src") {print $(i+1); exit}}')}
docker service inspect ricresearch_xapp >/dev/null
docker service scale --detach ricresearch_xapp=1
for ((i=0;i<90;i++)); do
  if curl -fsS --max-time 2 "http://$host:18080/readyz"; then echo; exit 0; fi
  sleep 2
done
echo 'Collector did not reach decoded-indication readiness; inspect its status and logs.' >&2
exit 1
