#!/usr/bin/env bash
# Run the controlled congestion scenario against a clean experimental campus.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export CAMPUS_PROFILE="${CAMPUS_PROFILE:-standard}"
POLICY="${CAMPUS_POLICY:-dynamic}"
if nc -z 127.0.0.1 6653; then echo "Stop the live controller first"; exit 2; fi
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
bash scripts/start_controller.sh "$POLICY" >logs/congestion-controller.log 2>&1 &
CONTROLLER_PID=$!
for _ in {1..30}; do
  nc -z 127.0.0.1 6653 && break
  kill -0 "$CONTROLLER_PID" 2>/dev/null || { tail -100 logs/congestion-controller.log; exit 1; }
  sleep 1
done
module=experiments.congestion_experiment
if [[ ${1:-} == --active-failure ]]; then
  module=experiments.active_failure
  shift
fi
sudo -E env CAMPUS_POLICY="$POLICY" CAMPUS_PROFILE="$CAMPUS_PROFILE" PYTHONDONTWRITEBYTECODE=1 .venv/bin/python \
  -m "$module" "$@"
