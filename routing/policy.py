"""Common routing-policy contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import networkx as nx


@dataclass(frozen=True)
class RouteDecision:
    path: tuple[int, ...]
    cost: float
    policy: str
    reason: str


class RoutingPolicy(Protocol):
    name: str

    def calculate(self, graph: nx.DiGraph, source: int, destination: int) -> RouteDecision | None:
        ...

    def path_cost(self, graph: nx.DiGraph, path: tuple[int, ...]) -> float:
        ...
