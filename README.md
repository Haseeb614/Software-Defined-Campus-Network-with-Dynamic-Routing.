# Software-Defined Campus Network with Dynamic Routing

Phase 1 provides a reproducible Ubuntu 24.04 LTS laboratory VM with Mininet,
Open vSwitch, OpenFlow 1.3, OS-Ken, NetworkX, iPerf3, tcpdump, and supporting
development utilities. Routing algorithms, the dashboard, and the full campus
topology are intentionally deferred to later phases.

## Host and VM layout

- Host: Windows 10 x64, VirtualBox 7.2, Windows OpenSSH, Git, VS Code, Wireshark
- VM: `SDN-Campus-Network`, Ubuntu Server 24.04 LTS, 2 vCPUs, 2048 MB RAM
- Disk: dynamically allocated 20 GB VDI
- Network: VirtualBox NAT, SSH forwarded only from `127.0.0.1:2222` to guest port 22
- Guest workspace: `~/SDN-Campus-Network`
- Python: guest-local `.venv` created with system site packages so Mininet and
  isolated controller dependencies can coexist

## Quick start

From PowerShell in this directory:

```powershell
ssh -i configs/ssh/sdn_campus_ed25519 -p 2222 sdnlab@127.0.0.1
```

Then in the VM:

```bash
cd ~/SDN-Campus-Network
source .venv/bin/activate
./scripts/environment_check.sh
./scripts/smoke_test.sh
```

Start the reference OpenFlow 1.3 controller manually:

```bash
source .venv/bin/activate
python -m os_ken.cmd.manager \
  --ofp-tcp-listen-port 6653 \
  controller/reference_switch.py
```

In a second SSH session, start a two-host Mininet topology:

```bash
sudo mn --topo single,2 \
  --controller remote,ip=127.0.0.1,port=6653 \
  --switch ovs,protocols=OpenFlow13
```

Clean stale Mininet state safely with `sudo mn -c`.

See [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) for versions, host setup,
reproduction, access, and validation details.

The primary VM path uses the official Ubuntu cloud OVA plus cloud-init:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File .\scripts\download_ubuntu_cloud.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File .\scripts\create_cloud_vm.ps1 `
  -OvaPath .\vm-artifacts\ubuntu-24.04-server-cloudimg-amd64.ova
```

`download_ubuntu.ps1` and `create_vm.ps1` remain available as a slower,
password-based installer-ISO fallback.

VS Code Remote - SSH is installed on the prepared host. In the command palette,
choose **Remote-SSH: Add New SSH Host** and enter the same SSH command shown in
Quick start. For one-way host-to-guest synchronization, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File .\scripts\sync_to_vm.ps1
```

