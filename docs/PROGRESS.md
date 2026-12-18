# Development progress

Updated: 2026-12-18 (Asia/Karachi)

## Current phase

Phase 4 dynamic routing and final handoff.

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

## Pending exact actions

1. Optional: repeat the iPerf congestion workload after improving namespace
   process teardown on the constrained VM.
2. Phase 5: integrate a local dashboard against `results/runtime-state.json`.

## Known issues

- OS-Ken emits an upstream Eventlet deprecation warning; it is non-blocking.
- The VM is limited to 2 GB RAM; experiments must run sequentially.

## Architectural decisions

- YAML is intended metadata; live OpenFlow/LLDP events are authoritative for
  operational connectivity.
- All departments share one centrally controlled IPv4 `/24`; no VLAN or
  conventional routing infrastructure is introduced.
- Switch and link ports are deterministic so OpenFlow evidence is auditable.
- The heavy iPerf wrapper is retained as an experimental tool but is not used
  as acceptance evidence because its timed server teardown was unreliable in
  the 2 GB VM.
