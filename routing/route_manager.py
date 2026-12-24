"""Active route tracking, stability controls, and topology/congestion rerouting."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any

from controller.flow_manager import FlowManager
from controller.network_state import NetworkState
from monitoring.event_store import EventStore
from routing.classes import service_path
from routing.policy import RouteDecision, RoutingPolicy


# Forward and reverse routes are separate records. DSCP forms part of the route key so different
# traffic classes can coexist between the same endpoints.
@dataclass
class ActiveRoute:
    source_ip: str
    destination_ip: str
    path: tuple[int, ...]
    cost: float
    policy: str
    cookie: int
    installed_at: float
    changed_at: float
    reason: str
    rule_dpids: tuple[int, ...]
    dscp: int = 0


class ActiveRouteManager:
    def __init__(
        self,
        state: NetworkState,
        policy: RoutingPolicy,
        flow_manager: FlowManager,
        events: EventStore,
        routing_config: dict[str, Any],
    ) -> None:
        self.state = state
        self.policy = policy
        self.flow_manager = flow_manager
        self.events = events
        dynamic = routing_config.get("dynamic", {})
        self.improvement_threshold = float(dynamic.get("improvement_threshold", 0.15))
        self.cooldown_seconds = float(dynamic.get("cooldown_seconds", 5.0))
        self.max_reroutes = int(dynamic.get("max_reroutes_per_cycle", 4))
        self.active: dict[tuple[str, str, int], ActiveRoute] = {}
        self.pending: set[tuple[str, str, int]] = set()

    # Resolve host attachments before asking a policy to search the graph. During operator mode
    # changes, reuse a computed switch path for identical switch pairs and classes.
    def _decision(self, source_ip: str, destination_ip: str, dscp: int, *, graph=None, cache=None) -> tuple[RouteDecision, Any, Any, Any] | None:
        source = self.state.hosts_by_ip.get(source_ip)
        destination = self.state.hosts_by_ip.get(destination_ip)
        if source is None or destination is None:
            return None
        if graph is None:
            graph = self.state.graph_snapshot()
        pair = (source.dpid, destination.dpid, dscp)
        if cache is not None and pair in cache:
            decision = cache[pair]
        else:
            decision = (service_path(graph, *pair) if dscp in (46, 8)
                        else self.policy.calculate(graph, source.dpid, destination.dpid))
            if cache is not None:
                cache[pair] = decision
        return (decision, graph, source, destination) if decision else None

    # Build the path, install its rules and update the software record only after successful
    # installation. Keep the original installation time when replacing an existing route.
    def ensure_route(self, source_ip: str, destination_ip: str, reason: str = "new-traffic", dscp: int = 0) -> ActiveRoute | None:
        selected = self._decision(source_ip, destination_ip, dscp)
        if selected is None:
            self.events.emit(
                "route_unreachable", active_policy=self.policy.name, source=source_ip, destination=destination_ip, reason=reason
            )
            return None
        decision, graph, source, destination = selected
        key = (source_ip, destination_ip, dscp)
        previous = self.active.get(key)
        try:
            cookie, rules, install_seconds = self.flow_manager.install_ipv4_path(
                graph, decision.path, source, destination, previous.path if previous else None, dscp
            )
        except (KeyError, RuntimeError) as exc:
            self.events.emit(
                "flow_install_failed", active_policy=self.policy.name, source=source_ip, destination=destination_ip, error=str(exc)
            )
            return None
        now = time.monotonic()
        route = ActiveRoute(
            source_ip,
            destination_ip,
            decision.path,
            decision.cost,
            decision.policy,
            cookie,
            previous.installed_at if previous else now,
            now,
            decision.reason if dscp in (46, 8) else reason,
            tuple(rule.dpid for rule in rules), dscp,
        )
        self.active[key] = route
        self.pending.discard(key)
        event_type = "route_installed" if previous is None else ("route_refreshed" if previous.path == route.path else "route_changed")
        self.events.emit(
            event_type,
            active_policy=self.policy.name,
            source=source_ip,
            destination=destination_ip,
            previous_path=list(previous.path) if previous else None,
            new_path=list(route.path),
            previous_cost=previous.cost if previous else None,
            new_cost=route.cost,
            reason=reason,
            flow_install_seconds=install_seconds,
        )
        return route

    # When discovery restores an alternative, retry routes that previously had no reachable path.
    def retry_disconnected(self) -> None:
        for src, dst, dscp in list(self.pending):
            self.ensure_route(src, dst, reason="link-restored", dscp=dscp)

    # Update affected routes after congestion, failure or an operator policy change. Cooldown and
    # a minimum improvement apply to congestion changes, while failed paths must be repaired
    # immediately.
    def reconsider(self, reason: str, affected_link: tuple[int, int] | None = None, *, failure: bool = False) -> int:
        changed = 0
        now = time.monotonic()
        # Reuse switch paths only within this one operator-requested change.
        # An operator change can evaluate all host pairs against one graph snapshot. Live
        # telemetry may change before the next independent operation.
        switching = reason == "operator"
        snapshot = self.state.graph_snapshot() if switching else None
        decisions = {} if switching else None
        for key, current in list(self.active.items()):
            if switching and current.dscp in (8, 46):
                continue
            if changed >= self.max_reroutes and not failure:
                break
            path_links = set(zip(current.path, current.path[1:]))
            if affected_link and affected_link not in path_links:
                continue
            selected = self._decision(*key, graph=snapshot, cache=decisions)
            if selected is None:
                self.active.pop(key, None)
                self.pending.add(key)
                self.events.emit(
                    "route_unreachable", active_policy=self.policy.name, source=key[0], destination=key[1],
                    previous_path=list(current.path), reason=reason,
                )
                continue
            decision, graph, source, destination = selected
            if decision.path == current.path:
                if switching:
                    current.policy, current.cost, current.reason = decision.policy, decision.cost, decision.reason
                continue
            if not failure:
                if self.policy.name != "dynamic" or now - current.changed_at < self.cooldown_seconds:
                    continue
                try:
                    if current.dscp == 8:
                        spare = min(graph[a][b]["bandwidth_mbps"] * (1-min(1, graph[a][b].get("smoothed_utilization") or 0))
                                    for a,b in zip(current.path,current.path[1:]))
                        old_cost = 1/(spare + 0.001)
                    else:
                        old_cost = self.policy.path_cost(graph, current.path)
                except KeyError:
                    old_cost = float("inf")
                improvement = 1.0 if old_cost == float("inf") else (old_cost - decision.cost) / max(old_cost, 1e-9)
                # A small reduction in cost rarely justifies replacing active flow rules and
                # risking transient packet disruption.
                if improvement < self.improvement_threshold:
                    continue
            try:
                cookie, rules, install_seconds = self.flow_manager.install_ipv4_path(
                    graph, decision.path, source, destination, current.path, current.dscp
                )
            except (KeyError, RuntimeError):
                continue
            replacement = ActiveRoute(
                key[0], key[1], decision.path, decision.cost, decision.policy, cookie,
                current.installed_at, time.monotonic(), reason, tuple(rule.dpid for rule in rules), current.dscp,
            )
            self.active[key] = replacement
            changed += 1
            self.events.emit(
                "route_changed", active_policy=self.policy.name, source=key[0], destination=key[1],
                previous_path=list(current.path), new_path=list(replacement.path), previous_cost=current.cost,
                new_cost=replacement.cost, reason=reason, flow_install_seconds=install_seconds,
            )
        return changed

    # Convert route tuples and dataclasses into the dashboard JSON structure.
    def serialize(self) -> list[dict[str, Any]]:
        values = []
        for route in self.active.values():
            item = asdict(route)
            item["path"] = list(route.path)
            item["rule_dpids"] = list(route.rule_dpids)
            values.append(item)
        return sorted(values, key=lambda item: (item["source_ip"], item["destination_ip"]))
