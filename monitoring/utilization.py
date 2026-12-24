"""Directional OpenFlow counter-to-utilization calculations."""

from __future__ import annotations

from dataclasses import dataclass


# OpenFlow reports a cumulative transmit-byte count. A sample includes its timestamp so the next
# sample can be converted into a rate.
@dataclass(frozen=True)
class CounterSample:
    tx_bytes: int
    monotonic_time: float


# Export measured rate, utilization, smoothed utilization and estimated free bandwidth for the
# controller and dashboard.
@dataclass(frozen=True)
class UtilizationResult:
    rate_bps: float
    utilization: float
    smoothed_utilization: float
    available_bps: float
    elapsed_seconds: float


# Compute bits per second from the byte delta and elapsed seconds. Exponential smoothing weights
# the current reading and its previous estimate, while invalid or reset counters are skipped.
def calculate_utilization(
    previous: CounterSample | None,
    current: CounterSample,
    capacity_bps: float,
    ewma_alpha: float,
    previous_smoothed: float | None = None,
) -> UtilizationResult | None:
    if previous is None or capacity_bps <= 0 or not 0 < ewma_alpha <= 1:
        return None
    elapsed = current.monotonic_time - previous.monotonic_time
    delta = current.tx_bytes - previous.tx_bytes
    if elapsed <= 0 or delta < 0:
        return None
    rate = 8.0 * delta / elapsed
    utilization = max(0.0, rate / capacity_bps)
    smoothed = utilization if previous_smoothed is None else ewma_alpha * utilization + (1 - ewma_alpha) * previous_smoothed
    return UtilizationResult(rate, utilization, smoothed, max(0.0, capacity_bps - rate), elapsed)
