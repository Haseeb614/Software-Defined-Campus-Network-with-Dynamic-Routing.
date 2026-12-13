#!/usr/bin/env bash
set -Eeuo pipefail
echo "Bridges:"
sudo ovs-vsctl list-br
echo "Controllers:"
sudo ovs-vsctl --columns=name,controller list bridge
echo "Project controller processes:"
pgrep -af 'os_ken.cmd.manager.*controller/app.py' || true
