#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
bin="$root/srsRAN_Project/build/apps/gnb/gnb"
config="${1:-$root/gnb-ric-no-core.yaml}"
[[ -x "$bin" && -f "$config" ]] || { echo 'Missing gNB executable or configuration' >&2; exit 1; }
if pgrep -x gnb >/dev/null; then
  echo 'A native gNB is already running; stop it explicitly before starting another.' >&2
  exit 1
fi
echo 'Starting native gNB in foreground; use Ctrl+C to stop this process.'
exec "$bin" -c "$config"
