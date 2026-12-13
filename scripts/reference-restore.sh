#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
printf 'Restoring original E2Term route mount; this restarts E2Term.\n'
docker compose -f "$root/oran-sc-ric/docker-compose.yml" up -d --no-deps --force-recreate e2term
