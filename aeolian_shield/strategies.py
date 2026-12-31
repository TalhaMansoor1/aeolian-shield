"""Interchangeable routing and shelter-allocation algorithms.

Pattern: Strategy -- ``RoutingStrategy`` and ``AllocationStrategy`` are ABCs
with interchangeable concrete implementations selected by name at runtime,
so a scenario can swap fastest/safest/balanced routing or
nearest/capacity-balanced/vulnerable-first allocation without code changes.
"""
from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from .errors import ValidationError


# --------------------------------------------------------------------------- #
# Routing strategies
# --------------------------------------------------------------------------- #
class RoutingStrategy(ABC):
    """Strategy pattern: defines the edge-cost objective for Dijkstra.

    ``hazard_weight`` / ``congestion_weight`` are policy-tunable parameters
    (set from the evacuation policy DSL, never hardcoded by callers):
    each concrete strategy defines defaults that reproduce its classic
    objective, and a policy may override them per scenario.
    """

    name = "routing"
    default_hazard_weight = 1.0
    default_congestion_weight = 1.0

    def __init__(self, hazard_weight=None, congestion_weight=None):
        self.hazard_weight = (self.default_hazard_weight
                              if hazard_weight is None
                              else float(hazard_weight))
        self.congestion_weight = (self.default_congestion_weight
                                  if congestion_weight is None
                                  else float(congestion_weight))
        if not (0.0 <= self.hazard_weight <= 10.0):
            raise ValidationError("hazard_weight must be in [0, 10]")
        if not (0.0 <= self.congestion_weight <= 10.0):
            raise ValidationError("congestion_weight must be in [0, 10]")

    @abstractmethod
    def edge_cost(self, route, hazard_factor: float,
                  congestion_ratio: float) -> float:
        """Cost of traversing ``route`` under hazard/congestion."""

    def weight_fn(self):
        return lambda route, hf, cr: self.edge_cost(route, hf, cr)


class FastestRouting(RoutingStrategy):
    """Minimise travel time; hazard only matters when it blocks a route."""
    name = "fastest"
    default_hazard_weight = 0.0
    default_congestion_weight = 1.5

    def edge_cost(self, route, hazard_factor, congestion_ratio):
        return (route.base_time_ticks
                * hazard_factor ** self.hazard_weight
                * (1.0 + self.congestion_weight * congestion_ratio))


class SafestRouting(RoutingStrategy):
    """Strongly avoid hazard exposure, even at the cost of a detour."""
    name = "safest"
    default_hazard_weight = 2.0
    default_congestion_weight = 0.3

    def edge_cost(self, route, hazard_factor, congestion_ratio):
        return (route.base_time_ticks
                * hazard_factor ** self.hazard_weight
                * (1.0 + self.congestion_weight * congestion_ratio)
                + 5.0 * (hazard_factor - 1.0))


class BalancedRouting(RoutingStrategy):
    """Trade off travel time, hazard exposure and congestion."""
    name = "balanced"
    default_hazard_weight = 0.7
    default_congestion_weight = 1.0

    def edge_cost(self, route, hazard_factor, congestion_ratio):
        return (route.base_time_ticks
                * (1.0 + self.hazard_weight * (hazard_factor - 1.0))
                * (1.0 + self.congestion_weight * congestion_ratio))


ROUTING_STRATEGIES = {k.name: k for k in
                      (FastestRouting, SafestRouting, BalancedRouting)}


def routing_strategy(name: str, hazard_weight=None,
                     congestion_weight=None) -> RoutingStrategy:
    klass = ROUTING_STRATEGIES.get(name)
    if klass is None:
        raise ValidationError(f"unknown routing strategy: {name}")
    return klass(hazard_weight=hazard_weight,
                 congestion_weight=congestion_weight)


# --------------------------------------------------------------------------- #
# Allocation strategies
# --------------------------------------------------------------------------- #
@dataclass
class AllocationResult:
    """assignments: group_id -> [(shelter_id, people), ...]"""
    assignments: dict = field(default_factory=dict)
    unassigned: dict = field(default_factory=dict)     # group_id -> people
    shelter_loads: dict = field(default_factory=dict)  # shelter_id -> people

    @property
    def total_assigned(self) -> int:
        return sum(n for lst in self.assignments.values() for _, n in lst)

    @property
    def total_unassigned(self) -> int:
        return sum(self.unassigned.values())

    def to_dict(self) -> dict:
        return {"assignments": {g: [{"shelter_id": s, "people": n}
                                     for s, n in lst]
                                 for g, lst in self.assignments.items()},
                "unassigned": dict(self.unassigned),
                "shelter_loads": dict(self.shelter_loads),
                "total_assigned": self.total_assigned,
                "total_unassigned": self.total_unassigned}


