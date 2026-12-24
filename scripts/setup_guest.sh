#!/usr/bin/env bash
# Install Mininet, Open vSwitch and Python dependencies in the Ubuntu VM.
set -Eeuo pipefail

PROJECT_DIR="${1:-$HOME/SDN-Campus-Network}"

if [[ ! -f "$PROJECT_DIR/requirements.txt" ]]; then
  echo "Project not found at $PROJECT_DIR" >&2
  exit 2
fi

sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  ca-certificates curl git iperf3 mininet netcat-openbsd openvswitch-switch \
  openssh-server python3 python3-pip python3-venv tcpdump tshark

sudo systemctl enable --now openvswitch-switch ssh

if [[ ! -x "$PROJECT_DIR/.venv/bin/python" ]]; then
  python3 -m venv --system-site-packages "$PROJECT_DIR/.venv"
fi

"$PROJECT_DIR/.venv/bin/python" -m pip install --upgrade pip setuptools wheel
"$PROJECT_DIR/.venv/bin/python" -m pip install -r "$PROJECT_DIR/requirements.txt"
"$PROJECT_DIR/.venv/bin/python" -m pip freeze > "$PROJECT_DIR/configs/requirements.lock.txt"

chmod +x "$PROJECT_DIR/scripts/"*.sh "$PROJECT_DIR/experiments/smoke_test.py"
sudo mn -c

echo "Guest setup complete. Run ./scripts/environment_check.sh next."

