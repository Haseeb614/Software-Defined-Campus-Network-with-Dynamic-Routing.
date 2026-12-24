"""Controlled data-plane fault injection for a running Mininet network."""

from __future__ import annotations

from typing import Any


# Own the link cuts created by an experiment so they can be restored during cleanup.
class FailureManager:
    def __init__(self, network: Any) -> None:
        self.network = network
        self.failed_links: set[tuple[str, str]] = set()

    # Disable an emulated switch link and track it for later restoration.
    def disconnect_link(self, endpoint_a: str, endpoint_b: str) -> None:
        self.network.configLinkStatus(endpoint_a, endpoint_b, "down")
        self.failed_links.add(tuple(sorted((endpoint_a, endpoint_b))))

    # Bring a previously disabled link back up so discovery can recover the adjacency.
    def restore_link(self, endpoint_a: str, endpoint_b: str) -> None:
        self.network.configLinkStatus(endpoint_a, endpoint_b, "up")
        self.failed_links.discard(tuple(sorted((endpoint_a, endpoint_b))))

    # Restore every link controlled by this experiment before ending the run.
    def restore_all(self) -> None:
        for endpoint_a, endpoint_b in list(self.failed_links):
            self.restore_link(endpoint_a, endpoint_b)
