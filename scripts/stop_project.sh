#!/usr/bin/env bash
set -Eeuo pipefail
pkill -f 'os_ken.cmd.manager.*controller/app.py' 2>/dev/null || true
sudo mn -c
