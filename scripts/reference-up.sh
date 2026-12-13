#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
docker compose -f "$root/oran-sc-ric/docker-compose.yml" -f "$root/configs/ric/docker-overlay.yaml" up -d
