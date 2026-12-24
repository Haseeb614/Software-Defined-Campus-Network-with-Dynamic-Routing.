"""Per-DSCP service policies for the campus graph."""
import networkx as nx
from routing.policy import RouteDecision

MARKS = {"default": 0, "interactive": 46, "bulk": 8}


# DSCP 46 minimizes configured end-to-end delay. DSCP 8 maximizes the smallest spare bandwidth
# along the path, so one slow link cannot be hidden by faster links elsewhere.
def service_path(graph, src, dst, dscp):
    if dscp not in (46, 8):
        raise ValueError("Unsupported service")
    name = "interactive" if dscp == 46 else "bulk"
    if src == dst:
        return RouteDecision((src,), 0, name, "same-switch")
    # Estimate unused capacity from the smoothed occupancy. Rounding avoids changing a bulk path
    # over tiny variations in discovery traffic.
    def available(edge):
        capacity = edge["bandwidth_mbps"]
        # Ignore tiny variations from discovery frames when breaking ties.
        return round(capacity * (1 - min(1, edge.get("smoothed_utilization") or 0)), 2)
    try:
        if dscp == 46:
            path = min(tuple(p) for p in nx.all_shortest_paths(graph, src, dst, weight="delay_ms"))
            cost = sum(graph[a][b]["delay_ms"] for a,b in zip(path,path[1:]))
            return RouteDecision(path, cost, name, "lowest configured delay")
        # Highest bottleneck first, then fewest hops with a deterministic tie break.
        for limit in sorted({available(e) for _,_,e in graph.edges(data=True)}, reverse=True):
            view = nx.subgraph_view(graph, filter_edge=lambda a,b: available(graph[a][b]) >= limit)
            if nx.has_path(view, src, dst):
                path = max(tuple(p) for p in nx.all_shortest_paths(view, src, dst))
                return RouteDecision(path, 1/(limit + 0.001), name, "widest available path")
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None
    return None
