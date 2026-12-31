"""Integration tests: simulation engine, services, Facade, exports."""
import csv
import io
import json
import unittest

from aeolian_shield.adapters import ConsoleNotificationAdapter
from aeolian_shield.domain import AlertLevel, ScenarioState
from aeolian_shield.errors import NotFoundError, ValidationError
from aeolian_shield.patterns import EventBus, HazardFactory, ScenarioFactory
from aeolian_shield.seed import build_synthetic_island
from aeolian_shield.services import AeolianShieldFacade


def make_facade_with_baseline():
    facade = AeolianShieldFacade()
    scenario = facade.create_scenario(
        "Baseline", hazard_kind="ash_fall",
        sector_zone_ids=["summit", "north-coast", "east-village"],
        start_tick=0, peak_tick=12, max_intensity=0.8)
    facade.validate(scenario.id)
    return facade, scenario


class TestSimulationEngine(unittest.TestCase):
    def test_end_to_end_metrics(self):
        facade, scenario = make_facade_with_baseline()
        result = facade.run_simulation(scenario.id)
        metrics = result.metrics
        for key in ("evacuation_time_ticks", "evacuated", "unassigned",
                    "shelter_loads", "bottleneck_routes",
                    "vulnerable_coverage"):
            self.assertIn(key, metrics)
        self.assertEqual(metrics["total_population"], 6700)
        self.assertEqual(metrics["evacuated"] + metrics["unassigned"], 6700)
        self.assertGreater(metrics["evacuated"], 0)
        self.assertLessEqual(metrics["vulnerable_coverage"], 1.0)
        self.assertTrue(metrics["bottleneck_routes"])
        self.assertEqual(facade.get_scenario(scenario.id).state,
                         ScenarioState.COMPLETED)

    def test_shelter_loads_within_capacity(self):
        facade, scenario = make_facade_with_baseline()
        result = facade.run_simulation(scenario.id)
        island = build_synthetic_island()
        for sid, load in result.metrics["shelter_loads"].items():
            self.assertLessEqual(
                load, island.shelters[sid].effective_capacity)

    def test_deterministic_for_same_seed(self):
        facade1, scenario1 = make_facade_with_baseline()
        facade2, scenario2 = make_facade_with_baseline()
        result1 = facade1.run_simulation(scenario1.id)
        result2 = facade2.run_simulation(scenario2.id)
        self.assertEqual(result1.metrics, result2.metrics)
        self.assertEqual([t.to_dict() for t in result1.timeline],
                         [t.to_dict() for t in result2.timeline])

    def test_timeline_is_replayable_and_monotonic(self):
        facade, scenario = make_facade_with_baseline()
        result = facade.run_simulation(scenario.id)
        self.assertGreater(len(result.timeline), 3)
        evacuated = [t.evacuated for t in result.timeline]
        self.assertEqual(evacuated, sorted(evacuated))
        self.assertEqual(evacuated[-1], result.metrics["evacuated"])
        for snap in result.timeline:
            accounted = snap.evacuated + snap.in_transit + snap.waiting
            self.assertEqual(accounted, 6700)

    def test_alerts_generated_during_run(self):
        facade, scenario = make_facade_with_baseline()
        result = facade.run_simulation(scenario.id)
        self.assertTrue(result.alerts)
        self.assertTrue(any(a.level == AlertLevel.WARNING
                            for a in result.alerts))
        self.assertTrue(facade.list_alerts(scenario.id))

    def test_rerun_completed_scenario(self):
        facade, scenario = make_facade_with_baseline()
        first = facade.run_simulation(scenario.id)
        second = facade.run_simulation(scenario.id)
        self.assertEqual(first.metrics, second.metrics)

    def test_unknown_scenario_raises(self):
        facade = AeolianShieldFacade()
        with self.assertRaises(NotFoundError):
            facade.run_simulation("nope")
        with self.assertRaises(NotFoundError):
            facade.get_result("nope")


