"""Unit tests: Dijkstra routing and Strategy-pattern implementations."""
import math
import unittest

from aeolian_shield.domain import (
    Island, LavaFlowHazard, PopulationGroup, Route, Shelter,
    TransportMode, Zone, ZoneKind)
from aeolian_shield.errors import ValidationError
from aeolian_shield.graph import IslandGraph, dijkstra
from aeolian_shield.strategies import (
    BalancedRouting, CapacityBalancedAllocation, FastestRouting,
    NearestAllocation, SafestRouting, VulnerableFirstAllocation,
    allocation_strategy, routing_strategy)


def diamond_island():
    """a -> b -> d (short) and a -> c -> d (long detour)."""
    island = Island("test", "Test")
    for zid, x, y in [("a", 0, 0), ("b", 10, 0), ("c", 10, 20),
                      ("d", 20, 0)]:
        island.add_zone(Zone(zid, zid.upper(), ZoneKind.RESIDENTIAL, x, y))
    island.add_route(Route("r-ab", "a", "b", 1, 100, TransportMode.BUS, 1))
    island.add_route(Route("r-bd", "b", "d", 1, 100, TransportMode.BUS, 1))
    island.add_route(Route("r-ac", "a", "c", 2, 100, TransportMode.BUS, 3))
    island.add_route(Route("r-cd", "c", "d", 2, 100, TransportMode.BUS, 3))
    return island


class TestDijkstra(unittest.TestCase):
    def test_shortest_path(self):
        graph = IslandGraph.build(diamond_island())
        path, cost = dijkstra(graph, "a", "d")
        self.assertEqual(path, ["a", "b", "d"])
        self.assertAlmostEqual(cost, 2.0)

    def test_start_equals_goal(self):
        graph = IslandGraph.build(diamond_island())
        self.assertEqual(dijkstra(graph, "a", "a"), (["a"], 0.0))

    def test_closed_route_forces_reroute(self):
        island = diamond_island()
        island.routes["r-ab"].closed = True
        path, cost = dijkstra(IslandGraph.build(island), "a", "d")
        self.assertEqual(path, ["a", "c", "d"])
        self.assertAlmostEqual(cost, 6.0)

    def test_hazard_blocked_route_forces_reroute(self):
        island = diamond_island()
        hazard = LavaFlowHazard(["b"], start_tick=0, peak_tick=0,
                                max_intensity=1.0)
        graph = IslandGraph.build(island, hazard, tick=0)
        path, _ = dijkstra(graph, "a", "d")
        self.assertEqual(path, ["a", "c", "d"])

    def test_unreachable_returns_inf(self):
        island = diamond_island()
        island.routes["r-ab"].closed = True
        island.routes["r-ac"].closed = True
        path, cost = dijkstra(IslandGraph.build(island), "a", "d")
        self.assertEqual(path, [])
        self.assertTrue(math.isinf(cost))

    def test_congestion_increases_cost(self):
        island = diamond_island()
        plain = dijkstra(IslandGraph.build(island), "a", "d")[1]
        busy = dijkstra(IslandGraph.build(
            island, congestion={"r-ab": 1.0, "r-bd": 1.0}), "a", "d")[1]
        self.assertGreater(busy, plain)


class TestRoutingStrategies(unittest.TestCase):
    def setUp(self):
        self.route = Route("r", "a", "b", 1, 100, TransportMode.BUS, 2)

    def test_strategies_differ_under_hazard(self):
        fastest = FastestRouting().edge_cost(self.route, 2.0, 0.0)
        balanced = BalancedRouting().edge_cost(self.route, 2.0, 0.0)
        safest = SafestRouting().edge_cost(self.route, 2.0, 0.0)
        self.assertLess(fastest, balanced)
        self.assertLess(balanced, safest)

    def test_fastest_penalises_congestion_most(self):
        fastest = FastestRouting().edge_cost(self.route, 1.0, 1.0)
        safest = SafestRouting().edge_cost(self.route, 1.0, 1.0)
        self.assertGreater(fastest, safest)

    def test_strategy_lookup_and_validation(self):
        self.assertIsInstance(routing_strategy("safest"), SafestRouting)
        self.assertIsInstance(allocation_strategy("nearest"),
                              NearestAllocation)
        with self.assertRaises(ValidationError):
            routing_strategy("teleport")
        with self.assertRaises(ValidationError):
            allocation_strategy("random")


