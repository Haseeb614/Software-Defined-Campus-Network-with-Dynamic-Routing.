"""Full-campus baseline-controller integration validation."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import networkx as nx

from topology.config_loader import load_yaml
from topology.network_builder import build_network


# Poll until runtime state provides the evidence required by the next forwarding check.
def wait_for(predicate: Callable[[], bool], timeout: float, description: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.25)
    raise TimeoutError(f"timed out waiting for {description}")


# Read the controller's current JSON snapshot.
def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


# Use Open vSwitch's flow-table inspection to cross-check the controller's routes against
# installed rules.
def flow_dump(switches: list[str]) -> tuple[int, str]:
    sections = []
    count = 0
    for switch in switches:
        output = subprocess.check_output(["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", switch], text=True)
        sections.append(f"### {switch}\n{output}")
        count += sum(1 for line in output.splitlines() if "cookie=0xca4d" in line)
    return count, "\n".join(sections)


# Build a graph from the intended switch links for the reference route calculation.
def configured_switch_graph(config: dict) -> nx.Graph:
    graph = nx.Graph()
    graph.add_nodes_from(int(item["dpid"], 16) for item in config["switches"])
    switch_names = {item["name"]: int(item["dpid"], 16) for item in config["switches"]}
    for link in config["links"]:
        if link["a"] in switch_names and link["b"] in switch_names:
            graph.add_edge(switch_names[link["a"]], switch_names[link["b"]])
    return graph


# Validate observed forwarding paths and switch rule installation against the configured topology.
def run(config_path: str, state_path: str, output_path: str) -> dict:
    config = load_yaml(config_path)
    runtime_path = Path(state_path)
    network = build_network(config)
    report: dict[str, object] = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "policy": "baseline"}
    try:
        network.start()
        wait_for(
            lambda: load_state(runtime_path).get("network", {}).get("counts", {}).get("connected_switches") == 8,
            20,
            "eight controller sessions",
        )
        wait_for(
            lambda: load_state(runtime_path).get("network", {}).get("counts", {}).get("discovered_directed_links") == 26,
            30,
            "26 directed LLDP adjacencies",
        )

        for host in network.hosts:
            host.cmd("ping -c 1 -W 1 10.0.0.254 >/dev/null 2>&1 &")
        wait_for(
            lambda: load_state(runtime_path).get("network", {}).get("counts", {}).get("discovered_hosts") == 15,
            15,
            "15 live host attachments",
        )
        loss = float(network.pingAll(timeout="2"))
        state = load_state(runtime_path)
        report["discovery_counts"] = state["network"]["counts"]
        report["full_mesh_unique_pairs"] = 105
        report["full_mesh_loss_percent"] = loss

        switch_names = [switch.name for switch in network.switches]
        first_count, first_dump = flow_dump(switch_names)
        for source, destination in (("h1", "h15"), ("h4", "h13"), ("h7", "h10"), ("h2", "h11")):
            network.get(source).cmd(f"ping -c 2 -W 1 {network.get(destination).IP()} >/dev/null")
        second_count, second_dump = flow_dump(switch_names)
        report["owned_flow_entries_before_repeat"] = first_count
        report["owned_flow_entries_after_repeat"] = second_count
        report["bounded_rule_growth"] = second_count <= first_count + 24

        graph = configured_switch_graph(config)
        paths = state.get("active_paths", [])
        report["active_route_count"] = len(paths)
        report["all_recorded_paths_shortest"] = all(
            len(item["path"]) - 1 == nx.shortest_path_length(graph, item["path"][0], item["path"][-1])
            for item in paths
        )

        source, destination = network.get("h1"), network.get("h13")
        source.cmd(f"ping -c 2 -W 1 {destination.IP()} >/dev/null")
        wait_for(
            lambda: any(
                item["source_ip"] == source.IP() and item["destination_ip"] == destination.IP()
                for item in load_state(runtime_path).get("active_paths", [])
            ),
            5,
            "audited h1-to-h13 route",
        )
        old_route = next(
            item for item in load_state(runtime_path)["active_paths"]
            if item["source_ip"] == source.IP() and item["destination_ip"] == destination.IP()
        )
        network.configLinkStatus("s4", "s2", "down")
        wait_for(
            lambda: not any(
                link["source"] == 4 and link["destination"] == 2
                for link in load_state(runtime_path).get("network", {}).get("links", [])
            ),
            10,
            "s4-s2 operational removal",
        )
        wait_for(
            lambda: any(
                item["source_ip"] == source.IP() and item["destination_ip"] == destination.IP()
                and item["path"] != old_route["path"]
                for item in load_state(runtime_path).get("active_paths", [])
            ),
            10,
            "baseline failure reroute",
        )
        new_route = next(
            item for item in load_state(runtime_path)["active_paths"]
            if item["source_ip"] == source.IP() and item["destination_ip"] == destination.IP()
        )
        failure_loss = float(network.ping([source, destination], timeout="2"))
        report["failure_recovery"] = {
            "failed_link": [4, 2],
            "previous_path": old_route["path"],
            "replacement_path": new_route["path"],
            "post_recovery_ping_loss_percent": failure_loss,
        }
        network.configLinkStatus("s4", "s2", "up")
        wait_for(
            lambda: any(
                link["source"] == 4 and link["destination"] == 2
                for link in load_state(runtime_path).get("network", {}).get("links", [])
            ),
            20,
            "s4-s2 LLDP restoration",
        )
        report["restored_ping_loss_percent"] = float(network.ping([source, destination], timeout="2"))
        Path("results/phase3-openflow-flows.txt").write_text(second_dump, encoding="utf-8")

        report["passed"] = all(
            (
                report["discovery_counts"] == {"connected_switches": 8, "discovered_directed_links": 26, "discovered_hosts": 15},
                loss == 0.0,
                first_count > 0,
                report["bounded_rule_growth"],
                report["all_recorded_paths_shortest"],
                failure_loss == 0.0,
                report["restored_ping_loss_percent"] == 0.0,
            )
        )
    finally:
        network.stop()
    destination_path = Path(output_path)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    destination_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


# Parse the validation arguments and write the run result.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/campus_network.yaml")
    parser.add_argument("--state", default="results/runtime-state.json")
    parser.add_argument("--output", default="results/phase3-validation.json")
    args = parser.parse_args()
    result = run(args.config, args.state, args.output)
    print(json.dumps(result, indent=2))
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
