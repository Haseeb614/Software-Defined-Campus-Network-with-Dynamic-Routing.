"""Small adapters for OS-Ken live topology objects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DiscoveredLink:
    source: int
    destination: int
    source_port: int
    destination_port: int


def link_from_osken(link: Any) -> DiscoveredLink:
    return DiscoveredLink(link.src.dpid, link.dst.dpid, link.src.port_no, link.dst.port_no)
