# Software-Defined Campus Network with Dynamic Routing

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white) ![OpenFlow 1.3](https://img.shields.io/badge/OpenFlow-1.3-2356A8) ![Mininet](https://img.shields.io/badge/Mininet-2.3-008B83) ![OS-Ken](https://img.shields.io/badge/Controller-OS--Ken-1D3557)

An educational software-defined campus network laboratory built with Mininet,
Open vSwitch, OpenFlow 1.3, OS-Ken, NetworkX, iPerf3, and a dependency-light
web dashboard. The project models a four-department campus with seven switches
and fifteen hosts, then compares fixed shortest-path routing with a telemetry-
aware dynamic policy.

![Live dashboard with nine concurrent streams and colored routes](docs/screenshots/nine-streams.jpg)

*Live capture from the campus laboratory, showing nine UDP streams and load-aware routing. The current implementation also supports TCP.*

## Highlights

- Live topology view with 7 switches, 15 hosts, 30 physical links, and 30 directed switch links
- Baseline, dynamic load-aware, and manual routing policies
- Per-stream UDP and TCP traffic generation with up to 9 concurrent streams
- Service-aware routing for interactive and bulk traffic classes
- Link failure and restoration controls with route recovery
- Directional utilization, available capacity, congestion state, and active-path telemetry
- Reproducible congestion, concurrency, failure, and TCP/UDP experiments
- One-click Windows launchers and an Ubuntu VirtualBox laboratory environment

## Architecture

The controller receives OpenFlow events from Open vSwitch, learns host locations,
collects port counters, calculates directional utilization, and installs paths.
The dynamic policy combines delay, inverse bandwidth, and a smoothed congestion
penalty. The dashboard reads the controller state through a small local HTTP API.

```text
Mininet hosts ── Open vSwitch ── OpenFlow 1.3 ── OS-Ken controller
       │                               │
       └──── iPerf3 traffic             └── telemetry and route decisions
                                             │
                                      Local dashboard
```

The four access switches serve Computer Science (s4), AI Lab (s5), Administration (s6), and the Data Center (s8). Three interconnected core switches (s1–s3) provide redundant paths between departments. Host links are 10 Mbps, core links are 5 Mbps, and access uplinks are shaped to 1 or 2 Mbps to make congestion observable in the laboratory.

See the [system architecture diagrams](docs/architecture/README.md).

## Dashboard gallery

| Live utilization | Service-aware routing |
| --- | --- |
| ![Directional utilization and remaining capacity](docs/screenshots/link-utilization.jpg) | ![Interactive and bulk streams use distinct routes](docs/screenshots/service-aware.jpg) |
| Port-rate telemetry, link occupancy, and available bandwidth. | DSCP-marked streams can follow different paths. |

![Switch link failure controls](docs/screenshots/link-failure.jpg)

*Link failure experiment with s2–s4 down. The remaining network stays visible and links can be restored individually.*

## Quick start

For a fresh installation, follow the [environment setup guide](docs/ENVIRONMENT.md) to provision an Ubuntu VM, create your own SSH key, install dependencies, and synchronize the project. On Windows, double-click `RUN_SDN_PROJECT.bat` from the repository folder. It
starts the prepared VirtualBox VM, launches the selected policy, forwards the
dashboard port, and opens:

<http://127.0.0.1:8080/>

For a terminal-driven setup inside the guest:

```bash
cd ~/SDN-Campus-Network
source .venv/bin/activate
./scripts/environment_check.sh
./scripts/smoke_test.sh
bash scripts/platform.sh start dynamic 8080
```

Use `RUN_DEMO.bat` for the guided menu and `STOP_SDN_PROJECT.bat` for clean
shutdown. The dashboard's Traffic Lab can add, start, stop, and compare streams.
Select a switch link in the topology to fail or restore it and observe path
recalculation. From a guest terminal, `bash scripts/platform.sh stop` stops the live lab. On a remote VM, forward port 8080 over SSH.

## Experiments and evidence

The `experiments/` directory contains the repeatable procedures. Results are
stored as JSON or JSONL under `results/`, including UDP concurrency, congestion,
failure recovery, and TCP comparison data. `INSPECT.html` and `OPEN_DEMO.html`
provide offline inspection pages when the VM is not running.

### UDP concurrency comparison

24 measured trials compare fixed shortest-path and dynamic routing at 750 Kbps per sender, with three repetitions per policy and stream count. All senders target the Data Center host h13. Each run sends numbered UDP packets for 12 seconds and measures delivered data at the receiver.

| Concurrent streams | Offered (Mbps) | Baseline received (Mbps) | Dynamic received (Mbps) | Baseline loss | Dynamic loss |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.75 | 0.75 | 0.75 | 0.00% | 0.00% |
| 3 | 2.25 | 1.04 | 2.14 | 53.85% | 4.85% |
| 6 | 4.50 | 1.04 | 3.02 | 76.81% | 32.93% |
| 9 | 6.75 | 1.04 | 4.36 | 84.55% | 35.43% |

At nine streams, the dynamic policy achieved approximately 4.18 times the baseline throughput in this specific controlled workload. The Data Center has 5 Mbps of aggregate uplink capacity, so the 6.75 Mbps offered load still creates packet loss. See the [raw trial records](results/udp-concurrency-comparison.jsonl) and [experiment implementation](experiments/udp_concurrency_compare.py).

## Repository layout

| Directory | Purpose |
| --- | --- |
| `controller/` | OS-Ken application, discovery, forwarding, and state API |
| `routing/` | Baseline, dynamic, service-aware, and manual path selection |
| `monitoring/` | Port counters, utilization, congestion, and event history |
| `topology/` | Campus profile, link capacities, and validation |
| `dashboard/` | Local graphical dashboard and HTTP server |
| `experiments/` | Reproducible traffic and failure experiments |
| `scripts/` | VM, platform, synchronization, and launch helpers |
| `tests/` | Unit and integration-level checks |

## Validation

Run the local test suite with:

```bash
python -B -m unittest discover -s tests
```

The project has been validated with the dashboard, routing tests, topology
checks, traffic manager tests, and recorded experiment evidence. See
`docs/HANDOFF.md` and `docs/PROGRESS.md` for the engineering handoff and
reproducibility notes.

## Academic use

This repository is intended for coursework, demonstrations, and controlled
networking experiments. Do not expose the dashboard or controller directly to
an untrusted network.

## Interactive campus

Double-click **Start SDN Campus** on the Windows desktop. In the live dashboard
at http://127.0.0.1:8080/ use **Traffic lab**. Choose h1 (Computer Science)
to h13 (Data Center), enter 940 Kbps and 20 seconds and press **Add stream**.
Use **Add stream** for each distinct ordered pair or **Start 3 pairs** with the lab idle. Trace a pair by clicking its row button. Stop individual streams or use **Stop all**. Each stream has its own color and a separate thin line on shared links.
The chart reports the busiest directional switch port across
the campus, including other traffic. Final throughput comes from the iPerf client.
Same-department traffic can remain on a single switch.

Use **Apply routing** for dynamic, fixed shortest path, or a manual core.
Manual applies to all department pairs, falling back to shortest path if needed.
The studio has four departments, seven switches and 15 hosts (30 links total, 30 switch directions).
Studio links use 10 Mbps for hosts, 5 Mbps between core switches, 2 Mbps for primary uplinks and 1 Mbps for alternate uplinks. Live utilization divides the latest measured directional rate by link capacity. Congestion detection uses smoothed samples. Offered traffic is the requested rate across active streams.
The former Library hosts h10, h11 and h12 belong to Computer Science, AI Lab and Administration respectively.
To test failover, start h1 to h4. Under **Campus topology**, select a switch link on the displayed route and click **Fail link**. Repeat for additional failures. Select a down link to restore it individually or use **Restore all**. Removing all paths interrupts traffic until connectivity returns. Click a colored stream button or line to highlight its path. Click again to show all colors. **Focus map** hides the traffic controls.
Standard experiments retain their original topology. Only the loopback studio
accepts bounded traffic controls (up to nine UDP or TCP streams, each 1–5000 Kbps, 1–400 seconds). UDP sends at the requested target rate; TCP uses an iPerf3 pacing target and adapts to network conditions. TCP results show received throughput and retransmissions when reported.
Open **Directional links** above the topology for the full live table. Its collapsed view shows the busiest directions.
The offline replay has no traffic controls.

## Verified congestion comparison · 21 December 2026

Open [the inspection page](INSPECT.html) for the matched runs.
These results supersede the earlier general congestion status below.
On 1 Mbps shaped uplinks both policies detected congestion at 940 Kbps offered.
Baseline retained s4 output 2. Dynamic changed to output 1 after 8.13 seconds
from load start. Both 11-second runs had zero ping loss. The longer dynamic
trial lost 2.22%. Standard 50 Mbps congestion rerouting is unverified.

In the guest project directory after stopping the live network, run each separately.

```bash
CAMPUS_PROFILE=lab1 CAMPUS_POLICY=baseline bash scripts/run_congestion_experiment.sh --duration 11 --output results/repeat-baseline.json
CAMPUS_PROFILE=lab1 CAMPUS_POLICY=dynamic bash scripts/run_congestion_experiment.sh --duration 11 --output results/repeat-dynamic.json
```

Phase 1 provides a reproducible Ubuntu 24.04 LTS laboratory VM with Mininet,
Open vSwitch, OpenFlow 1.3, OS-Ken, NetworkX, iPerf3, tcpdump, and supporting
development utilities. The Phase 2-4 campus, controller, routing, monitoring,
recovery core, graphical dashboard, one-click launcher, demonstration guide,
and final documentation package are implemented.

## Presentation without a VM

Open [OPEN_DEMO.html](OPEN_DEMO.html) in a browser and select **After rerouting**.
This self-contained view uses the recorded Phase 4 failure test and the campus
configuration. Only the initial directional utilization was recorded. Rebuild
with `python scripts/export_replay.py` using Python with PyYAML installed.
The live server uses the same [dashboard template](dashboard/index.html).
Sync the dashboard directory before starting the guest.

## Host and VM layout

- Host: Windows 10 x64, VirtualBox 7.2, Windows OpenSSH, Git, VS Code, Wireshark
- VM: `SDN-Campus-Network`, Ubuntu Server 24.04 LTS, 2 vCPUs, 2048 MB RAM
- Disk: dynamically allocated 20 GB VDI
- Network: VirtualBox NAT, SSH forwarded only from `127.0.0.1:2222` to guest port 22
- Guest workspace: `~/SDN-Campus-Network`
- Python: guest-local `.venv` created with system site packages so Mininet and
  isolated controller dependencies can coexist

## Reference controller smoke test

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

## Campus operation

### One-click Windows operation

After updating the guest with `powershell -ExecutionPolicy Bypass -File scripts/sync_to_vm.ps1`, double-click `RUN_SDN_PROJECT.bat`. It checks/starts the
`SDN-Campus-Network` VirtualBox VM, waits for SSH, starts the selected dynamic
policy and dashboard, opens the browser, and creates a local tunnel at
`http://127.0.0.1:8080/`. Use `RUN_DEMO.bat` for the guided menu and
`STOP_SDN_PROJECT.bat` for safe cleanup.

Startup automatically runs pingall. To repeat it, double-click `DISCOVER_HOSTS.bat` to send `pingall` to the
Mininet console. This generates the first packets so the controller can learn
the 15 host attachments and populate active routes on the dashboard.

The standard topology is defined in `configs/campus_network.yaml`. From the
guest project directory, select the common controller infrastructure and one
routing policy:

```bash
cd ~/SDN-Campus-Network
source .venv/bin/activate
./scripts/start_project.sh baseline   # fixed-cost shortest path
./scripts/start_project.sh dynamic    # telemetry-aware path cost
```

The controller publishes dashboard-ready state at
`results/runtime-state.json`, records bounded events at `logs/events.jsonl`,
and identifies owned OpenFlow rules with the project cookie. Stop and clean up
with `./scripts/stop_project.sh`.

Run the local dependency-free dashboard in a second guest terminal:

```bash
./scripts/start_dashboard.sh --port 8080
```

Open `http://127.0.0.1:8080/` on the guest (or forward the port locally). To
run the bounded congestion experiment:

```bash
./scripts/run_congestion_experiment.sh --duration 8
```

The experiment is fail-closed and writes `results/congestion-experiment.json`;
it is successful only when measured utilization, congestion state, route
change, and foreground packet-loss evidence are all present.

The complete engineering handoff, acceptance classifications, measurements,
limitations, and Phase 5 contract are in [docs/HANDOFF.md](docs/HANDOFF.md).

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

