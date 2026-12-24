#!/usr/bin/env bash
# Check tools and project dependencies before launching Mininet.
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="$PROJECT_DIR/.venv/bin/python"

check_command() {
  command -v "$1" >/dev/null || { echo "MISSING: $1" >&2; return 1; }
}

for command_name in python3 mn ovs-vsctl ovs-ofctl iperf3 tcpdump tshark git sshd; do
  check_command "$command_name"
done

test -x "$PYTHON"
systemctl is-active --quiet openvswitch-switch
systemctl is-active --quiet ssh

echo "OS: $(. /etc/os-release && echo "$PRETTY_NAME")"
echo "Kernel: $(uname -r)"
echo "Python: $($PYTHON --version 2>&1)"
echo "Mininet: $(mn --version 2>&1)"
echo "Open vSwitch: $(ovs-vsctl --version | head -n 1)"
echo "OpenFlow utility: $(ovs-ofctl --version | head -n 1)"
echo "iPerf3: $(iperf3 --version | head -n 1)"
echo "tcpdump: $(tcpdump --version | head -n 1)"
echo "Git: $(git --version)"

"$PYTHON" - <<'PY'
import networkx
import os_ken
print(f"NetworkX: {networkx.__version__}")
print(f"OS-Ken module: {os_ken.__file__}")
PY

echo "Environment checks passed."

