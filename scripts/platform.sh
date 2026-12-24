#!/usr/bin/env bash
# Manage the paired campus and dashboard screen sessions. Wait for discovery when starting the
# studio.
set -eu
cd "$(dirname "$0")/.."
mkdir -p logs results
case "$1" in
stop)
  # Ask Mininet's CLI to exit so its normal teardown can run.
  screen -S sdn-campus -p 0 -X stuff $'exit\r' || true
  screen -S sdn-dashboard -X quit || true
  for i in {1..30}; do
    if ! screen -ls | grep -q '\.sdn-campus'; then exit 0; fi
    sleep 1
  done
  echo 'Mininet still busy. Try again after traffic finishes.' >&2
  exit 1 ;;
start)
  [[ $2 == dynamic || $2 == baseline ]]
  if nc -z 127.0.0.1 6653; then echo 'Controller port occupied'; exit 1; fi
  # Use the live studio inventory and its configured low-rate uplinks for the dashboard
  # experiments.
  export CAMPUS_PROFILE=studio
  screen -dmS sdn-dashboard bash scripts/start_dashboard.sh --port "$3"
  screen -dmS sdn-campus -L -Logfile logs/platform-live.log bash scripts/start_project.sh "$2" ;;
discover) ;;
*) exit 2 ;;
esac
python3 - <<'PY'
import json, subprocess, time
from pathlib import Path
state = Path("results/runtime-state.json")
sent = False
for _ in range(90):
    time.sleep(1)
    if not state.exists() or time.time() - state.stat().st_mtime > 4:
        continue
    data = json.loads(state.read_text())
    counts = data["network"]["counts"]
    if counts["discovered_directed_links"] != 30 or counts["connected_switches"] != 7:
        continue
    # Run pingall once the links are discovered so ARP and IPv4 traffic teach the controller the
    # host attachments.
    if not sent:
        subprocess.run(["screen","-S","sdn-campus","-p","0","-X","stuff","pingall\r"],check=True)
        sent = True
    elif counts["discovered_hosts"] == 15 and data["active_paths"]:
        print("15 hosts discovered,", len(data["active_paths"]), "routes")
        break
else:
    raise SystemExit("Discovery timed out. Check logs/platform-live.log")
PY
