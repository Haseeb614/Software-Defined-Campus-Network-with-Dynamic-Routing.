"""Common routing-policy contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import networkx as nx


# A policy records the chosen switch sequence, its computed cost, the policy name and a dashboard-
# friendly explanation.
@dataclass(frozen=True)
class RouteDecision:
    path: tuple[int, ...]
    cost: float
    policy: str
    reason: str


# All routing modes expose path selection and path-cost methods so the controller can switch
# policies independently of flow installation.
class RoutingPolicy(Protocol):
    name: str

    def calculate(self, graph: nx.DiGraph, source: int, destination: int) -> RouteDecision | None:
        ...

    def path_cost(self, graph: nx.DiGraph, path: tuple[int, ...]) -> float:
        ...
