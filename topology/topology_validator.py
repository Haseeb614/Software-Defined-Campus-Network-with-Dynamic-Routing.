"""Strict validation for intended campus topology data."""

from __future__ import annotations

import ipaddress
import re
from collections import Counter, defaultdict
from typing import Any

import networkx as nx

from topology.config_loader import ConfigurationError

MAC_RE = re.compile(r"^(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$")
DPID_RE = re.compile(r"^[0-9a-fA-F]{16}$")


def _duplicates(values: list[Any]) -> list[Any]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


# Check identifiers, ports and link endpoints before starting Mininet. Reject malformed or
# disconnected campus graphs early with a configuration error.
def validate_topology(config: dict[str, Any], *, require_campus: bool = False) -> dict[str, int]:
    errors: list[str] = []
    switches = config.get("switches")
    hosts = config.get("hosts")
    links = config.get("links")
    if not isinstance(switches, list) or not isinstance(hosts, list) or not isinstance(links, list):
        raise ConfigurationError("switches, hosts, and links must be lists")

    switch_names = [item.get("name") for item in switches if isinstance(item, dict)]
    host_names = [item.get("name") for item in hosts if isinstance(item, dict)]
    all_names = switch_names + host_names
    for duplicate in _duplicates(all_names):
        errors.append(f"duplicate device identifier: {duplicate}")
    known = set(all_names)

    dpids = [str(item.get("dpid", "")) for item in switches]
    for dpid in dpids:
        if not DPID_RE.fullmatch(dpid):
            errors.append(f"invalid datapath ID: {dpid!r}")
    for duplicate in _duplicates(dpids):
        errors.append(f"duplicate datapath ID: {duplicate}")

    ips: list[str] = []
    macs: list[str] = []
    assignments: dict[str, tuple[str, int]] = {}
    for host in hosts:
        try:
            ip = str(ipaddress.ip_interface(host["ip"]).ip)
        except (KeyError, ValueError) as exc:
            errors.append(f"invalid host IP for {host.get('name')}: {exc}")
            continue
        mac = str(host.get("mac", "")).lower()
        if not MAC_RE.fullmatch(mac):
            errors.append(f"invalid MAC for {host.get('name')}: {mac!r}")
        ips.append(ip)
        macs.append(mac)
        attachment = (host.get("switch"), host.get("switch_port"))
        assignments[host.get("name")] = attachment
        if attachment[0] not in switch_names or not isinstance(attachment[1], int):
            errors.append(f"invalid host assignment for {host.get('name')}: {attachment}")
    for duplicate in _duplicates(ips):
        errors.append(f"duplicate IP address: {duplicate}")
    for duplicate in _duplicates(macs):
        errors.append(f"duplicate MAC address: {duplicate}")

    endpoint_ports: set[tuple[str, int]] = set()
    graph = nx.Graph()
    graph.add_nodes_from(known)
    host_link_count = Counter()
    inter_switch = 0
    for index, link in enumerate(links):
        label = f"link[{index}]"
        a, b = link.get("a"), link.get("b")
        if a not in known or b not in known or a == b:
            errors.append(f"{label} has invalid endpoints {a!r}, {b!r}")
            continue
        try:
            a_port, b_port = int(link["a_port"]), int(link["b_port"])
            bandwidth = float(link["bandwidth_mbps"])
            delay = float(link["delay_ms"])
            loss = float(link.get("loss_percent", config.get("defaults", {}).get("loss_percent", 0)))
            queue = int(link.get("queue_packets", config.get("defaults", {}).get("queue_packets", 0)))
            if min(a_port, b_port) < 1 or bandwidth <= 0 or delay < 0 or not 0 <= loss < 100 or queue <= 0:
                raise ValueError("values outside supported range")
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"{label} has invalid link characteristics: {exc}")
            continue
        for endpoint in ((a, a_port), (b, b_port)):
            if endpoint in endpoint_ports:
                errors.append(f"duplicate port assignment: {endpoint[0]}:{endpoint[1]}")
            endpoint_ports.add(endpoint)
        graph.add_edge(a, b)
        if a in host_names:
            host_link_count[a] += 1
        if b in host_names:
            host_link_count[b] += 1
        if a in switch_names and b in switch_names:
            inter_switch += 1

        for host_name, (switch_name, switch_port) in assignments.items():
            if {a, b} == {host_name, switch_name}:
                actual_switch_port = b_port if b == switch_name else a_port
                if actual_switch_port != switch_port:
                    errors.append(f"host {host_name} assignment disagrees with link port")

    for host_name in host_names:
        if host_link_count[host_name] != 1:
            errors.append(f"host {host_name} must have exactly one link")
    if known and not nx.is_connected(graph):
        errors.append("topology is disconnected")

    access_uplinks: defaultdict[str, set[str]] = defaultdict(set)
    roles = {item["name"]: item.get("role") for item in switches}
    for link in links:
        a, b = link.get("a"), link.get("b")
        if roles.get(a) == "access" and roles.get(b) == "core":
            access_uplinks[a].add(b)
        if roles.get(b) == "access" and roles.get(a) == "core":
            access_uplinks[b].add(a)
    for name, role in roles.items():
        if role == "access" and len(access_uplinks[name]) < 2:
            errors.append(f"access switch {name} lacks two independent core uplinks")

    if require_campus:
        expected = (15, 7, 30, 15) if config.get("name") == "campus-studio" else (15, 8, 28, 13)
        actual = (len(hosts), len(switches), len(links), inter_switch)
        if actual != expected:
            errors.append(f"campus inventory {actual} does not match expected {expected}")
    if errors:
        raise ConfigurationError("invalid topology:\n- " + "\n- ".join(errors))
    return {"hosts": len(hosts), "switches": len(switches), "links": len(links), "inter_switch_links": inter_switch}
