"""Normalized, non-negative adaptive link cost."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any


# The hop, delay, inverse-bandwidth and congestion weights come from routing.yaml. Reference
# values keep the terms in comparable units.
@dataclass(frozen=True)
class DynamicCostConfig:
    hop_weight: float = 1.0
    delay_weight: float = 0.5
    bandwidth_weight: float = 0.5
    congestion_weight: float = 4.0
    reference_delay_ms: float = 10.0
    reference_bandwidth_mbps: float = 100.0
    epsilon: float = 0.05
    stale_penalty: float = 2.0

    # Reject invalid weights and scales before the controller starts calculating paths.
    def __post_init__(self) -> None:
        weights = (self.hop_weight, self.delay_weight, self.bandwidth_weight, self.congestion_weight)
        if any(value < 0 or not isfinite(value) for value in weights):
            raise ValueError("dynamic weights must be finite and non-negative")
        if self.reference_delay_ms <= 0 or self.reference_bandwidth_mbps <= 0 or self.epsilon <= 0:
            raise ValueError("reference scales and epsilon must be positive")


# Higher-capacity links receive a smaller inverse-bandwidth penalty. The congestion term rises
# near saturation, and missing telemetry receives a conservative estimate plus a penalty.
def dynamic_link_cost(attributes: dict[str, Any], config: DynamicCostConfig) -> float:
    if not attributes.get("operational", True) or attributes.get("health") == "failed":
        return float("inf")
    delay = max(0.0, float(attributes.get("delay_ms", config.reference_delay_ms)))
    bandwidth = max(0.001, float(attributes.get("bandwidth_mbps", 0.001)))
    utilization_value = attributes.get("smoothed_utilization")
    # An expired counter does not mean a link is idle. Use a conservative occupancy estimate for
    # this edge.
    stale = attributes.get("telemetry_stale", True) or utilization_value is None
    utilization = 0.80 if stale else min(0.999, max(0.0, float(utilization_value)))
    # The denominator shrinks as utilization approaches one. Epsilon bounds the penalty at
    # saturation.
    congestion = utilization * utilization / (1.0 - utilization + config.epsilon)
    cost = (
        config.hop_weight
        + config.delay_weight * (delay / config.reference_delay_ms)
        + config.bandwidth_weight * (config.reference_bandwidth_mbps / bandwidth)
        + config.congestion_weight * congestion
    )
    if stale:
        cost += config.stale_penalty
    return max(0.0, cost)
