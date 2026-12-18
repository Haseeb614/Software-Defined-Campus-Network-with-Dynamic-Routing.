"""Controlled data-plane fault injection for a running Mininet network."""

from __future__ import annotations

from typing import Any


class FailureManager:
    def __init__(self, network: Any) -> None:
        self.network = network
        self.failed_links: set[tuple[str, str]] = set()

    def disconnect_link(self, endpoint_a: str, endpoint_b: str) -> None:
        self.network.configLinkStatus(endpoint_a, endpoint_b, "down")
        self.failed_links.add(tuple(sorted((endpoint_a, endpoint_b))))

    def restore_link(self, endpoint_a: str, endpoint_b: str) -> None:
        self.network.configLinkStatus(endpoint_a, endpoint_b, "up")
        self.failed_links.discard(tuple(sorted((endpoint_a, endpoint_b))))

    def restore_all(self) -> None:
        for endpoint_a, endpoint_b in list(self.failed_links):
            self.restore_link(endpoint_a, endpoint_b)
