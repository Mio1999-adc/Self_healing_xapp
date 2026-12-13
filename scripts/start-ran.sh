#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
.runtime/swarm-venv/bin/python -c 'from ran_manager.process_manager import RanManager; print(RanManager().start())'
