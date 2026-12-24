"""Thread-safe intended, discovered, and operational network state."""

from __future__ import annotations

import ipaddress
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any

import networkx as nx


# A learned host record ties an IP and MAC address to the switch and port where its frames
# arrived.
@dataclass
class HostAttachment:
    name: str
    mac: str
    ip: str
    segment: str
    dpid: int
    port: int
    last_seen: float


class NetworkState:
    # Keep intended topology metadata separate from the operational graph. A configured edge
    # becomes usable only after its LLDP discovery is accepted.
    def __init__(self, topology: dict[str, Any]) -> None:
        self._lock = threading.RLock()
        self.graph = nx.DiGraph()
        self.datapaths: dict[int, Any] = {}
        self.hosts_by_mac: dict[str, HostAttachment] = {}
        self.hosts_by_ip: dict[str, HostAttachment] = {}
        self.switches = {int(item["dpid"], 16): item for item in topology["switches"]}
        self.switch_name_to_dpid = {item["name"]: int(item["dpid"], 16) for item in topology["switches"]}
        self.configured_hosts_by_mac: dict[str, dict[str, Any]] = {}
        self.configured_hosts_by_ip: dict[str, dict[str, Any]] = {}
        self.host_facing_ports: dict[tuple[int, int], dict[str, Any]] = {}
        for host in topology["hosts"]:
            item = dict(host)
            item["ip"] = str(ipaddress.ip_interface(item["ip"]).ip)
            item["mac"] = item["mac"].lower()
            self.configured_hosts_by_mac[item["mac"]] = item
            self.configured_hosts_by_ip[item["ip"]] = item
            dpid = self.switch_name_to_dpid[item["switch"]]
            self.host_facing_ports[(dpid, int(item["switch_port"]))] = item

        defaults = topology.get("defaults", {})
        self.intended_edges: dict[tuple[int, int], dict[str, Any]] = {}
        for link in topology["links"]:
            if link["a"] not in self.switch_name_to_dpid or link["b"] not in self.switch_name_to_dpid:
                continue
            a, b = self.switch_name_to_dpid[link["a"]], self.switch_name_to_dpid[link["b"]]
            common = {
                "bandwidth_mbps": float(link["bandwidth_mbps"]),
                "delay_ms": float(link["delay_ms"]),
                "loss_percent": float(link.get("loss_percent", defaults.get("loss_percent", 0))),
                "queue_packets": int(link.get("queue_packets", defaults.get("queue_packets", 1000))),
                "kind": link.get("kind", "inter-switch"),
            }
            self.intended_edges[(a, b)] = {**common, "src_port": int(link["a_port"]), "dst_port": int(link["b_port"])}
            self.intended_edges[(b, a)] = {**common, "src_port": int(link["b_port"]), "dst_port": int(link["a_port"])}

    # Record the datapath used to send OpenFlow messages and ensure its switch node is present in
    # the graph.
    def connect_switch(self, datapath: Any) -> None:
        with self._lock:
            self.datapaths[datapath.id] = datapath
            metadata = self.switches.get(datapath.id, {})
            self.graph.add_node(datapath.id, name=metadata.get("name", f"s{datapath.id}"), role=metadata.get("role", "unknown"), operational=True)

    # Discard the switch, linked edges and attached hosts, then return the affected edges for
    # failure processing.
    def disconnect_switch(self, dpid: int) -> list[tuple[int, int]]:
        with self._lock:
            affected = list(self.graph.in_edges(dpid)) + list(self.graph.out_edges(dpid)) if dpid in self.graph else []
            self.datapaths.pop(dpid, None)
            if dpid in self.graph:
                self.graph.remove_node(dpid)
            for mac, host in list(self.hosts_by_mac.items()):
                if host.dpid == dpid:
                    self.hosts_by_mac.pop(mac, None)
                    self.hosts_by_ip.pop(host.ip, None)
            return affected

    # Compare both endpoint ports with the intended map. New adjacencies begin with stale
    # telemetry until counters supply a useful rate.
    def add_link(self, source: int, destination: int, source_port: int, destination_port: int) -> bool:
        intended = self.intended_edges.get((source, destination))
        if intended is None or intended["src_port"] != source_port or intended["dst_port"] != destination_port:
            return False
        with self._lock:
            now = time.monotonic()
            prior = self.graph.get_edge_data(source, destination, {})
            self.graph.add_edge(
                source,
                destination,
                **intended,
                operational=True,
                health=prior.get("health", "unknown"),
                measured_rate_bps=prior.get("measured_rate_bps"),
                utilization=prior.get("utilization"),
                smoothed_utilization=prior.get("smoothed_utilization"),
                available_bps=prior.get("available_bps"),
                telemetry_stale=True,
                last_telemetry=None,
                discovered_at=now,
            )
            return True

    # Remove only the specified direction so path calculation reflects the observed failure.
    def remove_link(self, source: int, destination: int) -> bool:
        with self._lock:
            if self.graph.has_edge(source, destination):
                self.graph.remove_edge(source, destination)
                return True
            return False

    # Find every incoming or outgoing edge on the affected switch port before deleting them from
    # the graph.
    def remove_port_links(self, dpid: int, port: int) -> list[tuple[int, int]]:
        with self._lock:
            affected = [
                (source, destination)
                for source, destination, data in self.graph.edges(data=True)
                if (source == dpid and data.get("src_port") == port)
                or (destination == dpid and data.get("dst_port") == port)
            ]
            self.graph.remove_edges_from(affected)
            return affected

    # Learn only configured MAC/IP pairs arriving on host-facing ports. This prevents a forwarded
    # packet on a core link from being mistaken for a new attachment.
    def learn_host(self, mac: str, ip: str | None, dpid: int, port: int) -> HostAttachment | None:
        mac = mac.lower()
        configured = self.configured_hosts_by_mac.get(mac)
        if configured is None or (dpid, port) not in self.host_facing_ports:
            return None
        learned_ip = ip or configured["ip"]
        if learned_ip != configured["ip"]:
            return None
        attachment = HostAttachment(
            configured["name"], mac, learned_ip, configured.get("segment", "unknown"), dpid, port, time.monotonic()
        )
        with self._lock:
            previous = self.hosts_by_mac.get(mac)
            if previous is not None:
                self.hosts_by_ip.pop(previous.ip, None)
            self.hosts_by_mac[mac] = attachment
            self.hosts_by_ip[learned_ip] = attachment
        return attachment

    # Copy the graph under a lock so routing can inspect a consistent view while telemetry and
    # discovery events continue updating shared state.
    def graph_snapshot(self) -> nx.DiGraph:
        with self._lock:
            return self.graph.copy(as_view=False)

    # The source port's transmit rate belongs to its outgoing direction. Publish rate, occupancy,
    # spare bandwidth and sample time together.
    def update_telemetry(
        self,
        dpid: int,
        port: int,
        rate_bps: float,
        utilization: float,
        smoothed: float,
        available_bps: float,
        timestamp: float,
    ) -> tuple[int, int] | None:
        with self._lock:
            for source, destination, data in self.graph.out_edges(dpid, data=True):
                if data.get("src_port") == port:
                    data.update(
                        measured_rate_bps=rate_bps,
                        utilization=utilization,
                        smoothed_utilization=smoothed,
                        available_bps=available_bps,
                        telemetry_stale=False,
                        last_telemetry=timestamp,
                    )
                    return source, destination
        return None

    # Store the congestion detector's health label beside the counters for display and route
    # selection.
    def set_link_health(self, link: tuple[int, int], health: str) -> None:
        with self._lock:
            if self.graph.has_edge(*link):
                self.graph.edges[link]["health"] = health

    # Expired measurements represent unknown load. Set the stale flag so the dashboard and cost
    # model can distinguish that case from a measured idle link.
    def mark_stale(self, now: float, stale_seconds: float) -> list[tuple[int, int]]:
        stale: list[tuple[int, int]] = []
        with self._lock:
            for source, destination, data in self.graph.edges(data=True):
                sample_time = data.get("last_telemetry")
                if sample_time is None or now - sample_time > stale_seconds:
                    if not data.get("telemetry_stale", True):
                        stale.append((source, destination))
                    data["telemetry_stale"] = True
                    if data.get("health") not in {"failed"}:
                        data["health"] = "unknown"
        return stale

    # Build the JSON-ready view of switches, directed links and host attachment information used
    # by the dashboard.
    def serialize(self) -> dict[str, Any]:
        with self._lock:
            links = []
            for source, destination, data in self.graph.edges(data=True):
                links.append({"source": source, "destination": destination, **dict(data)})
            switches = []
            for dpid, metadata in self.switches.items():
                switches.append({**metadata, "dpid_decimal": dpid, "connected": dpid in self.datapaths})
            learned_hosts = {host.mac: asdict(host) for host in self.hosts_by_mac.values()}
            hosts = []
            for mac, configured in self.configured_hosts_by_mac.items():
                dpid = self.switch_name_to_dpid[configured["switch"]]
                host = {
                    "name": configured["name"],
                    "mac": mac,
                    "ip": configured["ip"],
                    "segment": configured.get("segment", "unknown"),
                    "dpid": dpid,
                    "port": int(configured["switch_port"]),
                    "discovered": mac in learned_hosts,
                    "last_seen": learned_hosts.get(mac, {}).get("last_seen"),
                }
                hosts.append(host)
            return {
                "switches": sorted(switches, key=lambda item: item["dpid_decimal"]),
                "hosts": sorted(hosts, key=lambda item: item["name"]),
                "links": sorted(links, key=lambda item: (item["source"], item["destination"])),
                "counts": {
                    "connected_switches": len(self.datapaths),
                    "discovered_directed_links": self.graph.number_of_edges(),
                    "discovered_hosts": len(self.hosts_by_mac),
                },
            }
