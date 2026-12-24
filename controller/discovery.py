"""Small adapters for OS-Ken live topology objects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# An LLDP observation describes a directed link and identifies the two switch ports that form it.
@dataclass(frozen=True)
class DiscoveredLink:
    source: int
    destination: int
    source_port: int
    destination_port: int


# Convert an OS-Ken event object to a small project record before matching its ports against the
# topology configuration.
def link_from_osken(link: Any) -> DiscoveredLink:
    return DiscoveredLink(link.src.dpid, link.dst.dpid, link.src.port_no, link.dst.port_no)
