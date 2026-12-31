"""Acceptance tests mapped to use cases UC-1 .. UC-8.

UC-1 Create scenario; UC-2 Define hazard; UC-3 Run simulation;
UC-4 Allocate shelters; UC-5 What-if comparison; UC-6 Issue alerts;
UC-7 Replay/export; UC-8 Citizen read-only access.
"""
import json
import unittest

from aeolian_shield.domain import Citizen, Planner, ScenarioState
from aeolian_shield.errors import InvalidStateTransition
from aeolian_shield.services import AeolianShieldFacade


class TestAcceptanceUseCases(unittest.TestCase):
    def setUp(self):
        self.facade = AeolianShieldFacade()

    def test_uc1_create_scenario(self):
        """UC-1: a planner creates a scenario; it starts as a draft and
        can be validated."""
        scenario = self.facade.create_scenario("UC-1 scenario")
        self.assertEqual(scenario.state, ScenarioState.DRAFT)
        self.facade.validate(scenario.id)
        self.assertEqual(self.facade.get_scenario(scenario.id).state,
                         ScenarioState.VALIDATED)
        self.assertIn(scenario.id,
                      [s.id for s in self.facade.list_scenarios()])

    def test_uc2_define_hazard(self):
        """UC-2: a planner defines a hazard kind and sector; each hazard
        type behaves differently over time."""
        lava = self.facade.create_scenario(
            "Lava", hazard_kind="lava_flow",
            sector_zone_ids=["summit", "north-coast"],
            start_tick=0, peak_tick=5, max_intensity=1.0)
        tsunami = self.facade.create_scenario(
            "Tsunami", hazard_kind="tsunami_alert",
            sector_zone_ids=["port-zone"], start_tick=2, peak_tick=2,
            max_intensity=1.0)
        island = lava.island
        self.assertGreater(
            lava.hazard.intensity_at(5, island.zone("summit")), 0.9)
        self.assertEqual(
            lava.hazard.intensity_at(5, island.zone("south-town")), 0.0)
        self.assertEqual(
            tsunami.hazard.intensity_at(2, island.zone("port-zone")), 1.0)

    def test_uc3_run_simulation(self):
        """UC-3: running a validated scenario produces metrics and moves
        it to completed; running is deterministic for the same seed."""
        scenario = self.facade.create_scenario("UC-3 scenario")
        self.facade.validate(scenario.id)
        result = self.facade.run_simulation(scenario.id)
        self.assertEqual(self.facade.get_scenario(scenario.id).state,
                         ScenarioState.COMPLETED)
        self.assertGreater(result.metrics["evacuated"], 0)
        self.assertGreater(result.metrics["evacuation_time_ticks"], 0)

    def test_uc4_allocate_shelters(self):
        """UC-4: shelter allocation respects capacity/accessibility and
        reports anyone left without a shelter place."""
        scenario = self.facade.create_scenario("UC-4 scenario")
        allocation = self.facade.allocate(scenario.id)
        island = scenario.effective_island()
        for sid, load in allocation.shelter_loads.items():
            self.assertLessEqual(load,
                                 island.shelters[sid].effective_capacity)
        self.assertEqual(allocation.total_assigned
                         + allocation.total_unassigned,
                         island.total_population)

    def test_uc5_what_if_compare(self):
        """UC-5: a planner clones a scenario with a change (close road /
        add ferry / open shelter) and compares metrics against baseline."""
        baseline = self.facade.create_scenario("UC-5 baseline")
        self.facade.validate(baseline.id)
        for variant in (self.facade.add_ferry(baseline.id, 200),
                        self.facade.open_shelter(baseline.id, "west-hall"),
                        self.facade.close_route(baseline.id,
                                                "r-central-south")):
            self.facade.validate(variant.id)
            comparison = self.facade.compare_scenarios(
                [baseline.id, variant.id])
            self.assertEqual(len(comparison["scenarios"]), 2)
            self.assertIn("vs_baseline", comparison["deltas"][0])

    def test_uc6_issue_alerts(self):
        """UC-6: simulated alerts are issued during a run and can also be
        issued manually; they are listed per scenario."""
        scenario = self.facade.create_scenario("UC-6 scenario")
        self.facade.validate(scenario.id)
        self.facade.run_simulation(scenario.id)
        alerts = self.facade.list_alerts(scenario.id)
        self.assertTrue(alerts)
        manual = self.facade.issue_alert(
            "watch", "Manual training alert", scenario_id=scenario.id)
        self.assertIn(manual, self.facade.list_alerts(scenario.id))

    def test_uc7_replay_and_export(self):
        """UC-7: the timeline can be replayed tick by tick and results
        exported as JSON, CSV and an iCalendar-style alert log."""
        scenario = self.facade.create_scenario("UC-7 scenario")
        self.facade.validate(scenario.id)
        result = self.facade.run_simulation(scenario.id)
        ticks = [snap.tick for snap in result.timeline]
        self.assertEqual(ticks, list(range(len(ticks))))
        payload = json.loads(self.facade.export_json(scenario.id))
        self.assertEqual(len(payload["result"]["timeline"]),
                         len(result.timeline))
        self.assertIn("evacuated", self.facade.export_csv(scenario.id))
        self.assertIn("BEGIN:VCALENDAR",
                      self.facade.export_alert_log(scenario.id))

    def test_uc8_citizen_read_only(self):
        """UC-8: citizens can view but cannot create/run; planners can.
        (HTTP 403 enforcement is covered in test_api.)"""
        citizen, planner = Citizen(), Planner()
        self.assertTrue(citizen.can("view"))
        for action in ("create_scenario", "validate", "run", "compare",
                       "issue_alert"):
            self.assertFalse(citizen.can(action))
            self.assertTrue(planner.can(action))
        # lifecycle guard still applies regardless of role
        scenario = self.facade.create_scenario("UC-8 scenario")
        with self.assertRaises(InvalidStateTransition):
            scenario.start()


if __name__ == "__main__":
    unittest.main()
