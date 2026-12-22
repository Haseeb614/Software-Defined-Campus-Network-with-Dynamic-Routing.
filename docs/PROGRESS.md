# Development progress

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

## Current phase

Final handoff and presentation-ready operation.

## Completed

- Phase 1 environment and two-host OpenFlow smoke test.
- Read and decomposed the Phase 2-4 master specification.
- Defined deterministic campus and small redundant YAML topologies.
- Implemented strict topology validation and a generic Mininet builder.
- Practically verified the complete topology, Linux traffic control, link
  cycling, and clean recreation in the Ubuntu guest.
- Implemented modular live discovery, operational graph, packet handling,
  controlled ARP replication/proxying, baseline routing, owned OpenFlow rule
  management, telemetry, congestion state, and structured state publication.
- Practically verified baseline routing and automatic link-failure recovery.
- Implemented bounded traffic/failure control APIs and a safe dynamic-policy
  acceptance runner.
- Practically verified dynamic live telemetry and active failure rerouting.
- Added a dependency-free local SVG dashboard for topology, link health,
  utilization, active routes, and selected policy.
- Added namespace-scoped iPerf/ping cleanup and a fail-closed congestion
  experiment runner.
- Added one-click Windows startup/shutdown launchers and a guided demonstration menu.
- Added editable Mermaid/SVG architecture diagrams, four evidence-based reports in DOCX/PDF, and a 15-slide editable presentation deck.

## Verified tests

- Phase 1 evidence: `results/smoke-report.json` reports passed.
- Five topology-validation unit tests pass.
- Thirteen topology, routing, utilization, and congestion unit tests pass.
- Phase 2 evidence: `results/phase2-validation.json` reports passed with 15
  hosts, 8 switches, 28 links, OpenFlow 1.3, HTB/netem, and redundant uplinks.
- Phase 3 evidence: `results/phase3-validation.json` reports passed: all 8
  sessions, 13 bidirectional links, 15 live host attachments, all 105 host
  pairs at 0% loss, 570 stable owned rules, and measured failure recovery.
- Phase 4 evidence: `results/phase4-dynamic-validation.json` reports passed:
  26 live telemetry samples and dynamic `4-2-8` to `4-1-3-8` recovery in
  0.8438 seconds with 0% post-recovery loss.
- Dashboard and traffic-control unit tests pass as part of the 15-test suite.
- Clean congestion rerun: iPerf cleanup passed (`exit_codes` `[0,0]`, zero
  active PIDs), but measured controller utilization was only `0.0000278`, so
  congestion-driven rerouting correctly reported `passed: false`.

## Pending exact actions

1. Reconcile OVS/OpenFlow counters with the measured iPerf path before claiming
   congestion-driven rerouting. The current result remains `passed: false`.

## Known issues

- OS-Ken emits an upstream Eventlet deprecation warning; it is non-blocking.
- The VM is limited to 2 GB RAM; experiments must run sequentially.

## Architectural decisions

- YAML is intended metadata; live OpenFlow/LLDP events are authoritative for
  operational connectivity.
- All departments share one centrally controlled IPv4 `/24`; no VLAN or
  conventional routing infrastructure is introduced.
- Switch and link ports are deterministic so OpenFlow evidence is auditable.
- Congestion-driven rerouting remains unresolved until a complete real iPerf
  evidence file is produced; no success is claimed from the incomplete run.
- The presentation/report package explicitly labels this limitation and can be regenerated with `scripts/generate_deliverables.ps1`.

## Project 7 traffic classes and failure measurements

See [verification and demo](PROJECT_7.md). Both policies recovered during a live UDP transfer. The studio supports concurrent interactive and bulk streams between the same hosts. In the 16-second h1 to h4 comparison both used s4-s1-s5 and finished at 249.55 and 250.39 Kbps respectively. The VM passed 21 tests. Instructor acceptance of OS-Ken needs confirmation.
