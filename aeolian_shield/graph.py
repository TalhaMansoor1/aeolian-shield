"""Island routing graph and Dijkstra shortest paths.

Edge costs combine base travel time with a hazard factor and a congestion
factor supplied by the caller (see ``strategies.RoutingStrategy``), so the
same graph machinery serves fastest/safest/balanced routing.  Routes that
are closed, or impassable under the hazard at the given tick, are excluded.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field


@dataclass
class Edge:
    route_id: str
    dest_id: str
    cost: float
    capacity_per_tick: int
    hazard_factor: float = 1.0


@dataclass
class IslandGraph:
    """Weighted adjacency graph over island zones."""

    adjacency: dict = field(default_factory=dict)  # zone_id -> list[Edge]
    tick: int = 0

    @classmethod
    def build(cls, island, hazard=None, tick=0, congestion=None,
              weight_fn=None) -> "IslandGraph":
        """Build from island + hazard + congestion.

        ``congestion`` maps route_id -> utilisation ratio in [0, 1+].
        ``weight_fn(route, hazard_factor, congestion_ratio) -> cost`` lets a
        routing strategy define the objective; the default is
        base_time * hazard_factor * (1 + congestion).
        """
        congestion = congestion or {}
        graph = cls(tick=tick)
        for zone_id in island.zones:
            graph.adjacency[zone_id] = []
        for route in island.routes.values():
            if route.closed:
                continue
            hazard_factor = 1.0
            if hazard is not None:
                hazard_factor = hazard.edge_weight_factor(tick, route, island)
                if math.isinf(hazard_factor):
                    continue  # impassable at this tick
            ratio = congestion.get(route.id, 0.0)
            if weight_fn is not None:
                cost = weight_fn(route, hazard_factor, ratio)
            else:
                cost = route.base_time_ticks * hazard_factor * (1.0 + ratio)
            if math.isinf(cost):
                continue
            graph.adjacency[route.source_id].append(
                Edge(route.id, route.dest_id, cost,
                     route.capacity_per_tick, hazard_factor))
            graph.adjacency[route.dest_id].append(
                Edge(route.id, route.source_id, cost,
                     route.capacity_per_tick, hazard_factor))
        return graph

    def neighbours(self, zone_id: str):
        return self.adjacency.get(zone_id, [])

    def edge(self, source_id: str, dest_id: str):
        for e in self.neighbours(source_id):
            if e.dest_id == dest_id:
                return e
        return None


def dijkstra(graph: IslandGraph, start: str, goal: str):
    """Dijkstra shortest path. Returns ``(path_zone_ids, total_cost)``.

    Unreachable goals return ``([], math.inf)``; start == goal returns
    ``([start], 0.0)``.
    """
    if start not in graph.adjacency or goal not in graph.adjacency:
        return [], math.inf
    if start == goal:
        return [start], 0.0
    dist = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    visited = set()
    while heap:
        cost, node = heapq.heappop(heap)
        if node in visited:
            continue
        visited.add(node)
        if node == goal:
            break
        for edge in graph.neighbours(node):
            new_cost = cost + edge.cost
            if new_cost < dist.get(edge.dest_id, math.inf):
                dist[edge.dest_id] = new_cost
                prev[edge.dest_id] = node
                heapq.heappush(heap, (new_cost, edge.dest_id))
    if goal not in dist:
        return [], math.inf
    path = [goal]
    while path[-1] != start:
        path.append(prev[path[-1]])
    path.reverse()
    return path, dist[goal]
