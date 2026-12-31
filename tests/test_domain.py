"""Unit tests: domain model, State pattern, hazards, roles, Singleton."""
import math
import unittest

from aeolian_shield.config import AppConfig
from aeolian_shield.domain import (
    AshFallHazard, Citizen, GasPlumeHazard, LavaFlowHazard,
    MunicipalOperator, Planner, ScenarioState, Shelter,
    ShelterManager, TsunamiAlertHazard, Zone, ZoneKind, user_for_role)
from aeolian_shield.errors import InvalidStateTransition, ValidationError
from aeolian_shield.seed import build_default_scenario, build_synthetic_island


class TestScenarioStateMachine(unittest.TestCase):
    def setUp(self):
        self.scenario = build_default_scenario()

    def test_starts_as_draft(self):
        self.assertEqual(self.scenario.state, ScenarioState.DRAFT)

    def test_legal_lifecycle(self):
        self.scenario.validate()
        self.assertEqual(self.scenario.state, ScenarioState.VALIDATED)
        self.scenario.start()
        self.scenario.pause()
        self.assertEqual(self.scenario.state, ScenarioState.PAUSED)
        self.scenario.resume()
        self.scenario.complete()
        self.assertEqual(self.scenario.state, ScenarioState.COMPLETED)
        self.scenario.archive()
        self.assertEqual(self.scenario.state, ScenarioState.ARCHIVED)

    def test_cannot_start_draft(self):
        with self.assertRaises(InvalidStateTransition):
            self.scenario.start()

    def test_cannot_validate_twice(self):
        self.scenario.validate()
        with self.assertRaises(InvalidStateTransition):
            self.scenario.validate()

    def test_cannot_pause_validated(self):
        self.scenario.validate()
        with self.assertRaises(InvalidStateTransition):
            self.scenario.pause()

    def test_archived_is_terminal(self):
        self.scenario.archive()
        with self.assertRaises(InvalidStateTransition):
            self.scenario.validate()

    def test_clone_resets_to_draft_with_new_id(self):
        self.scenario.validate()
        clone = self.scenario.clone()
        self.assertNotEqual(clone.id, self.scenario.id)
        self.assertEqual(clone.state, ScenarioState.DRAFT)
        self.assertEqual(clone.hazard.kind, self.scenario.hazard.kind)

    def test_effective_island_applies_modifications(self):
        self.scenario.closed_route_ids.add("r-south-port")
        self.scenario.opened_shelter_ids.add("west-hall")
        self.scenario.extra_ferry_capacity = 100
        island = self.scenario.effective_island()
        self.assertTrue(island.routes["r-south-port"].closed)
        self.assertTrue(island.shelters["west-hall"].open)
        self.assertEqual(
            island.ports["main-port"].ferry_capacity_per_tick, 250)
        # original island untouched
        self.assertFalse(self.scenario.island.routes["r-south-port"].closed)


class TestHazards(unittest.TestCase):
    def setUp(self):
        self.island = build_synthetic_island()
        self.summit = self.island.zone("summit")
        self.south = self.island.zone("south-town")

    def test_ash_fall_ramps_and_has_fringe(self):
        hazard = AshFallHazard(["summit"], start_tick=0, peak_tick=10,
                               max_intensity=0.8)
        self.assertEqual(hazard.intensity_at(0, self.summit), 0.0)
        self.assertAlmostEqual(hazard.intensity_at(10, self.summit), 0.8)
        fringe = hazard.intensity_at(10, self.south)
        self.assertGreater(fringe, 0.0)
        self.assertLess(fringe, 0.8)

    def test_lava_confined_to_sector_and_blocks(self):
        hazard = LavaFlowHazard(["summit"], start_tick=0, peak_tick=5,
                                max_intensity=1.0)
        self.assertEqual(hazard.intensity_at(5, self.south), 0.0)
        route = self.island.routes["r-summit-north"]
        self.assertTrue(math.isinf(
            hazard.edge_weight_factor(5, route, self.island)))

    def test_gas_plume_sector_stronger_than_fringe(self):
        hazard = GasPlumeHazard(["summit"], start_tick=0, peak_tick=4,
                                max_intensity=0.9)
        self.assertGreater(hazard.intensity_at(6, self.summit),
                           hazard.intensity_at(6, self.south))

    def test_tsunami_sudden_then_decays(self):
        hazard = TsunamiAlertHazard(["port-zone"], start_tick=3,
                                    peak_tick=3, max_intensity=1.0)
        port = self.island.zone("port-zone")
        self.assertEqual(hazard.intensity_at(2, port), 0.0)
        self.assertEqual(hazard.intensity_at(3, port), 1.0)
        self.assertLess(hazard.intensity_at(20, port), 0.5)
        self.assertEqual(hazard.intensity_at(3, self.summit), 0.0)

    def test_hazard_validation(self):
        with self.assertRaises(ValidationError):
            AshFallHazard(["summit"], start_tick=5, peak_tick=2)
        with self.assertRaises(ValidationError):
            AshFallHazard(["summit"], max_intensity=2.0)

    def test_hazard_round_trip(self):
        from aeolian_shield.domain import Hazard
        hazard = LavaFlowHazard(["summit", "north-coast"], peak_tick=7)
        restored = Hazard.from_dict(hazard.to_dict())
        self.assertIsInstance(restored, LavaFlowHazard)
        self.assertEqual(restored.sector_zone_ids,
                         {"summit", "north-coast"})


class TestUsersAndConfig(unittest.TestCase):
    def test_role_permissions_are_polymorphic(self):
        self.assertTrue(Planner().can("run"))
        self.assertTrue(MunicipalOperator().can("issue_alert"))
        self.assertTrue(ShelterManager().can("allocate"))
        self.assertFalse(ShelterManager().can("run"))
        self.assertTrue(Citizen().can("view"))
        self.assertFalse(Citizen().can("create_scenario"))

    def test_user_for_role(self):
        self.assertIsInstance(user_for_role("planner"), Planner)
        self.assertIsInstance(user_for_role("citizen"), Citizen)
        with self.assertRaises(ValidationError):
            user_for_role("superuser")

    def test_config_is_singleton(self):
        AppConfig.reset_for_tests()
        first, second = AppConfig(), AppConfig.get_instance()
        self.assertIs(first, second)
        first.configure(port=9999)
        self.assertEqual(AppConfig.get_instance().port, 9999)
        AppConfig.reset_for_tests()
        self.assertEqual(AppConfig.get_instance().port, 8000)


class TestIslandSeed(unittest.TestCase):
    def test_synthetic_island_shape(self):
        island = build_synthetic_island()
        self.assertTrue(island.synthetic)
        self.assertGreaterEqual(len(island.zones), 8)
        self.assertGreaterEqual(len(island.shelters), 3)
        self.assertGreaterEqual(len(island.ports), 1)
        self.assertEqual(island.total_population, 6700)
        self.assertEqual(island.vulnerable_population, 1340)
        self.assertTrue(any(g.vulnerable for g in island.groups))

    def test_zone_validation(self):
        with self.assertRaises(ValidationError):
            Zone("z", "Z", ZoneKind.RESIDENTIAL, 0, 0, 10, 20)

    def test_shelter_effective_capacity_limited_by_supplies(self):
        shelter = Shelter("s", "S", "z", capacity=100, supplies=40)
        self.assertEqual(shelter.effective_capacity, 40)
        self.assertEqual(Shelter("s2", "S2", "z", 100).effective_capacity,
                         100)


if __name__ == "__main__":
    unittest.main()