class TestWhatIfAndCompare(unittest.TestCase):
    def test_add_ferry_does_not_worsen_evacuation_time(self):
        facade, baseline = make_facade_with_baseline()
        variant = facade.add_ferry(baseline.id, capacity=200)
        facade.validate(variant.id)
        comparison = facade.compare_scenarios([baseline.id, variant.id])
        base_time = comparison["scenarios"][0]["metrics"][
            "evacuation_time_ticks"]
        variant_time = comparison["scenarios"][1]["metrics"][
            "evacuation_time_ticks"]
        self.assertLess(variant_time, base_time)
        self.assertIn("evacuation_time_ticks",
                      comparison["deltas"][0]["vs_baseline"])

    def test_open_shelter_reduces_unassigned_allocation(self):
        facade, baseline = make_facade_with_baseline()
        variant = facade.open_shelter(baseline.id, "west-hall")
        facade.validate(variant.id)
        comparison = facade.compare_scenarios([baseline.id, variant.id])
        self.assertLess(
            comparison["scenarios"][1]["metrics"]["allocation_unassigned"],
            comparison["scenarios"][0]["metrics"]["allocation_unassigned"])

    def test_close_route_reroutes_and_still_evacuates(self):
        facade, baseline = make_facade_with_baseline()
        variant = facade.close_route(baseline.id, "r-south-port")
        facade.validate(variant.id)
        base_result = facade.run_simulation(baseline.id)
        variant_result = facade.run_simulation(variant.id)
        self.assertGreaterEqual(
            variant_result.metrics["evacuation_time_ticks"],
            base_result.metrics["evacuation_time_ticks"])
        self.assertEqual(variant_result.metrics["evacuated"], 6700)

    def test_what_if_validation(self):
        facade, baseline = make_facade_with_baseline()
        with self.assertRaises(NotFoundError):
            facade.close_route(baseline.id, "r-nope")
        with self.assertRaises(NotFoundError):
            facade.open_shelter(baseline.id, "nope")
        with self.assertRaises(ValidationError):
            facade.what_if(baseline.id, "teleport_everyone")
        with self.assertRaises(ValidationError):
            facade.add_ferry(baseline.id, capacity=0)


class TestExportsAndServices(unittest.TestCase):
    def setUp(self):
        self.facade, self.scenario = make_facade_with_baseline()
        self.facade.run_simulation(self.scenario.id)

    def test_export_json(self):
        payload = json.loads(self.facade.export_json(self.scenario.id))
        self.assertTrue(payload["synthetic"])
        self.assertIn("metrics", payload["result"])
        self.assertIn("timeline", payload["result"])

    def test_export_csv(self):
        text = self.facade.export_csv(self.scenario.id)
        rows = list(csv.reader(io.StringIO(text)))
        flat = [cell for row in rows for cell in row]
        self.assertIn("evacuation_time_ticks", flat)
        self.assertIn("tick", flat)

    def test_export_alert_log_is_icalendar(self):
        text = self.facade.export_alert_log(self.scenario.id)
        self.assertIn("BEGIN:VCALENDAR", text)
        self.assertIn("BEGIN:VEVENT", text)
        self.assertIn("END:VCALENDAR", text)

    def test_allocation_service(self):
        allocation = self.facade.allocate(self.scenario.id)
        self.assertEqual(allocation.total_assigned
                         + allocation.total_unassigned, 6700)

    def test_alert_service_uses_channel(self):
        channel = ConsoleNotificationAdapter(stream=io.StringIO())
        facade = AeolianShieldFacade(notification_channel=channel)
        alert = facade.issue_alert("warning", "Test alert", tick=1)
        self.assertEqual(channel.sent, [alert])
        with self.assertRaises(ValidationError):
            facade.issue_alert("catastrophic", "bad level")


class TestPatterns(unittest.TestCase):
    def test_event_bus_observer(self):
        bus = EventBus()
        received = []
        handler = bus.subscribe(
            "ping", lambda event, payload: received.append(payload))
        self.assertEqual(bus.publish("ping", 42), 1)
        self.assertEqual(received, [42])
        self.assertTrue(bus.unsubscribe("ping", handler))
        self.assertEqual(bus.publish("ping", 7), 0)
        self.assertEqual(len(bus.history), 2)

    def test_factories(self):
        hazard = HazardFactory.create("lava_flow", ["summit"])
        self.assertEqual(hazard.kind, "lava_flow")
        with self.assertRaises(ValidationError):
            HazardFactory.create("meteor", ["summit"])
        scenario = ScenarioFactory.create(
            "Factory scenario", build_synthetic_island(),
            hazard_kind="gas_plume", sector_zone_ids=["summit"])
        self.assertEqual(scenario.hazard.kind, "gas_plume")
        self.assertEqual(scenario.state, ScenarioState.DRAFT)


if __name__ == "__main__":
    unittest.main()
