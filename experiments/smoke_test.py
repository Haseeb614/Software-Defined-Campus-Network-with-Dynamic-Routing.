#!/usr/bin/env python3
"""Run practical Phase 1 dataplane and controller validation."""

from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx
from mininet.link import TCLink
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import Topo


# Build a small Mininet network to check the controller connection and basic packet forwarding.
class SmokeTopo(Topo):
    def build(self) -> None:
        switch = self.addSwitch("s1", protocols="OpenFlow13")
        self.addLink(self.addHost("h1"), switch)
        self.addLink(self.addHost("h2"), switch)


# Start the smoke topology, verify reachability and tear down the temporary network.
def run() -> dict:
    result_dir = Path("results")
    result_dir.mkdir(exist_ok=True)
    net = Mininet(
        topo=SmokeTopo(),
        controller=None,
        switch=OVSSwitch,
        link=TCLink,
        autoSetMacs=True,
    )
    net.addController(
        "c0", controller=RemoteController, ip="127.0.0.1", port=6653
    )
    report: dict = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "networkx_version": nx.__version__,
    }
    try:
        net.start()
        time.sleep(2)
        h1, h2 = net.get("h1", "h2")
        switch = net.get("s1")
        report["ping_loss_percent"] = net.ping([h1, h2])

        controller_state = ""
        for _ in range(20):
            controller_state = switch.cmd(
                "ovs-vsctl --data=bare --no-heading "
                "--columns=is_connected list Controller"
            ).strip()
            if "true" in controller_state.lower().split():
                break
            time.sleep(0.25)
        report["controller_state"] = controller_state
        report["controller_connected"] = (
            "true" in controller_state.lower().split()
        )

        h2.cmd("pkill -f 'iperf3 -s' >/dev/null 2>&1 || true")
        iperf_server = h2.popen(
            ["iperf3", "-s", "-1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.5)
        iperf_raw = h1.cmd(f"iperf3 -c {h2.IP()} -t 3 -J")
        iperf_server.wait(timeout=10)
        try:
            iperf = json.loads(iperf_raw)
            report["iperf_bits_per_second"] = iperf["end"]["sum_received"][
                "bits_per_second"
            ]
            (result_dir / "iperf3.json").write_text(
                json.dumps(iperf, indent=2), encoding="utf-8"
            )
        except (json.JSONDecodeError, KeyError):
            report["iperf_error"] = iperf_raw

        flows = switch.cmd("ovs-ofctl -O OpenFlow13 dump-flows s1")
        (result_dir / "openflow13-flows.txt").write_text(
            flows, encoding="utf-8"
        )
        report["flow_entry_count"] = sum(
            1 for line in flows.splitlines() if "actions=" in line
        )

        graph = nx.path_graph(["h1", "s1", "h2"])
        report["networkx_shortest_path"] = nx.shortest_path(graph, "h1", "h2")
    finally:
        net.stop()

    report["passed"] = all(
        [
            report.get("controller_connected") is True,
            report.get("ping_loss_percent") == 0.0,
            report.get("iperf_bits_per_second", 0) > 0,
            report.get("flow_entry_count", 0) >= 3,
            report.get("networkx_shortest_path") == ["h1", "s1", "h2"],
        ]
    )
    (result_dir / "smoke-report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    raise SystemExit(0 if run()["passed"] else 1)

