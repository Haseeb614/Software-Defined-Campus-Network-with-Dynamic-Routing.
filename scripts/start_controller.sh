#!/usr/bin/env bash
# Launch OS-Ken with the chosen policy and the OpenFlow listener.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
POLICY="${1:-baseline}"
if [[ "$POLICY" != "baseline" && "$POLICY" != "dynamic" ]]; then
  echo "policy must be baseline or dynamic" >&2
  exit 2
fi
cd "$ROOT"
# Pass the project directory and chosen policy to OS-Ken. Link observation enables LLDP discovery.
export CAMPUS_ROOT="$ROOT" CAMPUS_POLICY="$POLICY" PYTHONDONTWRITEBYTECODE=1
exec .venv/bin/python -m os_ken.cmd.manager --observe-links --ofp-tcp-listen-port 6653 controller/app.py
