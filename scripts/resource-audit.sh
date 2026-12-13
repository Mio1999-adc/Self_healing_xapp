#!/usr/bin/env bash
# Capture a host resource sample without changing workload state.
set -euo pipefail
if [[ $# != 1 ]]; then
  echo "Usage: $0 OUTPUT_DIRECTORY" >&2
  exit 2
fi
mkdir -p "$1"
out=$(realpath "$1")
date -u +%FT%TZ > "$out/time.txt"
free -b > "$out/memory.txt"
swapon --show --bytes > "$out/swap.txt"
ps -eo pid,ppid,user,stat,%cpu,%mem,rss,etime,comm,args --sort=-rss > "$out/processes.txt"
docker stats --no-stream > "$out/docker-stats.txt"
docker service ls > "$out/swarm-services.txt"
docker compose ls > "$out/compose-projects.txt"
for kind in cpu memory io; do cat "/proc/pressure/$kind" > "$out/pressure-$kind.txt"; done
vmstat 1 30 > "$out/vmstat.txt"
