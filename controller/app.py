"""Central OS-Ken OpenFlow 1.3 campus controller."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from os_ken.base import app_manager
from os_ken.controller import ofp_event
from os_ken.controller.handler import CONFIG_DISPATCHER, DEAD_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from os_ken.lib import hub
from os_ken.ofproto import ofproto_v1_3
from os_ken.topology import event as topology_event

from controller.discovery import link_from_osken
from controller.flow_manager import FlowManager
from controller.network_state import NetworkState
from controller.packet_handler import PacketHandler
from monitoring.event_store import EventStore
from monitoring.port_monitor import PortMonitor
from routing.baseline import BaselinePolicy, ManualPolicy
from routing.cost_model import DynamicCostConfig
from routing.dynamic import DynamicPolicy
from routing.route_manager import ActiveRouteManager
from topology.config_loader import project_config
from topology.topology_validator import validate_topology


# OS-Ken dispatches switch events here. The routing modules choose paths and the flow manager
# converts each choice into OpenFlow rules.
class CampusController(app_manager.OSKenApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    # Load one topology profile for both discovery validation and route computation. The shared
    # state holds only the switches and links that the controller has observed.
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        root = Path(os.environ.get("CAMPUS_ROOT", Path.cwd())).resolve()
        config = project_config(root)
        validate_topology(config["topology"], require_campus=Path(root / "configs/campus_network.yaml").exists())
        policy_name = os.environ.get("CAMPUS_POLICY", config["routing"].get("active_policy", "baseline")).lower()
        if policy_name in ("dynamic", "baseline"):
            dynamic = config["routing"]["dynamic"]
            weights = dynamic["weights"]
            policy = DynamicPolicy(
                DynamicCostConfig(
                    hop_weight=float(weights["hop"]),
                    delay_weight=float(weights["delay"]),
                    bandwidth_weight=float(weights["inverse_bandwidth"]),
                    congestion_weight=float(weights["congestion"]),
                    reference_delay_ms=float(dynamic["reference_delay_ms"]),
                    reference_bandwidth_mbps=float(dynamic["reference_bandwidth_mbps"]),
                    epsilon=float(dynamic["epsilon"]),
                    stale_penalty=float(dynamic["stale_penalty"]),
                )
            )
        else:
            raise ValueError(f"unsupported CAMPUS_POLICY {policy_name!r}")
        self.policies = {"dynamic": policy, "baseline": BaselinePolicy(config["routing"]["baseline"]["link_cost"])}
        for core in (1, 2, 3):
            manual = ManualPolicy(core)
            self.policies[manual.name] = manual
        policy = self.policies[policy_name]
        self.mode_file = root / "logs/studio-mode"
        self.mode_version = time.time_ns()
        self.policy_name = policy_name
        self.interval = float(config["monitoring"]["interval_seconds"])
        self.state = NetworkState(config["topology"])
        self.event_store = EventStore(root / "logs/events.jsonl", root / "results/runtime-state.json")
        self.flows = FlowManager(self.state, config["routing"]["flow"])
        self.routes = ActiveRouteManager(self.state, policy, self.flows, self.event_store, config["routing"])
        self.packets = PacketHandler(self.state, self.flows, self.routes, self.event_store)
        self.port_monitor = PortMonitor(self.state, config["monitoring"])
        self.started_at = time.monotonic()
        self.event_store.emit("controller_started", active_policy=policy_name)
        self.monitor_thread = hub.spawn(self._monitor_loop)

    # A priority-zero rule sends unmatched frames to the controller. Installed IPv4 rules have
    # higher priority, so their packets stay in the switch data plane.
    def _table_miss(self, datapath: Any) -> None:
        parser, ofproto = datapath.ofproto_parser, datapath.ofproto
        datapath.send_msg(parser.OFPSetConfig(datapath, ofproto.OFPC_FRAG_NORMAL, ofproto.OFPCML_NO_BUFFER))
        controller_action = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
        datapath.send_msg(
            parser.OFPFlowMod(
                datapath=datapath,
                priority=0,
                match=parser.OFPMatch(),
                instructions=[parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, controller_action)],
            )
        )
        datapath.send_msg(
            parser.OFPFlowMod(
                datapath=datapath,
                priority=5,
                match=parser.OFPMatch(eth_type=0x86DD),
                instructions=[],
            )
        )

    # When a switch connects, register its datapath and install the initial table-miss behavior
    # before processing host traffic.
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features(self, event: Any) -> None:
        datapath = event.msg.datapath
        self.state.connect_switch(datapath)
        self._table_miss(datapath)
        self.event_store.emit("switch_connected", active_policy=self.policy_name, dpid=datapath.id)

    # A disconnected datapath invalidates every path that uses it. Reconsider affected routes
    # immediately, as for a physical link failure.
    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def state_change(self, event: Any) -> None:
        datapath = event.datapath
        if event.state == MAIN_DISPATCHER:
            self.state.connect_switch(datapath)
        elif event.state == DEAD_DISPATCHER:
            affected = self.state.disconnect_switch(datapath.id)
            self.event_store.emit("switch_disconnected", active_policy=self.policy_name, dpid=datapath.id, affected_links=affected)
            self.routes.reconsider("switch-failure", failure=True)

    # OS-Ken learned the directed adjacency from LLDP. Accept it only when the switch IDs and port
    # numbers match the intended topology.
    @set_ev_cls(topology_event.EventLinkAdd)
    def link_add(self, event: Any) -> None:
        link = link_from_osken(event.link)
        accepted = self.state.add_link(link.source, link.destination, link.source_port, link.destination_port)
        if accepted and self.routes.pending:
            self.routes.retry_disconnected()
        self.event_store.emit(
            "link_added" if accepted else "unexpected_link_rejected",
            active_policy=self.policy_name,
            source=link.source,
            destination=link.destination,
            source_port=link.source_port,
            destination_port=link.destination_port,
        )

    # Remove one discovered direction from the graph. Mark it failed before recomputing routes so
    # the path search cannot reuse it.
    @set_ev_cls(topology_event.EventLinkDelete)
    def link_delete(self, event: Any) -> None:
        link = link_from_osken(event.link)
        edge = (link.source, link.destination)
        self.port_monitor.detector.failed(edge)
        if self.state.remove_link(*edge):
            self.event_store.emit("link_failed", active_policy=self.policy_name, affected_links=[edge], reason="lldp-link-delete")
            self.routes.reconsider("link-failure", edge, failure=True)

    # Port-down messages can arrive before LLDP expires. Remove both directed edges attached to
    # that port so failover can begin promptly.
    @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
    def port_status(self, event: Any) -> None:
        message = event.msg
        ofproto = message.datapath.ofproto
        down = message.reason == ofproto.OFPPR_DELETE or bool(message.desc.state & ofproto.OFPPS_LINK_DOWN)
        if down:
            affected = self.state.remove_port_links(message.datapath.id, message.desc.port_no)
            for edge in affected:
                self.port_monitor.detector.failed(edge)
                self.routes.reconsider("port-down", edge, failure=True)
            self.event_store.emit(
                "port_down", active_policy=self.policy_name, dpid=message.datapath.id,
                port=message.desc.port_no, affected_links=affected,
            )

    # The switch forwards unmatched packets to this handler. Keep packet parsing and first-packet
    # forwarding in PacketHandler.
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in(self, event: Any) -> None:
        try:
            self.packets.handle(event.msg)
        except Exception:
            self.logger.exception("packet processing failed")

    # Map each transmit counter to one directed link. Congestion policy runs on a confirmed health
    # transition so isolated spikes do not trigger changes.
    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_reply(self, event: Any) -> None:
        dpid = event.msg.datapath.id
        for statistic in event.msg.body:
            if statistic.port_no > event.msg.datapath.ofproto.OFPP_MAX:
                continue
            # Replies may queue while the controller is busy. Port age travels
            # with the counters and is independent of reply processing time.
            age = None
            if statistic.duration_sec < 0xffffffff and statistic.duration_nsec < 1_000_000_000:
                age = statistic.duration_sec + statistic.duration_nsec / 1e9
            sample = self.port_monitor.process(dpid, statistic.port_no, statistic.tx_bytes, port_age=age)
            if sample and sample["transition"]:
                previous, current = sample["transition"]
                link = sample["link"]
                self.event_store.emit(
                    "link_health_changed", active_policy=self.policy_name, affected_links=[link],
                    previous_state=previous, new_state=current,
                    utilization=sample["smoothed_utilization"],
                )
                # Review routes when the detector confirms a transition. Most telemetry samples
                # update statistics only.
                if current in {"congested", "severely_congested"}:
                    self.routes.reconsider("confirmed-congestion", link)

    # Write switch rule-installation errors into the same event log used to trace discovery and
    # rerouting.
    @set_ev_cls(ofp_event.EventOFPErrorMsg, [CONFIG_DISPATCHER, MAIN_DISPATCHER])
    def openflow_error(self, event: Any) -> None:
        message = event.msg
        self.event_store.emit(
            "openflow_error", active_policy=self.policy_name, dpid=message.datapath.id,
            error_type=message.type, error_code=message.code,
        )

    # Poll counters on a timer and publish controller snapshots for the local dashboard. A
    # separate request file carries operator policy changes.
    def _monitor_loop(self) -> None:
        studio = os.getenv("CAMPUS_PROFILE") == "studio"
        next_poll = 0.0
        while True:
            switched = False
            if studio and self.mode_file.exists():
                version = self.mode_file.stat().st_mtime_ns
                if version > self.mode_version:
                    requested = self.mode_file.read_text().strip()
                    if requested in self.policies and requested != self.policy_name:
                        self.policy_name = requested
                        self.routes.policy = self.policies[requested]
                        self.routes.reconsider("operator", failure=True)
                        switched = True
                    self.mode_version = version
            if time.monotonic() >= next_poll:
                next_poll = time.monotonic() + self.interval
                for datapath in list(self.state.datapaths.values()):
                    parser = datapath.ofproto_parser
                    # Request cumulative transmit counters from every connected switch rather than
                    # inferring load from configured send rates.
                    datapath.send_msg(parser.OFPPortStatsRequest(datapath, 0, datapath.ofproto.OFPP_ANY))
                for link in self.port_monitor.mark_stale():
                    self.event_store.emit("telemetry_stale", active_policy=self.policy_name, affected_links=[link])
            elif not switched:
                hub.sleep(min(0.1, self.interval))
                continue
            self.event_store.publish(
                {
                    "controller": {
                        "healthy": True,
                        "active_policy": self.policy_name,
                        "uptime_seconds": time.monotonic() - self.started_at,
                    },
                    "network": self.state.serialize(),
                    "active_paths": self.routes.serialize(),
                    "recent_events": list(self.event_store.history)[-100:],
                }
            )
            hub.sleep(min(0.1, self.interval) if studio else self.interval)
