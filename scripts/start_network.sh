#!/usr/bin/env bash
# Launch the Mininet topology from the configured campus inventory.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
exec sudo -E env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m topology.network_builder "${@}"
