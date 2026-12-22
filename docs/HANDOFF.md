# SDN Campus Network engineering handoff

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

Updated: 2026-12-21 (Asia/Karachi)

## Latest live verification

The installed guest now uses one vCPU after a two-vCPU boot stall. Earlier
hardware and experiment notes below describe previous runs. The Windows user
owns the lab key. Startup, automatic discovery and dashboard HTTP checks passed.
Mininet pingall received 210/210 replies. The API showed 8 switches, 26 directed
links, 15 learned hosts and 210 routes. The guest unittest suite passed 16 cases.

The separate 15-second loaded run in `results/tracked-dec21.json` measured
44.87 Mbps, 36.1% peak smoothed utilization and 6.44% foreground loss. No
confirmed congestion or route change occurred. The traffic runner now tracks
mnexec without double detachment. No tracked children remained. The offline
`OPEN_DEMO.html` replays the earlier failure experiment only.

## Outcome

Phases 2, 3, and the operational core of Phase 4 are implemented in the
existing Ubuntu/Mininet VM. The standard campus network is configuration-driven,
uses one centralized OS-Ken OpenFlow 1.3 controller, maintains a live directed
NetworkX graph, measures directional port counters, and reroutes active paths
after confirmed topology failures.

## Feature classification

| Area | Status | Evidence |
|---|---|---|
| 15-host/8-switch/28-link campus topology | Implemented and practically verified | `results/phase2-validation.json` |
| YAML validation and deterministic ports/addresses | Implemented and unit tested | `tests/test_topology_config.py` |
| Live switch/LLDP link/host discovery | Implemented and practically verified | `results/phase3-validation.json`, `results/phase4-dynamic-validation.json` |
| Baseline fixed-cost routing | Implemented and practically verified | `results/phase3-validation.json` |
| Dynamic load-aware cost model | Implemented and unit tested | `routing/cost_model.py`, `tests/test_routing_monitoring.py` |
| Directional OpenFlow telemetry/EWMA | Implemented and practically verified | 26 live samples in Phase 4 report |
| Congestion hysteresis/stale/counter handling | Implemented and unit tested | `monitoring/congestion_detector.py` |
| Active failure rerouting | Implemented and practically verified | 0.844 s measured recovery, 0% post-recovery loss |
| Controlled iPerf/ping/failure APIs | Implemented with namespace-scoped cleanup; clean congestion rerun recorded honestly | `experiments/traffic_manager.py`, `experiments/congestion_experiment.py`, `results/congestion-experiment.json` |
| Dashboard JSON contract | Implemented and practically verified | `results/runtime-state.json` |
| Graphical dashboard | Implemented and unit tested | `dashboard/server.py` |
| One-click startup and guided demonstration | Implemented | `RUN_SDN_PROJECT.bat`, `RUN_DEMO.bat`, `STOP_SDN_PROJECT.bat` |
| Final reports, diagrams, and presentation | Generated from repository evidence | `docs/final_report/`, `docs/architecture/` |

## Verified observations

- Phase 2: 15 hosts, 8 switches, 28 links, 13 inter-switch links, OpenFlow 1.3,
  HTB/netem shaping, redundant access uplinks, successful down/up cycle and
  clean recreation.
- Phase 3: 105 unique host pairs at 0% ping loss; 570 owned OpenFlow rules
  remained bounded on repeated traffic; baseline h1→h13 changed from
  `4-2-8` to `4-1-2-8` after s4-s2 failed.
- Phase 4 dynamic: live route `4-2-8` changed to `4-1-3-8` after the same
  failure; controller-observed recovery was 0.8438 seconds and post-recovery
  ping loss was 0%.

The 26 telemetry samples in the dynamic run were collected from OpenFlow port
statistics. The heavy two-flow iPerf wrapper is available, but a timed run in
the 2 GB VM exposed unreliable iPerf namespace teardown. Task 1 added process
groups, namespace-scoped iPerf/ping termination, finite foreground ping counts,
and a fail-closed congestion experiment. A complete congestion-driven route
change is not claimed until `results/congestion-experiment.json` reports
`passed: true` from a clean VM run.

The clean 2026-12-19 rerun completed process cleanup and measured an iPerf UDP
rate of approximately 44.5 Mbps, but controller telemetry reported maximum
utilization of only `0.0000278`, no congested health state, and no route change.
Task 1 therefore remains unresolved at the network-measurement layer; the
result is preserved as `passed: false` rather than being overstated.

## Architecture and cost model

Baseline assigns one cost per operational inter-switch edge and uses deterministic
lexicographic tie-breaking. Dynamic routing uses Dijkstra over non-negative
edge weights:

`cost = α·hop + β·delay/reference_delay + γ·reference_bandwidth/bandwidth + δ·u²/(1-u+ε)`

Stale telemetry receives a conservative penalty; failed edges are removed from
the operational graph. Congestion state uses EWMA, confirmation samples,
hysteresis, and a cooldown/improvement threshold. Failure-driven rerouting
intentionally bypasses congestion cooldown.

## Commands

From Windows, the shortest demonstration path is:

```text
RUN_SDN_PROJECT.bat
RUN_DEMO.bat
STOP_SDN_PROJECT.bat
```

From the guest project directory:

```bash
source .venv/bin/activate
./scripts/start_project.sh baseline
./scripts/start_project.sh dynamic
./scripts/run_experiments.sh dynamic 1
./scripts/run_congestion_experiment.sh --duration 8
./scripts/start_dashboard.sh --port 8080
./scripts/stop_project.sh
```

For direct checks:

```bash
python -m unittest discover -s tests -v
python -m topology.network_builder --validate-only --export results/intended-topology.json
```

## Resource and safety notes

The VM remains at 2 vCPUs, 2 GB RAM, and a 20 GB dynamic disk. SSH remains
localhost-only. No firewall, Hyper-V, BIOS, or unrelated networking changes were
made. OS-Ken's Eventlet deprecation warning is known and non-blocking.

## Final package

The dependency-free dashboard is available at `http://127.0.0.1:8080/` and
treats controller state as a read-only contract; it exposes no arbitrary shell
execution. The final report package is under `docs/final_report/` and editable
Mermaid/SVG architecture diagrams are under `docs/architecture/`.

## Project 7 traffic classes and failure measurements

See [verification and demo](PROJECT_7.md). Both policies recovered during a live UDP transfer. The studio supports concurrent interactive and bulk streams between the same hosts. In the 16-second h1 to h4 comparison both used s4-s1-s5 and finished at 249.55 and 250.39 Kbps respectively. The VM passed 21 tests. Instructor acceptance of OS-Ken needs confirmation.