class AllocationStrategy(ABC):
    """Strategy pattern: constrained shelter allocation.

    Hard constraints honoured by every strategy: shelter must be open,
    load never exceeds effective capacity (capacity limited by supplies),
    and groups needing step-free access only go to accessible shelters.
    Groups may be split across shelters.
    """

    name = "allocation"

    @abstractmethod
    def _group_order(self, groups):
        """Order in which groups are placed."""

    @abstractmethod
    def _shelter_order(self, group, shelters, island, loads):
        """Preference order of shelters for one group."""

    def allocate(self, groups, shelters, island, accessible_only=False,
                 prioritise_vulnerable=False) -> AllocationResult:
        """Allocate under hard constraints plus policy options.

        ``accessible_only`` (policy: ALLOCATE ... WHERE accessible = true)
        restricts every group to accessible shelters;
        ``prioritise_vulnerable`` (policy: PRIORITISE vulnerable FIRST)
        re-orders groups so vulnerable/accessibility-needing groups are
        placed first, whatever the base strategy's order.
        """
        result = AllocationResult(
            shelter_loads={s.id: 0 for s in shelters})
        remaining = {s.id: (s.effective_capacity if s.open else 0)
                     for s in shelters}
        by_id = {s.id: s for s in shelters}
        ordered = self._group_order(list(groups))
        if prioritise_vulnerable:
            ordered = sorted(
                ordered,
                key=lambda g: (not g.needs_accessible,
                               -g.vulnerable_count, g.id))
        for group in ordered:
            left = group.size
            result.assignments.setdefault(group.id, [])
            for shelter in self._shelter_order(group, shelters, island,
                                               result.shelter_loads):
                if left <= 0:
                    break
                if (group.needs_accessible or accessible_only) \
                        and not shelter.accessible:
                    continue
                take = min(left, remaining[shelter.id])
                if take <= 0:
                    continue
                result.assignments[group.id].append((shelter.id, take))
                result.shelter_loads[shelter.id] += take
                remaining[shelter.id] -= take
                left -= take
            if left > 0:
                result.unassigned[group.id] = left
            # sanity: never exceed a shelter's effective capacity
            for sid, load in result.shelter_loads.items():
                assert load <= by_id[sid].effective_capacity or load == 0
        return result

    @staticmethod
    def _distance(group, shelter, island) -> float:
        return island.zone(group.zone_id).distance_to(
            island.zone(shelter.zone_id))


class NearestAllocation(AllocationStrategy):
    """Fill the geographically nearest shelter first."""
    name = "nearest"

    def _group_order(self, groups):
        return sorted(groups, key=lambda g: g.id)

    def _shelter_order(self, group, shelters, island, loads):
        return sorted(shelters,
                      key=lambda s: (self._distance(group, s, island), s.id))


class CapacityBalancedAllocation(AllocationStrategy):
    """Spread load evenly: prefer the shelter with lowest load ratio."""
    name = "capacity_balanced"

    def _group_order(self, groups):
        return sorted(groups, key=lambda g: -g.size)

    def _shelter_order(self, group, shelters, island, loads):
        def ratio(s):
            cap = s.effective_capacity or 1
            return loads.get(s.id, 0) / cap
        return sorted(shelters, key=lambda s: (ratio(s),
                                               self._distance(group, s,
                                                              island),
                                               s.id))


class VulnerableFirstAllocation(AllocationStrategy):
    """Place vulnerable / accessibility-needing groups first, nearest first."""
    name = "vulnerable_first"

    def _group_order(self, groups):
        return sorted(groups,
                      key=lambda g: (not g.needs_accessible,
                                     -g.vulnerable_count, g.id))

    def _shelter_order(self, group, shelters, island, loads):
        # Accessible shelters first for those who need them, then nearest.
        return sorted(shelters,
                      key=lambda s: (group.needs_accessible
                                     and not s.accessible,
                                     self._distance(group, s, island), s.id))


ALLOCATION_STRATEGIES = {k.name: k for k in
                         (NearestAllocation, CapacityBalancedAllocation,
                          VulnerableFirstAllocation)}


def allocation_strategy(name: str) -> AllocationStrategy:
    klass = ALLOCATION_STRATEGIES.get(name)
    if klass is None:
        raise ValidationError(f"unknown allocation strategy: {name}")
    return klass()


def euclidean(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)
