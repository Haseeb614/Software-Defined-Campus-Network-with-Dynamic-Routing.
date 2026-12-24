"""Build a self-contained replay from the recorded Phase 4 validation."""
import json
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1]
config = yaml.safe_load((root / "configs/campus_network.yaml").read_text())
run = json.loads((root / "results/phase4-dynamic-validation.json").read_text())
links = []
for edge in config["links"]:
    if edge["kind"] == "host":
        continue
    a, b = (int(edge[k][1:]) for k in ("a", "b"))
    # The dashboard tracks each direction of a duplex link independently, even in recorded
    # playback.
    for src, dst in ((a, b), (b, a)):
        links.append(dict(source=src, destination=dst, operational=True,
                          bandwidth_mbps=edge["bandwidth_mbps"],
                          smoothed_utilization=run["initial_link_utilizations"][f"{src}-{dst}"]))
network = dict(counts=run["discovery_counts"], links=links,
               switches=[dict(dpid_decimal=int(s["name"][1:]), connected=True) for s in config["switches"]],
               hosts=[dict(name=h["name"], dpid=int(h["switch"][1:]), port=h["switch_port"],
                           discovered=True) for h in config["hosts"]])
state = dict(network=network, controller=dict(active_policy=run["policy"]),
             active_paths=[dict(source_ip="10.0.0.1", destination_ip="10.0.0.13", path=run["initial_path"])],
             messages=["Select After rerouting to inspect the recorded s4 to s2 failure.",
                       "This replay shows link failure recovery. See INSPECT.html for the separate 1 Mbps congestion test."])
recording = dict(state=state, date=run["timestamp_utc"][:10], failure=run["failure_recovery"])
# Use the same dashboard UI for replay. Embed the measured run where live mode normally starts
# with no recording.
template = (root / "dashboard/index.html").read_text(encoding="utf-8")
(root / "OPEN_DEMO.html").write_text(template.replace("const recording=null",
    "const recording=" + json.dumps(recording).replace("<", r"\u003c")), encoding="utf-8")

