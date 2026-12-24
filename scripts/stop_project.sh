#!/usr/bin/env bash
# Stop the running campus controller and clean up Mininet resources.
set -Eeuo pipefail
pkill -f 'os_ken.cmd.manager.*controller/app.py' 2>/dev/null || true
sudo mn -c
