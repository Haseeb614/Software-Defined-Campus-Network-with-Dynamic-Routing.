#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTROLLER_PID=""
cleanup() {
  [[ -n "$CONTROLLER_PID" ]] && kill "$CONTROLLER_PID" 2>/dev/null || true
  [[ -n "$CONTROLLER_PID" ]] && wait "$CONTROLLER_PID" 2>/dev/null || true
  sudo mn -c >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM
cd "$ROOT"
sudo mn -c >/dev/null 2>&1 || true
mkdir -p logs results
bash scripts/start_controller.sh dynamic >logs/congestion-controller.log 2>&1 &
CONTROLLER_PID=$!
for _ in {1..30}; do
  nc -z 127.0.0.1 6653 && break
  kill -0 "$CONTROLLER_PID" 2>/dev/null || { tail -100 logs/congestion-controller.log; exit 1; }
  sleep 1
done
sudo -E env CAMPUS_POLICY=dynamic PYTHONDONTWRITEBYTECODE=1 .venv/bin/python \
  -m experiments.congestion_experiment "$@"
