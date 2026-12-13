"""Adaptive load-aware shortest-path policy."""

from __future__ import annotations

import networkx as nx

from routing.cost_model import DynamicCostConfig, dynamic_link_cost
from routing.policy import RouteDecision


class DynamicPolicy:
    name = "dynamic"

    def __init__(self, config: DynamicCostConfig) -> None:
        self.config = config

    def _weighted(self, graph: nx.DiGraph) -> nx.DiGraph:
        weighted = nx.DiGraph()
        weighted.add_nodes_from(graph.nodes(data=True))
        for source, destination, attributes in graph.edges(data=True):
            cost = dynamic_link_cost(attributes, self.config)
            if cost != float("inf"):
                weighted.add_edge(source, destination, weight=cost)
        return weighted

    def calculate(self, graph: nx.DiGraph, source: int, destination: int) -> RouteDecision | None:
        if source == destination:
            return RouteDecision((source,), 0.0, self.name, "same-switch")
        weighted = self._weighted(graph)
        try:
            candidates = nx.all_shortest_paths(weighted, source, destination, weight="weight")
            path = min(tuple(candidate) for candidate in candidates)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        return RouteDecision(path, self.path_cost(graph, path), self.name, "minimum-live-dynamic-cost")

    def path_cost(self, graph: nx.DiGraph, path: tuple[int, ...]) -> float:
        return sum(dynamic_link_cost(graph[a][b], self.config) for a, b in zip(path, path[1:]))
