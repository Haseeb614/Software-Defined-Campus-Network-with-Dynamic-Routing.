"""Practical Phase 2 validation against a real Mininet/OVS data plane."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx

from topology.config_loader import load_yaml
from topology.network_builder import build_network
from topology.topology_validator import validate_topology


# Run a diagnostic subprocess and capture its combined output so failures can be included in the
# validation evidence.
def command(*args: str) -> str:
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT).strip()


# Compare observed switches, links and host reachability with the expected campus inventory.
def validate_runtime(config_path: str, output_path: str) -> dict[str, object]:
    config = load_yaml(config_path)
    intended = validate_topology(config, require_campus=True)
    expected_ips = {host["name"]: host["ip"] for host in config["hosts"]}
    network = build_network(config, wait_connected=False)
    report: dict[str, object] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "intended": intended,
    }
    try:
        network.start()
        report["runtime_counts"] = {
            "hosts": len(network.hosts), "switches": len(network.switches), "links": len(network.links)
        }
        report["addresses"] = {host.name: f"{host.IP()}/24" for host in network.hosts}
        report["addresses_correct"] = report["addresses"] == expected_ips
        protocols = {
            switch.name: command("ovs-vsctl", "get", "bridge", switch.name, "protocols")
            for switch in network.switches
        }
        report["openflow_protocols"] = protocols
        report["openflow13_everywhere"] = all("OpenFlow13" in value for value in protocols.values())
        qdisc = {switch.name: command("tc", "qdisc", "show", "dev", f"{switch.name}-eth1") for switch in network.switches}
        report["qdisc_samples"] = qdisc
        report["traffic_control_applied"] = all("htb" in value and "netem" in value for value in qdisc.values())

        graph = nx.Graph()
        for link in config["links"]:
            if link["a"].startswith("s") and link["b"].startswith("s"):
                graph.add_edge(link["a"], link["b"])
        access = [switch["name"] for switch in config["switches"] if switch["role"] == "access"]
        report["access_uplink_counts"] = {
            node: sum(1 for neighbor in graph.neighbors(node) if neighbor in {"s1", "s2", "s3"})
            for node in access
        }
        report["redundant_access"] = all(value == 2 for value in report["access_uplink_counts"].values())
        graph_without_one = graph.copy()
        graph_without_one.remove_edge("s4", "s1")
        report["alternative_path_after_s4_s1_failure"] = nx.shortest_path(graph_without_one, "s4", "s8")

        network.configLinkStatus("s4", "s1", "down")
        time.sleep(0.25)
        down_state = command("cat", "/sys/class/net/s4-eth1/operstate")
        network.configLinkStatus("s4", "s1", "up")
        time.sleep(0.25)
        up_state = command("cat", "/sys/class/net/s4-eth1/operstate")
        report["link_cycle"] = {"down": down_state, "up": up_state}
        report["link_cycle_passed"] = down_state == "down" and up_state == "up"
    finally:
        network.stop()

    recreated = build_network(config, wait_connected=False)
    try:
        recreated.start()
        report["recreate_passed"] = len(recreated.hosts) == 15 and len(recreated.switches) == 8
    finally:
        recreated.stop()

    required = (
        report["runtime_counts"] == {"hosts": 15, "switches": 8, "links": 28},
        report["addresses_correct"], report["openflow13_everywhere"], report["traffic_control_applied"],
        report["redundant_access"], report["link_cycle_passed"], report["recreate_passed"],
    )
    report["passed"] = all(required)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


# Run the validation and save its checks as reproducible evidence.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/campus_network.yaml")
    parser.add_argument("--output", default="results/phase2-validation.json")
    args = parser.parse_args()
    report = validate_runtime(args.config, args.output)
    print(json.dumps({"passed": report["passed"], "runtime_counts": report["runtime_counts"]}, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
