# Phase 1 environment record

This document is updated with observed versions and validation output after the
VM has been installed. It distinguishes verified facts from intended settings.

## Host inventory (verified 2026-12-13)

| Item | Observed value |
|---|---|
| Host OS | Windows 10 Pro 22H2, build 19045.6466, x64 |
| CPU | Intel Core i5-8350U, 4 cores / 8 logical processors |
| Virtualization | VT-x, long mode, and nested paging available to VirtualBox |
| Hypervisor | Windows reports an active hypervisor; it was left unchanged |
| RAM | 7.86 GiB total; 0.61 GiB free with the VM running during final validation |
| Storage before setup | C: 237.83 GiB total, 127.87 GiB free |
| Storage after setup | C: 237.83 GiB total, 120.63 GiB free |
| Existing tools reused | Git 2.51.1, Python 3.13.15, OpenSSH 9.5, VS Code 1.149.1 |
| Existing virtualization | WSL 2.7.14 was present; WSL and VM Compute services were stopped |
| Permissions | Normal session is not administrator; signed driver installs required elevation |

No BIOS/UEFI, Hyper-V, firewall, or Windows security setting was changed.

## Host software installed and verified

| Component | Version / state | Location |
|---|---|---|
| Oracle VirtualBox | 7.2.22 r175245 | `C:\Program Files\Oracle\VirtualBox` |
| Wireshark / TShark | 4.6.10 | `C:\Program Files\Wireshark` |
| Npcap | 1.88, driver running | `C:\Program Files\Npcap` |
| VS Code Remote - SSH | 0.128.0 | VS Code user extensions |

## Selected compatibility baseline

- Ubuntu Server 24.04.5 LTS (amd64)
- Mininet 2.3.0 from Ubuntu Noble
- Open vSwitch from Ubuntu Noble updates
- Python 3.12 from Ubuntu Noble
- OS-Ken 2.11.2 (verified manager module and OpenFlow 1.3 APIs; 4.x/5.x PyPI
  wheels were rejected because they omit the controller manager)
- NetworkX 3.7 (`Requires-Python >=3.12`)
- OpenFlow 1.3 enforced on the smoke-test OVS bridge

The legacy preconfigured Mininet VM was not selected because a current Ubuntu
LTS provides a newer kernel, maintained OVS packages, Python 3.12, and direct
compatibility with the pinned controller and graph packages.

## VM configuration and installed guest software

| Item | Verified value |
|---|---|
| VM | `SDN-Campus-Network`, currently running |
| Compute | 2 vCPUs, 2048 MB RAM |
| Disk | Dynamic 20 GB VDI; 2.68 GiB allocated on host; 17 GiB free in guest |
| VM location | `C:\Users\Muhammad Haseeb Raza\VirtualBox VMs\SDN-Campus-Network` |
| Network | NAT only; `127.0.0.1:2222` forwards to guest SSH port 22 |
| Guest OS | Ubuntu 24.04.5 LTS, kernel 6.8.0-147-generic |
| Python | 3.12.3; virtual environment at `~/SDN-Campus-Network/.venv` |
| Mininet | 2.3.0-1.1 |
| Open vSwitch | 3.3.0-1ubuntu3.2 |
| iPerf3 | 3.16-1build2 |
| Wireshark CLI | TShark 4.2.2-1.1build3 |
| OS-Ken / NetworkX | 2.11.2 / 3.7 |

The full resolved Python environment is recorded in
`configs/requirements.lock.txt`.

## Reproduction sequence

1. Install current VirtualBox and Wireshark from their official winget packages.
2. Run `scripts/download_ubuntu_cloud.ps1`; it verifies the official released
   Ubuntu cloud OVA against the published SHA-256.
3. Create an Ed25519 SSH key under `configs/ssh/` (ignored by Git).
4. Run `scripts/create_cloud_vm.ps1`; it imports the OVA as VDI, grows its
   dynamic capacity to 20 GB, and provisions the public key through cloud-init.
5. Run `scripts/sync_to_vm.ps1`.
6. In the guest, run `scripts/setup_guest.sh`, then
   `scripts/environment_check.sh`, then `scripts/smoke_test.sh`.

## Security choices

- SSH forwarding binds to `127.0.0.1`, not all host interfaces.
- No bridged or host-only adapter is configured.
- Hyper-V, BIOS/UEFI, Windows Firewall, and security features are not changed.
- VM images, ISO files, keys, local credentials, logs, packet captures, virtual
  environments, and experiment output are ignored by Git.

## Validation results (passed 2026-12-13)

| Test | Result |
|---|---|
| VM boot | Passed; VirtualBox state `running` |
| Host-to-VM SSH | Passed with Ed25519 key on `127.0.0.1:2222` |
| Cloud-init / root filesystem growth | Passed; status `done`, root filesystem 19 GiB |
| Mininet / OVS services | Passed |
| Two hosts + one OVS switch | Passed |
| OS-Ken / OVS OpenFlow 1.3 session | Passed; controller state `true` |
| `h1` to `h2` ping | Passed; 0% loss |
| iPerf3 | Passed; 1,602,327,520 bit/s measured in the virtual dataplane |
| OpenFlow rules | Passed; 3 entries inspected with `ovs-ofctl -O OpenFlow13` |
| NetworkX | Passed; path `h1 -> s1 -> h2` |
| Cleanup / restart | Passed; `mn -c` is run before and after every smoke test |

Evidence was copied to the ignored `results/` directory:

- `results/smoke-report.json` (`"passed": true`)
- `results/controller.log`
- `results/iperf3.json`
- `results/openflow13-flows.txt`

## Remaining note

OS-Ken 2.11.2 emits Eventlet's upstream deprecation warning at startup. It does
not affect the verified OpenFlow 1.3 campus controller. Keep the controller
dependency pinned and retest before any future framework upgrade. Host RAM is
tight, so keep the VM at 2 GB and close unnecessary applications before larger
traffic experiments. See [HANDOFF.md](HANDOFF.md) for the Phase 2-4 evidence
and the documented iPerf teardown limitation.

