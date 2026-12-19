#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
POLICY="${1:-dynamic}"
exec bash -c "tail -f /dev/null | ./scripts/start_project.sh ${POLICY}"
