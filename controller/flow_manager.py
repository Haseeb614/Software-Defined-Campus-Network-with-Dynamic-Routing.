"""Owned OpenFlow 1.3 rule installation and selective cleanup."""

from __future__ import annotations

import time
import zlib
from dataclasses import dataclass
from typing import Any

from os_ken.lib.packet import ether_types

from controller.network_state import HostAttachment, NetworkState

COOKIE_PREFIX = 0xCA4D000000000000
COOKIE_MASK = 0xFFFF000000000000


@dataclass(frozen=True)
class InstalledRule:
    dpid: int
    in_port: int
    out_port: int
    cookie: int


class FlowManager:
    def __init__(self, state: NetworkState, flow_config: dict[str, Any]) -> None:
        self.state = state
        self.priority = int(flow_config.get("priority", 100))
        self.idle_timeout = int(flow_config.get("idle_timeout_seconds", 60))
        self.hard_timeout = int(flow_config.get("hard_timeout_seconds", 0))

    @staticmethod
    def route_cookie(source: str, destination: str) -> int:
        value = zlib.crc32(f"{source}>{destination}".encode("ascii"))
        return COOKIE_PREFIX | value

    @staticmethod
    def ports_for_path(
        graph: Any,
        path: tuple[int, ...],
        source_host: HostAttachment,
        destination_host: HostAttachment,
    ) -> list[tuple[int, int, int]]:
        ports: list[tuple[int, int, int]] = []
        for index, dpid in enumerate(path):
            in_port = source_host.port if index == 0 else int(graph[path[index - 1]][dpid]["dst_port"])
            out_port = destination_host.port if index == len(path) - 1 else int(graph[dpid][path[index + 1]]["src_port"])
            ports.append((dpid, in_port, out_port))
        return ports

    def _add_rule(
        self,
        dpid: int,
        match_fields: dict[str, Any],
        out_port: int,
        cookie: int,
        *,
        priority: int | None = None,
        idle_timeout: int | None = None,
    ) -> None:
        datapath = self.state.datapaths[dpid]
        parser, ofproto = datapath.ofproto_parser, datapath.ofproto
        actions = [parser.OFPActionOutput(out_port)]
        instructions = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        datapath.send_msg(
            parser.OFPFlowMod(
                datapath=datapath,
                cookie=cookie,
                table_id=0,
                command=ofproto.OFPFC_ADD,
                idle_timeout=self.idle_timeout if idle_timeout is None else idle_timeout,
                hard_timeout=self.hard_timeout,
                priority=self.priority if priority is None else priority,
                match=parser.OFPMatch(**match_fields),
                instructions=instructions,
            )
        )

    def install_ipv4_path(
        self,
        graph: Any,
        path: tuple[int, ...],
        source_host: HostAttachment,
        destination_host: HostAttachment,
        old_path: tuple[int, ...] | None = None,
        dscp: int = 0,
    ) -> tuple[int, list[InstalledRule], float]:
        started = time.monotonic()
        cookie = self.route_cookie(source_host.ip, destination_host.ip) | (dscp << 32)
        ports = self.ports_for_path(graph, path, source_host, destination_host)
        if any(dpid not in self.state.datapaths for dpid, _, _ in ports):
            raise RuntimeError("a selected switch is no longer connected")
        rules: list[InstalledRule] = []
        for dpid, in_port, out_port in reversed(ports):
            self._add_rule(
                dpid,
                {
                    "in_port": in_port,
                    "eth_type": ether_types.ETH_TYPE_IP,
                    "ipv4_src": source_host.ip,
                    "ipv4_dst": destination_host.ip,
                    "ip_dscp": dscp,
                },
                out_port,
                cookie,
            )
            rules.append(InstalledRule(dpid, in_port, out_port, cookie))
        for dpid in path:
            datapath = self.state.datapaths[dpid]
            datapath.send_msg(datapath.ofproto_parser.OFPBarrierRequest(datapath))
        if old_path:
            for dpid in set(old_path) - set(path):
                self.delete_cookie(dpid, cookie)
        return cookie, list(reversed(rules)), time.monotonic() - started

    def install_arp_path(
        self,
        graph: Any,
        path: tuple[int, ...],
        source_host: HostAttachment,
        destination_host: HostAttachment,
    ) -> None:
        cookie = self.route_cookie(f"arp:{source_host.mac}", destination_host.mac)
        for dpid, in_port, out_port in reversed(self.ports_for_path(graph, path, source_host, destination_host)):
            self._add_rule(
                dpid,
                {
                    "in_port": in_port,
                    "eth_type": ether_types.ETH_TYPE_ARP,
                    "eth_src": source_host.mac,
                    "eth_dst": destination_host.mac,
                },
                out_port,
                cookie,
                priority=self.priority - 10,
                idle_timeout=10,
            )

    def delete_cookie(self, dpid: int, cookie: int) -> None:
        datapath = self.state.datapaths.get(dpid)
        if datapath is None:
            return
        parser, ofproto = datapath.ofproto_parser, datapath.ofproto
        datapath.send_msg(
            parser.OFPFlowMod(
                datapath=datapath,
                cookie=cookie,
                cookie_mask=0xFFFFFFFFFFFFFFFF,
                table_id=ofproto.OFPTT_ALL,
                command=ofproto.OFPFC_DELETE,
                out_port=ofproto.OFPP_ANY,
                out_group=ofproto.OFPG_ANY,
                match=parser.OFPMatch(),
            )
        )

    def delete_all_owned(self) -> None:
        for datapath in list(self.state.datapaths.values()):
            parser, ofproto = datapath.ofproto_parser, datapath.ofproto
            datapath.send_msg(
                parser.OFPFlowMod(
                    datapath=datapath,
                    cookie=COOKIE_PREFIX,
                    cookie_mask=COOKIE_MASK,
                    table_id=ofproto.OFPTT_ALL,
                    command=ofproto.OFPFC_DELETE,
                    out_port=ofproto.OFPP_ANY,
                    out_group=ofproto.OFPG_ANY,
                    match=parser.OFPMatch(),
                )
            )

    def packet_out(self, message: Any, out_port: int) -> None:
        datapath = message.datapath
        parser, ofproto = datapath.ofproto_parser, datapath.ofproto
        data = None if message.buffer_id != ofproto.OFP_NO_BUFFER else message.data
        datapath.send_msg(
            parser.OFPPacketOut(
                datapath=datapath,
                buffer_id=message.buffer_id,
                in_port=message.match["in_port"],
                actions=[parser.OFPActionOutput(out_port)],
                data=data,
            )
        )
