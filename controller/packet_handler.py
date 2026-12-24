"""Loop-safe ARP handling and routed IPv4 first-packet processing."""

from __future__ import annotations

from typing import Any

from os_ken.lib.packet import arp, ethernet, ether_types, ipv4, packet

from controller.flow_manager import FlowManager
from controller.network_state import NetworkState
from monitoring.event_store import EventStore
from routing.route_manager import ActiveRouteManager


class PacketHandler:
    def __init__(
        self,
        state: NetworkState,
        flows: FlowManager,
        routes: ActiveRouteManager,
        events: EventStore,
    ) -> None:
        self.state = state
        self.flows = flows
        self.routes = routes
        self.events = events

    # Decode Ethernet and IPv4 or ARP headers. OS-Ken handles LLDP discovery separately, while
    # this handler learns endpoint locations from host traffic.
    def handle(self, message: Any) -> None:
        frame = packet.Packet(message.data)
        eth = frame.get_protocol(ethernet.ethernet)
        if eth is None or eth.ethertype == ether_types.ETH_TYPE_LLDP:
            return
        if eth.ethertype == ether_types.ETH_TYPE_IPV6:
            return
        dpid, in_port = message.datapath.id, message.match["in_port"]
        arp_packet = frame.get_protocol(arp.arp)
        ipv4_packet = frame.get_protocol(ipv4.ipv4)
        source_ip = arp_packet.src_ip if arp_packet else (ipv4_packet.src if ipv4_packet else None)
        learned = self.state.learn_host(eth.src, source_ip, dpid, in_port)
        if learned:
            self.events.emit(
                "host_observed", host=learned.name, mac=learned.mac, ip=learned.ip, dpid=dpid, port=in_port
            )
        if arp_packet:
            self._handle_arp(message, eth, arp_packet)
        elif ipv4_packet:
            self._handle_ipv4(message, ipv4_packet)

    # Answer known configured destinations through proxy ARP. Replicate other requests toward host
    # ports so they cannot circulate around the redundant core.
    def _handle_arp(self, message: Any, eth: ethernet.ethernet, request: arp.arp) -> None:
        source = self.state.hosts_by_mac.get(eth.src.lower())
        target = self.state.hosts_by_ip.get(request.dst_ip)
        configured_target = self.state.configured_hosts_by_ip.get(request.dst_ip)
        if request.opcode == arp.ARP_REQUEST and target is not None and configured_target is not None:
            self._proxy_arp_reply(message, request, configured_target["mac"])
            return
        if request.opcode == arp.ARP_REQUEST:
            self._controlled_replication(message)
            return
        destination = self.state.hosts_by_mac.get(eth.dst.lower())
        if source is None or destination is None:
            return
        graph = self.state.graph_snapshot()
        decision = self.routes.policy.calculate(graph, source.dpid, destination.dpid)
        if decision is None:
            return
        self.flows.install_arp_path(graph, decision.path, source, destination)
        ports = self.flows.ports_for_path(graph, decision.path, source, destination)
        if message.datapath.id == decision.path[0]:
            self.flows.packet_out(message, ports[0][2])

    # Send the requesting host a reply containing the destination's MAC. The reply goes back
    # through the ingress port.
    def _proxy_arp_reply(self, message: Any, request: arp.arp, target_mac: str) -> None:
        response = packet.Packet()
        response.add_protocol(
            ethernet.ethernet(dst=request.src_mac, src=target_mac, ethertype=ether_types.ETH_TYPE_ARP)
        )
        response.add_protocol(
            arp.arp(
                opcode=arp.ARP_REPLY,
                src_mac=target_mac,
                src_ip=request.dst_ip,
                dst_mac=request.src_mac,
                dst_ip=request.src_ip,
            )
        )
        response.serialize()
        datapath = message.datapath
        parser, ofproto = datapath.ofproto_parser, datapath.ofproto
        datapath.send_msg(
            parser.OFPPacketOut(
                datapath=datapath,
                buffer_id=ofproto.OFP_NO_BUFFER,
                in_port=ofproto.OFPP_CONTROLLER,
                actions=[parser.OFPActionOutput(message.match["in_port"])],
                data=response.data,
            )
        )

    # Send a copy only to host-facing ports, excluding the original ingress port. This avoids
    # broadcast loops between switches.
    def _controlled_replication(self, message: Any) -> None:
        source_dpid, source_port = message.datapath.id, message.match["in_port"]
        for dpid, datapath in list(self.state.datapaths.items()):
            ports = sorted(
                port for candidate_dpid, port in self.state.host_facing_ports
                if candidate_dpid == dpid and not (dpid == source_dpid and port == source_port)
            )
            if not ports:
                continue
            parser, ofproto = datapath.ofproto_parser, datapath.ofproto
            datapath.send_msg(
                parser.OFPPacketOut(
                    datapath=datapath,
                    buffer_id=ofproto.OFP_NO_BUFFER,
                    in_port=ofproto.OFPP_CONTROLLER,
                    actions=[parser.OFPActionOutput(port) for port in ports],
                    data=message.data,
                )
            )

    # The IPv4 traffic byte has six DSCP bits and two ECN bits. Shift out ECN, resolve a forward
    # path and prepare a reverse path for return traffic such as TCP ACKs.
    def _handle_ipv4(self, message: Any, datagram: ipv4.ipv4) -> None:
        route = self.routes.ensure_route(datagram.src, datagram.dst, dscp=datagram.tos >> 2)
        if route is None:
            return
        reverse = self.routes.ensure_route(datagram.dst, datagram.src, reason="bidirectional-install")
        source, destination = self.state.hosts_by_ip.get(datagram.src), self.state.hosts_by_ip.get(datagram.dst)
        if source is None or destination is None:
            return
        graph = self.state.graph_snapshot()
        ports = self.flows.ports_for_path(graph, route.path, source, destination)
        if message.datapath.id == route.path[0]:
            self.flows.packet_out(message, ports[0][2])
