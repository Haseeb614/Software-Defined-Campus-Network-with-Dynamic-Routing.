# SDN Campus Network demonstration guide

## Verified congestion comparison · 21 December 2026

Open [the inspection page](../INSPECT.html) for the matched runs.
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

The presentation path is designed for 5–10 minutes. The Windows launcher starts the VM, controller, Mininet, dashboard, and an SSH tunnel automatically.

## Start and normal operation

1. After updating Windows files, synchronize once from the repository with `powershell -ExecutionPolicy Bypass -File scripts/sync_to_vm.ps1`. Double-click `RUN_SDN_PROJECT.bat`.
2. Open the browser page that appears, or browse to `http://127.0.0.1:8080/`.
3. Point out the eight blue switches, fifteen green hosts, link status, selected policy, controller health, and live route table.

If the summary says `Hosts discovered: 0/15`, double-click `DISCOVER_HOSTS.bat`
and refresh after a few seconds. It sends `pingall` to the guest Mininet
console; host discovery occurs when those packets generate OpenFlow Packet-In
events.

Suggested words: “The dashboard is a read-only view of the controller’s runtime state. It is not a mock-up: the state file is written by the running OS-Ken controller.”

If Windows reports `Load key ... Permission denied`, run
`FIX_SSH_KEY_PERMISSIONS.bat` once, then run `RUN_SDN_PROJECT.bat` again.

## Baseline and dynamic policy

Run `RUN_DEMO.bat` and choose **2** or **3**. The launcher restarts the guest with the selected policy and refreshes the dashboard. Baseline uses fixed hop cost; dynamic adds measured link telemetry to the route cost.

## Link-failure recovery

Stop the live platform first with `STOP_SDN_PROJECT.bat`. This test creates its own network. In an SSH session to the VM, run:

```bash
cd ~/SDN-Campus-Network
./scripts/run_experiments.sh dynamic 1
```

Show `results/phase4-dynamic-validation.json`. The verified run changed h1→h13 from `4-2-8` to `4-1-3-8`, recovered in about 0.844 seconds, and recorded 0% post-recovery loss.

## Congestion demonstration status

Run `./scripts/run_congestion_experiment.sh --duration 8` only when you want to repeat the controlled test. The current evidence measured approximately 44.5 Mbps in iPerf, but the OpenFlow telemetry did not reflect that load, so the result is deliberately `passed: false`. Use the separate lab1 comparison above for the verified demonstration.

## Stop safely

Double-click `STOP_SDN_PROJECT.bat`. It stops the controller, cleans Mininet, and closes the local dashboard tunnel. To power off the VM after the presentation, run `scripts/stop_platform.ps1 -PowerOffVm` from PowerShell.

## Short script

- “This is an eight-switch, fifteen-host campus managed by one OpenFlow 1.3 controller.”
- “Baseline chooses the deterministic shortest path; dynamic routing uses live directional utilization.”
- “When a link fails, the controller removes it from the operational graph, installs a new path, and keeps traffic flowing.”
- “The dashboard reports measured state and clearly distinguishes the unresolved congestion experiment from verified failure recovery.”
