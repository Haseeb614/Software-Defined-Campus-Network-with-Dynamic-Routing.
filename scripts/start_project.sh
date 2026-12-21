#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
POLICY="${1:-baseline}"
CONTROLLER_PID=""
cleanup() {
  [[ -n "$CONTROLLER_PID" ]] && kill "$CONTROLLER_PID" 2>/dev/null || true
  [[ -n "$CONTROLLER_PID" ]] && wait "$CONTROLLER_PID" 2>/dev/null || true
  sudo mn -c >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM
cd "$ROOT"
mkdir -p logs results
bash scripts/start_controller.sh "$POLICY" >"logs/controller-${POLICY}.log" 2>&1 &
CONTROLLER_PID=$!
for _ in {1..30}; do
  nc -z 127.0.0.1 6653 && break
  kill -0 "$CONTROLLER_PID" 2>/dev/null || { echo "controller exited; inspect logs/controller-${POLICY}.log" >&2; exit 1; }
  sleep 1
done
nc -z 127.0.0.1 6653 || { echo "controller did not open port 6653" >&2; exit 1; }
sudo -E env CAMPUS_PROFILE="${CAMPUS_PROFILE:-standard}" PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m topology.network_builder
