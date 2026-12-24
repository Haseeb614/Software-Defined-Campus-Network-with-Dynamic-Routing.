"""Deterministic fixed-cost shortest-path policy."""

from __future__ import annotations

import networkx as nx

from routing.policy import RouteDecision


class BaselinePolicy:
    name = "baseline"

    def __init__(self, link_cost: float = 1.0) -> None:
        if link_cost <= 0:
            raise ValueError("link_cost must be positive")
        self.link_cost = float(link_cost)

    # All usable edges have the same cost. Choose a minimum-hop path, resolving equivalent routes
    # deterministically by switch IDs.
    def calculate(self, graph: nx.DiGraph, source: int, destination: int) -> RouteDecision | None:
        if source == destination:
            return RouteDecision((source,), 0.0, self.name, "same-switch")
        try:
            candidates = nx.all_shortest_paths(graph, source, destination)
            path = min(tuple(candidate) for candidate in candidates)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        return RouteDecision(path, self.path_cost(graph, path), self.name, "fixed-cost-shortest-path")

    # Every hop contributes the same configured fixed cost, independent of bandwidth and measured
    # utilization.
    def path_cost(self, graph: nx.DiGraph, path: tuple[int, ...]) -> float:
        return max(0, len(path) - 1) * self.link_cost


class ManualPolicy(BaselinePolicy):
    """Pin cross-department paths to one core, with fallback on failure."""

    def __init__(self, core):
        super().__init__()
        if core not in (1, 2, 3):
            raise ValueError("Invalid campus core")
        self.core = core
        self.name = f"manual-s{core}"

    def calculate(self, graph, source, destination):
        if source != destination and graph.has_edge(source, self.core) and graph.has_edge(self.core, destination):
            return RouteDecision((source, self.core, destination), 2.0, self.name, "manual-core")
        return super().calculate(graph, source, destination)
