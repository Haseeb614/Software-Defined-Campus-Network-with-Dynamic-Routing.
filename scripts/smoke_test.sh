#!/usr/bin/env bash
# Start a minimal functional test of the controller and emulated network.
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTROLLER_PID=""

cleanup() {
  if [[ -n "$CONTROLLER_PID" ]]; then
    kill "$CONTROLLER_PID" >/dev/null 2>&1 || true
    wait "$CONTROLLER_PID" >/dev/null 2>&1 || true
  fi
  sudo mn -c >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

cd "$PROJECT_DIR"
mkdir -p "$PROJECT_DIR/results"
sudo -n true
sudo mn -c >/dev/null

"$PROJECT_DIR/.venv/bin/python" -m os_ken.cmd.manager \
  --ofp-tcp-listen-port 6653 \
  "$PROJECT_DIR/controller/reference_switch.py" \
  > "$PROJECT_DIR/results/controller.log" 2>&1 &
CONTROLLER_PID=$!

for _ in {1..30}; do
  if nc -z 127.0.0.1 6653; then
    break
  fi
  if ! kill -0 "$CONTROLLER_PID" 2>/dev/null; then
    echo "OS-Ken exited early; inspect results/controller.log" >&2
    exit 1
  fi
  sleep 1
done
nc -z 127.0.0.1 6653 || { echo "Controller did not open port 6653" >&2; exit 1; }

sudo -E "$PROJECT_DIR/.venv/bin/python" \
  "$PROJECT_DIR/experiments/smoke_test.py"

echo "Smoke test passed; results are in $PROJECT_DIR/results/."

