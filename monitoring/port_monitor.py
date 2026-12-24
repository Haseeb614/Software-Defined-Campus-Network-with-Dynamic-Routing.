"""Per-port counter history feeding the operational graph."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from controller.network_state import NetworkState
from monitoring.congestion_detector import CongestionDetector
from monitoring.utilization import CounterSample, calculate_utilization


# Save the previous counter, smoothed utilization and clock type for each port so adjacent samples
# use a consistent time source.
@dataclass
class PortHistory:
    sample: CounterSample
    smoothed: float | None = None
    switch_clock: bool = False


class PortMonitor:
    def __init__(self, state: NetworkState, config: dict[str, Any]) -> None:
        self.state = state
        self.ewma_alpha = float(config["ewma_alpha"])
        self.stale_seconds = float(config["telemetry_stale_seconds"])
        self.history: dict[tuple[int, int], PortHistory] = {}
        self.detector = CongestionDetector(
            float(config["congestion_threshold"]),
            float(config["severe_threshold"]),
            float(config["recovery_threshold"]),
            int(config["confirmation_samples"]),
            int(config["recovery_samples"]),
        )

    # Find the directed edge owned by the transmitting port. Compare it with the preceding sample
    # to compute rate, smooth utilization and check congestion transitions.
    def process(self, dpid: int, port: int, tx_bytes: int, timestamp: float | None = None,
                *, port_age: float | None = None) -> dict[str, Any] | None:
        now = time.monotonic() if timestamp is None else timestamp
        graph = self.state.graph_snapshot()
        target = None
        for source, destination, attributes in graph.out_edges(dpid, data=True):
            if attributes.get("src_port") == port:
                target = (source, destination, attributes)
                break
        if target is None:
            return None
        source, destination, attributes = target
        key = (dpid, port)
        switch_clock = port_age is not None and port_age > 0
        current = CounterSample(int(tx_bytes), port_age if switch_clock else now)
        prior = self.history.get(key)
        if prior and prior.switch_clock != switch_clock:
            prior = None
        if prior:
            elapsed = current.monotonic_time - prior.sample.monotonic_time
            if elapsed < 0 or current.tx_bytes < prior.sample.tx_bytes:
                prior = None
            elif elapsed < 0.25:
                # Keep the baseline so the next poll includes these bytes.
                return None
        result = calculate_utilization(
            prior.sample if prior else None,
            current,
            float(attributes["bandwidth_mbps"]) * 1_000_000,
            self.ewma_alpha,
            prior.smoothed if prior else None,
        )
        self.history[key] = PortHistory(current, result.smoothed_utilization if result else None, switch_clock)
        if result is None:
            return None
        link = self.state.update_telemetry(
            dpid, port, result.rate_bps, result.utilization, result.smoothed_utilization, result.available_bps, now
        )
        if link is None:
            return None
        transition = self.detector.update(link, result.smoothed_utilization)
        current_health = self.detector.links[link].state
        self.state.set_link_health(link, current_health)
        return {
            "link": link,
            "rate_bps": result.rate_bps,
            "utilization": result.utilization,
            "smoothed_utilization": result.smoothed_utilization,
            "available_bps": result.available_bps,
            "elapsed_seconds": result.elapsed_seconds,
            "transition": transition,
        }

    # Notify the state and detector about old measurements so outdated counters cannot be
    # interpreted as current utilization.
    def mark_stale(self, timestamp: float | None = None) -> list[tuple[int, int]]:
        now = time.monotonic() if timestamp is None else timestamp
        stale = self.state.mark_stale(now, self.stale_seconds)
        for link in stale:
            self.detector.update(link, None, stale=True)
        return stale
