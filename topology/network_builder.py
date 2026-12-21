"""Build and operate a Mininet network entirely from YAML configuration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from mininet.cli import CLI
from mininet.link import TCLink
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import Topo

from topology.config_loader import load_yaml
from topology.topology_validator import validate_topology


class ConfiguredTopology(Topo):
    def build(self, config: dict[str, Any]) -> None:
        defaults = config.get("defaults", {})
        for switch in config["switches"]:
            self.addSwitch(switch["name"], dpid=str(switch["dpid"]), protocols="OpenFlow13")
        for host in config["hosts"]:
            self.addHost(host["name"], ip=host["ip"], mac=host["mac"])
        for link in config["links"]:
            self.addLink(
                link["a"], link["b"],
                port1=int(link["a_port"]), port2=int(link["b_port"]),
                cls=TCLink,
                bw=float(link["bandwidth_mbps"]),
                delay=f"{float(link['delay_ms']):g}ms",
                loss=float(link.get("loss_percent", defaults.get("loss_percent", 0))),
                max_queue_size=int(link.get("queue_packets", defaults["queue_packets"])),
                use_htb=True,
            )


def build_network(config: dict[str, Any], *, wait_connected: bool = True) -> Mininet:
    validate_topology(config)
    controller = config["controller"]
    return Mininet(
        topo=ConfiguredTopology(config=config),
        controller=lambda name: RemoteController(name, ip=controller["address"], port=int(controller["port"])),
        switch=OVSSwitch,
        link=TCLink,
        autoSetMacs=False,
        autoStaticArp=False,
        waitConnected=wait_connected,
    )


def export_intended(config: dict[str, Any], destination: Path) -> None:
    payload = {
        "name": config.get("name"),
        "controller": config["controller"],
        "switches": config["switches"],
        "hosts": config["hosts"],
        "links": config["links"],
        "validation": validate_topology(config),
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/campus_network.yaml")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--export")
    parser.add_argument("--no-cli", action="store_true")
    args = parser.parse_args()
    from topology.config_loader import campus_profile
    config = campus_profile(args.config)
    summary = validate_topology(config, require_campus=Path(args.config).name == "campus_network.yaml")
    print(json.dumps(summary, sort_keys=True))
    if args.export:
        export_intended(config, Path(args.export))
    if args.validate_only:
        return 0
    network = build_network(config)
    try:
        network.start()
        if not args.no_cli:
            if config.get("name") == "campus-studio":
                from experiments.studio import serve
                with serve(network):
                    CLI(network)
            else:
                CLI(network)
    finally:
        network.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
