#!/usr/bin/env bash
# Serve the dashboard for the current guest telemetry snapshot.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
exec .venv/bin/python -m dashboard.server --state results/runtime-state.json "${@}"