def allocation_island():
    island = Island("alloc", "Alloc")
    island.add_zone(Zone("home", "Home", ZoneKind.RESIDENTIAL, 0, 0))
    island.add_zone(Zone("near", "Near", ZoneKind.SHELTER, 5, 0))
    island.add_zone(Zone("far", "Far", ZoneKind.SHELTER, 50, 0))
    return island


class TestAllocationStrategies(unittest.TestCase):
    def test_capacity_never_exceeded_and_overflow_unassigned(self):
        island = allocation_island()
        shelters = [Shelter("s-near", "Near", "near", 60),
                    Shelter("s-far", "Far", "far", 60)]
        groups = [PopulationGroup("g1", "G1", "home", 150, 30)]
        result = NearestAllocation().allocate(groups, shelters, island)
        self.assertEqual(result.total_assigned, 120)
        self.assertEqual(result.total_unassigned, 30)
        for load in result.shelter_loads.values():
            self.assertLessEqual(load, 60)

    def test_nearest_fills_nearest_first(self):
        island = allocation_island()
        shelters = [Shelter("s-near", "Near", "near", 100),
                    Shelter("s-far", "Far", "far", 100)]
        groups = [PopulationGroup("g1", "G1", "home", 80)]
        result = NearestAllocation().allocate(groups, shelters, island)
        self.assertEqual(result.shelter_loads["s-near"], 80)
        self.assertEqual(result.shelter_loads["s-far"], 0)

    def test_accessibility_constraint(self):
        island = allocation_island()
        shelters = [Shelter("s-near", "Near", "near", 100,
                            accessible=False),
                    Shelter("s-far", "Far", "far", 100, accessible=True)]
        groups = [PopulationGroup("g1", "G1", "home", 50, 50,
                                  needs_accessible=True)]
        for strategy in (NearestAllocation(), CapacityBalancedAllocation(),
                         VulnerableFirstAllocation()):
            result = strategy.allocate(groups, shelters, island)
            self.assertEqual(result.shelter_loads["s-near"], 0)
            self.assertEqual(result.shelter_loads["s-far"], 50)

    def test_closed_shelter_and_supplies_limit(self):
        island = allocation_island()
        shelters = [Shelter("s-near", "Near", "near", 100, open=False),
                    Shelter("s-far", "Far", "far", 100, supplies=30)]
        groups = [PopulationGroup("g1", "G1", "home", 80)]
        result = NearestAllocation().allocate(groups, shelters, island)
        self.assertEqual(result.shelter_loads["s-near"], 0)
        self.assertEqual(result.shelter_loads["s-far"], 30)
        self.assertEqual(result.total_unassigned, 50)

    def test_vulnerable_first_secures_accessible_places(self):
        island = allocation_island()
        shelters = [Shelter("s-near", "Near", "near", 50, accessible=True),
                    Shelter("s-far", "Far", "far", 50, accessible=False)]
        groups = [PopulationGroup("g-plain", "Plain", "home", 50, 0),
                  PopulationGroup("g-vuln", "Vuln", "home", 50, 50,
                                  needs_accessible=True)]
        result = VulnerableFirstAllocation().allocate(groups, shelters,
                                                      island)
        self.assertEqual(result.assignments["g-vuln"], [("s-near", 50)])
        self.assertEqual(result.total_unassigned, 0)

    def test_capacity_balanced_spreads_across_groups(self):
        island = allocation_island()
        shelters = [Shelter("s-near", "Near", "near", 100),
                    Shelter("s-far", "Far", "far", 100)]
        groups = [PopulationGroup(f"g{i}", f"G{i}", "home", 40)
                  for i in range(4)]
        result = CapacityBalancedAllocation().allocate(groups, shelters,
                                                       island)
        self.assertGreater(result.shelter_loads["s-far"], 0)
        self.assertLessEqual(
            abs(result.shelter_loads["s-near"]
                - result.shelter_loads["s-far"]), 40)


if __name__ == "__main__":
    unittest.main()
