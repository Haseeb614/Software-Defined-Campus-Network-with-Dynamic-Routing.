# Project 7 verification

Run RUN_SDN_PROJECT.bat and open http://127.0.0.1:8080/. Wait for discovery. Select h1 and h4, then Compare classes. Click each live path to follow its endpoints and switches. Blue marks the selection and teal marks other streams. Animated dots indicate direction, not measured throughput. The history shows completed iPerf measurements.

Interactive uses DSCP 46 and minimum configured delay. Bulk uses DSCP 8 and maximum estimated spare bottleneck bandwidth. Paths can coincide. Default traffic follows the selected routing mode. These policies select routes and do not reserve capacity.

## Link failure during a transfer

In the Ubuntu repository, with the live platform stopped, run

```bash
for p in baseline dynamic; do
  CAMPUS_POLICY=$p bash scripts/run_congestion_experiment.sh --active-failure
done
```

The standard topology carried a 320 Kbps UDP transfer from h1 to h13. Both runs started on s4 → s2 → s8. The test disabled s4–s2 five seconds into the transfer.

| Policy | Replacement | Received | Loss | Gap across missing packets | Failure second | Next second |
|---|---|---:|---:|---:|---:|---:|
| Baseline | s4 → s1 → s2 → s8 | 593/600 | 1.17% | 234 ms | 264 Kbps | 320 Kbps |
| Dynamic | s4 → s1 → s3 → s8 | 592/600 | 1.33% | 232 ms | 256 Kbps | 320 Kbps |

See results/active-failure-*.json and matching packet traces. Subtract consecutive receive timestamps across the sequence jump ending at packet 194 for Baseline and 197 for Dynamic. The first packet after the loss burst arrived 250 ms and 235 ms after the down request respectively. The JSON arrival_gap_seconds instead spans the down request itself, which can precede the loss burst. Controller snapshots showed the new paths after 342 ms and 847 ms. One run per policy cannot establish a performance advantage.

## Instructor confirmation

Suggested question for the instructor

> May we use OS-Ken as our Python OpenFlow 1.3 controller framework for Project 7? Our implementation uses Mininet and Open vSwitch with custom baseline, dynamic and DSCP-aware routing policies.


## Final dashboard comparison

After stabilizing tie breaks, a DOM test clicked Compare classes against the live VM. At 940 Kbps offered per stream for 15 seconds, Interactive used s4 → s1 → s5 and finished at 937.55 Kbps. Bulk used s4 → s2 → s5 and finished at 939.55 Kbps. The test selected the Interactive path and found two SVG motion elements. Mininet reported 210/210 replies and no iPerf processes remained.
