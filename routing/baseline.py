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

    def calculate(self, graph: nx.DiGraph, source: int, destination: int) -> RouteDecision | None:
        if source == destination:
            return RouteDecision((source,), 0.0, self.name, "same-switch")
        try:
            candidates = nx.all_shortest_paths(graph, source, destination)
            path = min(tuple(candidate) for candidate in candidates)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        return RouteDecision(path, self.path_cost(graph, path), self.name, "fixed-cost-shortest-path")

    def path_cost(self, graph: nx.DiGraph, path: tuple[int, ...]) -> float:
        return max(0, len(path) - 1) * self.link_cost
