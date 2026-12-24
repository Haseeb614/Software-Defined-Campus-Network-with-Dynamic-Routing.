"""Bounded practical validation of dynamic routing and active recovery."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from topology.config_loader import load_yaml
from topology.network_builder import build_network


# Read the snapshot containing discovered inventory, routes and link utilization.
def state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


# Use a bounded wait so missing telemetry or an unreachable path is reported rather than hanging
# the run.
def wait_for(path: Path, predicate, timeout: float, description: str) -> dict:
    deadline = time.monotonic() + timeout
    latest = {}
    while time.monotonic() < deadline:
        latest = state(path)
        if predicate(latest):
            return latest
        time.sleep(0.25)
    raise TimeoutError(f"timed out waiting for {description}")


# Look up one directed source-to-destination route in the snapshot.
def route(snapshot: dict, source: str, destination: str) -> dict | None:
    return next(
        (item for item in snapshot.get("active_paths", []) if item["source_ip"] == source and item["destination_ip"] == destination),
        None,
    )


# Record before-and-after paths and check receiver reachability after a controlled link failure.
def run(config_path: str, state_path: str, output_path: str) -> dict:
    config = load_yaml(config_path)
    runtime = Path(state_path)
    network = build_network(config)
    report: dict[str, object] = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "policy": "dynamic"}
    try:
        network.start()
        snapshot = wait_for(
            runtime,
            lambda item: item.get("network", {}).get("counts", {}).get("connected_switches") == 8
            and item.get("network", {}).get("counts", {}).get("discovered_directed_links") == 26,
            30,
            "dynamic controller discovery",
        )
        for host in network.hosts:
            host.cmd("ping -c 1 -W 1 10.0.0.254 >/dev/null 2>&1 &")
        snapshot = wait_for(
            runtime,
            lambda item: item.get("network", {}).get("counts", {}).get("discovered_hosts") == 15,
            15,
            "dynamic host discovery",
        )
        source, destination = network.get("h1"), network.get("h13")
        source.cmd(f"ping -c 4 -W 1 {destination.IP()} >/dev/null 2>&1")
        snapshot = wait_for(runtime, lambda item: route(item, source.IP(), destination.IP()) is not None, 8, "dynamic route installation")
        initial = route(snapshot, source.IP(), destination.IP())
        report["discovery_counts"] = snapshot["network"]["counts"]
        report["initial_path"] = initial["path"]
        report["initial_cost"] = initial["cost"]
        report["live_telemetry_samples"] = sum(
            1 for link in snapshot.get("network", {}).get("links", []) if link.get("last_telemetry") is not None
        )
        report["initial_link_utilizations"] = {
            f"{link['source']}-{link['destination']}": link.get("smoothed_utilization")
            for link in snapshot.get("network", {}).get("links", [])
            if link.get("smoothed_utilization") is not None
        }

        failed = (initial["path"][0], initial["path"][1])
        failures = (f"s{failed[0]}", f"s{failed[1]}")
        before_failure = time.monotonic()
        network.configLinkStatus(*failures, "down")
        snapshot = wait_for(
            runtime,
            lambda item: not any(
                link["source"] == failed[0] and link["destination"] == failed[1]
                for link in item.get("network", {}).get("links", [])
            ),
            12,
            "operational link removal",
        )
        snapshot = wait_for(
            runtime,
            lambda item: (route(item, source.IP(), destination.IP()) or {}).get("path") not in (None, initial["path"]),
            12,
            "dynamic active-route recovery",
        )
        replacement = route(snapshot, source.IP(), destination.IP())
        recovery_seconds = time.monotonic() - before_failure
        loss = float(network.ping([source, destination], timeout="2"))
        network.configLinkStatus(*failures, "up")
        restored = wait_for(
            runtime,
            lambda item: any(
                link["source"] == failed[0] and link["destination"] == failed[1]
                for link in item.get("network", {}).get("links", [])
            ),
            20,
            "operational link restoration",
        )
        report["failure_recovery"] = {
            "failed_link": list(failed),
            "previous_path": initial["path"],
            "replacement_path": replacement["path"],
            "recovery_seconds": recovery_seconds,
            "post_recovery_ping_loss_percent": loss,
        }
        report["restored_directed_link"] = any(
            link["source"] == failed[0] and link["destination"] == failed[1]
            for link in restored.get("network", {}).get("links", [])
        )
        report["passed"] = all(
            (
                report["discovery_counts"] == {"connected_switches": 8, "discovered_directed_links": 26, "discovered_hosts": 15},
                report["live_telemetry_samples"] >= 13,
                replacement["path"] != initial["path"],
                loss == 0.0,
                report["restored_directed_link"],
            )
        )
    finally:
        network.stop()
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


# Run the requested validation and write the structured experiment evidence.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/campus_network.yaml")
    parser.add_argument("--state", default="results/runtime-state.json")
    parser.add_argument("--output", default="results/phase4-dynamic-validation.json")
    args = parser.parse_args()
    report = run(args.config, args.state, args.output)
    print(json.dumps(report, indent=2))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
