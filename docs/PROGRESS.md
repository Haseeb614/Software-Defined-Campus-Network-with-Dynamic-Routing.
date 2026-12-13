# Development progress

Updated: 2026-12-13 (Asia/Karachi)

## Current phase

Phase 3 controller and baseline-routing implementation.

## Completed

- Phase 1 environment and two-host OpenFlow smoke test.
- Read and decomposed the Phase 2-4 master specification.
- Defined deterministic campus and small redundant YAML topologies.
- Implemented strict topology validation and a generic Mininet builder.
- Practically verified the complete topology, Linux traffic control, link
  cycling, and clean recreation in the Ubuntu guest.

## Verified tests

- Phase 1 evidence: `results/smoke-report.json` reports passed.
- Five topology-validation unit tests pass.
- Phase 2 evidence: `results/phase2-validation.json` reports passed with 15
  hosts, 8 switches, 28 links, OpenFlow 1.3, HTB/netem, and redundant uplinks.

## Pending exact actions

1. Implement and validate the modular baseline controller.
2. Implement monitoring, congestion-aware routing, and failure recovery.
3. Run representative baseline/dynamic experiments and issue the handoff report.

## Known issues

- OS-Ken emits an upstream Eventlet deprecation warning; it is non-blocking.
- The VM is limited to 2 GB RAM; experiments must run sequentially.

## Architectural decisions

- YAML is intended metadata; live OpenFlow/LLDP events are authoritative for
  operational connectivity.
- All departments share one centrally controlled IPv4 `/24`; no VLAN or
  conventional routing infrastructure is introduced.
- Switch and link ports are deterministic so OpenFlow evidence is auditable.
