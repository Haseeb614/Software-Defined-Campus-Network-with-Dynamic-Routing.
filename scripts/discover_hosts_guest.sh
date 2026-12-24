#!/usr/bin/env bash
# Run the guest-side host discovery command in the live Mininet screen session.
set -Eeuo pipefail
if ! screen -ls 2>/dev/null | grep -q '\.sdn-campus'; then
  echo 'The SDN platform screen session is not running. Start RUN_SDN_PROJECT.bat first.' >&2
  exit 1
fi
screen -S sdn-campus -p 0 -X stuff $'pingall\n'
echo 'pingall sent to the Mininet console; refresh the dashboard in a few seconds.'
