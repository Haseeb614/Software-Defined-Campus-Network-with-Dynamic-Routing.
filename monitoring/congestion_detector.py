"""Smoothed congestion-state transitions with confirmation and hysteresis."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LinkCongestionState:
    state: str = "unknown"
    high_samples: int = 0
    recovery_samples: int = 0


class CongestionDetector:
    def __init__(
        self,
        congestion_threshold: float = 0.80,
        severe_threshold: float = 0.95,
        recovery_threshold: float = 0.60,
        confirmation_samples: int = 3,
        recovery_samples: int = 3,
    ) -> None:
        if not 0 <= recovery_threshold < congestion_threshold < severe_threshold:
            raise ValueError("thresholds must satisfy recovery < congestion < severe")
        self.congestion_threshold = congestion_threshold
        self.severe_threshold = severe_threshold
        self.recovery_threshold = recovery_threshold
        self.confirmation_samples = confirmation_samples
        self.required_recovery_samples = recovery_samples
        self.links: dict[tuple[int, int], LinkCongestionState] = {}

    def update(self, link: tuple[int, int], utilization: float | None, *, stale: bool = False) -> tuple[str, str] | None:
        item = self.links.setdefault(link, LinkCongestionState())
        previous = item.state
        if stale or utilization is None:
            item.state = "unknown"
            item.high_samples = item.recovery_samples = 0
        elif utilization >= self.severe_threshold:
            item.high_samples += 1
            item.recovery_samples = 0
            if item.high_samples >= self.confirmation_samples:
                item.state = "severely_congested"
        elif utilization >= self.congestion_threshold:
            item.high_samples += 1
            item.recovery_samples = 0
            if item.high_samples >= self.confirmation_samples and item.state != "severely_congested":
                item.state = "congested"
        elif utilization <= self.recovery_threshold:
            item.high_samples = 0
            item.recovery_samples += 1
            if item.recovery_samples >= self.required_recovery_samples:
                item.state = "normal"
        else:
            item.high_samples = item.recovery_samples = 0
            if item.state == "unknown":
                item.state = "normal"
        return (previous, item.state) if previous != item.state else None

    def failed(self, link: tuple[int, int]) -> tuple[str, str] | None:
        item = self.links.setdefault(link, LinkCongestionState())
        previous = item.state
        item.state = "failed"
        item.high_samples = item.recovery_samples = 0
        return (previous, "failed") if previous != "failed" else None
