from __future__ import annotations

import unittest

import networkx as nx

from monitoring.congestion_detector import CongestionDetector
from monitoring.utilization import CounterSample, calculate_utilization
from routing.baseline import BaselinePolicy
from routing.cost_model import DynamicCostConfig, dynamic_link_cost
from routing.dynamic import DynamicPolicy


def edge(utilization: float | None = 0.0, *, operational: bool = True) -> dict[str, object]:
    return {
        "operational": operational,
        "health": "normal" if operational else "failed",
        "delay_ms": 2.0,
        "bandwidth_mbps": 100.0,
        "smoothed_utilization": utilization,
        "telemetry_stale": utilization is None,
    }


# Exercise routing policy choices, failure handling and operator-driven policy transitions on
# small graphs.
class RoutingTests(unittest.TestCase):
    # Multiple host pairs attached to the same switch pair should reuse the same route computation
    # during a policy change.
    def test_mode_change_reuses_switch_decisions(self):
        from unittest.mock import Mock
        from routing.route_manager import ActiveRoute, ActiveRouteManager
        state, flows = Mock(), Mock()
        state.hosts_by_ip = {"a": Mock(dpid=4), "b": Mock(dpid=4), "c": Mock(dpid=5)}
        state.graph_snapshot.return_value = nx.DiGraph([(4, 1), (1, 5)])
        policy = Mock(wraps=BaselinePolicy())
        policy.calculate.side_effect = BaselinePolicy().calculate
        routes = ActiveRouteManager(state, policy, flows, Mock(), {})
        for src, mark in [("a", 0), ("b", 0), ("b", 46)]:
            routes.active[src, "c", mark] = ActiveRoute(src, "c", (4, 1, 5), 3,
                "interactive" if mark else "dynamic", 1, 0, 0, "test", (), mark)
        routes.reconsider("operator", failure=True)
        state.graph_snapshot.assert_called_once()
        policy.calculate.assert_called_once()
        flows.install_ipv4_path.assert_not_called()
        self.assertEqual(routes.active["a", "c", 0].policy, "baseline")
        self.assertEqual(routes.active["b", "c", 46].policy, "interactive")

    # Switch sample timing and counter resets must not create exaggerated rates.
    def test_queued_replies_and_port_reset(self):
        from unittest.mock import Mock
        from monitoring.port_monitor import PortMonitor
        state = Mock()
        graph = nx.DiGraph()
        graph.add_edge(1, 5, src_port=4, bandwidth_mbps=2)
        state.graph_snapshot.return_value = graph
        state.update_telemetry.return_value = (1, 5)
        monitor = PortMonitor(state, dict(ewma_alpha=.4, telemetry_stale_seconds=3.5,
            congestion_threshold=.8, severe_threshold=.95, recovery_threshold=.6,
            confirmation_samples=3, recovery_samples=3))
        monitor.process(1, 4, 0, 100, port_age=10)
        sample = monitor.process(1, 4, 125000, 100.0007, port_age=11)
        self.assertEqual(sample["utilization"], .5)
        self.assertIsNone(monitor.process(1, 4, 126000, 100.001, port_age=11.001))
        self.assertEqual(monitor.process(1, 4, 250000, 101, port_age=12)["rate_bps"], 1000000)
        self.assertIsNone(monitor.process(1, 4, 5, 102, port_age=1))

    def test_baseline_is_deterministic_and_ignores_load(self) -> None:
        graph = nx.DiGraph()
        graph.add_edge(1, 2, **edge(0.99))
        graph.add_edge(2, 4, **edge(0.99))
        graph.add_edge(1, 3, **edge(0.0))
        graph.add_edge(3, 4, **edge(0.0))
        self.assertEqual(BaselinePolicy().calculate(graph, 1, 4).path, (1, 2, 4))

    def test_dynamic_avoids_congestion(self) -> None:
        graph = nx.DiGraph()
        graph.add_edge(1, 2, **edge(0.95))
        graph.add_edge(2, 4, **edge(0.95))
        graph.add_edge(1, 3, **edge(0.05))
        graph.add_edge(3, 4, **edge(0.05))
        policy = DynamicPolicy(DynamicCostConfig())
        self.assertEqual(policy.calculate(graph, 1, 4).path, (1, 3, 4))

    def test_failed_link_excluded(self) -> None:
        self.assertEqual(dynamic_link_cost(edge(0.0, operational=False), DynamicCostConfig()), float("inf"))

    def test_unreachable(self) -> None:
        self.assertIsNone(BaselinePolicy().calculate(nx.DiGraph([(1, 2)]), 2, 1))


# Verify rate calculations, handling of counter resets and congestion confirmation logic without a
# running VM.
class MonitoringTests(unittest.TestCase):
    # Validate the byte-to-bit conversion, elapsed-time calculation and weighting of the new
    # utilization sample.
    def test_directional_utilization_and_ewma(self) -> None:
        result = calculate_utilization(CounterSample(1000, 1.0), CounterSample(6_251_000, 2.0), 100_000_000, 0.4, 0.25)
        self.assertAlmostEqual(result.rate_bps, 50_000_000)
        self.assertAlmostEqual(result.utilization, 0.5)
        self.assertAlmostEqual(result.smoothed_utilization, 0.35)

    def test_counter_reset_and_invalid_elapsed_rejected(self) -> None:
        self.assertIsNone(calculate_utilization(CounterSample(100, 2), CounterSample(50, 3), 1_000, 0.4))
        self.assertIsNone(calculate_utilization(CounterSample(100, 2), CounterSample(200, 2), 1_000, 0.4))

    # A link changes state only after the required consecutive samples, with a separate recovery
    # threshold.
    def test_congestion_confirmation_and_hysteresis(self) -> None:
        detector = CongestionDetector(confirmation_samples=3, recovery_samples=3)
        link = (1, 2)
        detector.update(link, 0.85)
        detector.update(link, 0.85)
        self.assertNotEqual(detector.links[link].state, "congested")
        self.assertEqual(detector.update(link, 0.85), ("unknown", "congested"))
        detector.update(link, 0.50)
        detector.update(link, 0.50)
        self.assertEqual(detector.links[link].state, "congested")
        self.assertEqual(detector.update(link, 0.50), ("congested", "normal"))

    def test_stale_is_not_zero(self) -> None:
        detector = CongestionDetector()
        detector.update((1, 2), 0.9)
        self.assertEqual(detector.update((1, 2), None, stale=True), ("unknown", "unknown") if False else None)
        self.assertEqual(detector.links[(1, 2)].state, "unknown")


if __name__ == "__main__":
    unittest.main()
