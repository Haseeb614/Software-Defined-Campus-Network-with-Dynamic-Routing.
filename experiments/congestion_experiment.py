"""Real bounded congestion experiment for the dynamic routing policy."""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from experiments.traffic_manager import TrafficManager
from topology.config_loader import load_yaml
from topology.network_builder import build_network


def read_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def wait_for(path: Path, predicate, timeout: float, label: str) -> dict:
    deadline = time.monotonic() + timeout
    latest: dict = {}
    while time.monotonic() < deadline:
        latest = read_state(path)
        if predicate(latest):
            return latest
        time.sleep(0.2)
    raise TimeoutError(f"timed out waiting for {label}")


def find_route(snapshot: dict, source: str, destination: str) -> dict | None:
    return next(
        (
            item for item in snapshot.get("active_paths", [])
            if item["source_ip"] == source and item["destination_ip"] == destination
        ),
        None,
    )


def parse_loss(path: str) -> float | None:
    try:
        content = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"([0-9.]+)% packet loss", content)
    return float(match.group(1)) if match else None


def run(config_path: str, state_path: str, output_path: str, duration: int = 8) -> dict:
    config = load_yaml(config_path)
    state_file = Path(state_path)
    output_directory = Path(output_path).with_suffix("")
    network = build_network(config)
    traffic = TrafficManager(network, output_directory)
    report: dict = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "policy": "dynamic",
        "offered_rate": "45M",
        "duration_seconds": duration,
    }
    foreground = None
    congestion = None
    try:
        network.start()
        snapshot = wait_for(
            state_file,
            lambda item: item.get("network", {}).get("counts", {}).get("discovered_directed_links") == 26,
            30,
            "topology discovery",
        )
        for host in network.hosts:
            host.cmd("ping -c 1 -W 1 10.0.0.1 >/dev/null 2>&1")
        wait_for(
            state_file,
            lambda item: item.get("network", {}).get("counts", {}).get("discovered_hosts") == 15,
            15,
            "host discovery",
        )
        foreground = traffic.start_ping("h1", "h13", interval=0.05, count=max(200, duration * 30))
        source, destination = network.get("h1"), network.get("h13")
        snapshot = wait_for(
            state_file,
            lambda item: find_route(item, source.IP(), destination.IP()) is not None,
            8,
            "foreground route installation",
        )
        initial_route = find_route(snapshot, source.IP(), destination.IP())
        report["initial_path"] = initial_route["path"]
        report["initial_cost"] = initial_route["cost"]
        background = traffic.start_udp("h2", "h14", "45M", duration, 5301)
        max_utilization = 0.0
        health_states: set[str] = set()
        route_change = None
        route_change_time = None
        monitor_until = time.monotonic() + duration + 8
        while time.monotonic() < monitor_until:
            traffic.refresh()
            snapshot = read_state(state_file)
            for link in snapshot.get("network", {}).get("links", []):
                utilization = link.get("smoothed_utilization")
                if utilization is not None:
                    max_utilization = max(max_utilization, float(utilization))
                if link.get("source") == 4 and link.get("destination") == 2:
                    health_states.add(str(link.get("health", "unknown")))
            current = find_route(snapshot, source.IP(), destination.IP())
            if current and current["path"] != initial_route["path"] and route_change is None:
                route_change = current
                route_change_time = time.monotonic()
            if background.session_id in traffic.sessions and not traffic.sessions[background.session_id].running:
                break
            time.sleep(0.2)
        traffic.stop(background.session_id)
        traffic.wait(foreground.session_id, timeout=duration + 5)
        report["iperf_bps"] = read_state(Path(background.output_path)).get("end", {}).get("sum", {}).get("bits_per_second")
        report.update(
            max_observed_utilization=max_utilization,
            observed_link_health=sorted(health_states),
            congestion_detected=bool({"congested", "severely_congested"} & health_states),
            route_changed=route_change is not None,
            congestion_path=route_change["path"] if route_change else None,
            congestion_cost=route_change["cost"] if route_change else None,
            reroute_seconds=(route_change_time - background.started_at) if route_change_time else None,
            foreground_packet_loss_percent=parse_loss(foreground.output_path),
            background_udp=traffic.sessions[background.session_id].__dict__,
        )
        report["passed"] = all(
            (
                max_utilization >= float(config.get("monitoring", {}).get("congestion_threshold", 0.80)),
                report["congestion_detected"],
                report["route_changed"],
                report["foreground_packet_loss_percent"] == 0,
                background.exit_codes == [0, 0],
                bool(report["iperf_bps"]),
            )
        )
    except Exception as exc:
        report["passed"] = False
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        traffic.stop_all()
        report["active_pids_after_cleanup"] = traffic.active_pids()
        network.stop()
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/campus_network.yaml")
    parser.add_argument("--state", default="results/runtime-state.json")
    parser.add_argument("--output", default="results/congestion-experiment.json")
    parser.add_argument("--duration", type=int, default=8)
    args = parser.parse_args()
    report = run(args.config, args.state, args.output, args.duration)
    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
