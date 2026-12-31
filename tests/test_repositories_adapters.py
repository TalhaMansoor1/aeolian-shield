"""Integration tests: Repository implementations and Adapters.

The same scenario must round-trip identically through all three
repositories (Repository pattern: identical behaviour).
"""
import io
import os
import tempfile
import unittest

from aeolian_shield.adapters import (
    ConsoleNotificationAdapter, FileNotificationAdapter,
    GeoJsonImportAdapter, ICalendarAlertAdapter)
from aeolian_shield.domain import Alert, AlertLevel
from aeolian_shield.errors import NotFoundError, ValidationError
from aeolian_shield.repositories import (
    InMemoryScenarioRepository, JsonScenarioRepository,
    SqliteScenarioRepository)
from aeolian_shield.seed import build_default_scenario


class RepositoryBehaviour:
    """Shared behaviour checks, run against each implementation."""

    def make_repo(self):  # pragma: no cover - overridden
        raise NotImplementedError

    def test_round_trip(self):
        repo = self.make_repo()
        scenario = build_default_scenario()
        scenario.validate()
        repo.save(scenario)
        restored = repo.get(scenario.id)
        self.assertEqual(restored.to_dict(), scenario.to_dict())

    def test_list_delete_and_not_found(self):
        repo = self.make_repo()
        first = build_default_scenario("Alpha")
        second = build_default_scenario("Beta")
        repo.save(second)
        repo.save(first)
        self.assertEqual([s.name for s in repo.list()], ["Alpha", "Beta"])
        self.assertTrue(repo.exists(first.id))
        repo.delete(first.id)
        self.assertFalse(repo.exists(first.id))
        with self.assertRaises(NotFoundError):
            repo.get(first.id)
        with self.assertRaises(NotFoundError):
            repo.delete(first.id)

    def test_stored_state_isolated_from_caller_mutation(self):
        repo = self.make_repo()
        scenario = build_default_scenario()
        repo.save(scenario)
        fetched = repo.get(scenario.id)
        fetched.name = "Mutated"
        fetched.closed_route_ids.add("r-south-port")
        again = repo.get(scenario.id)
        self.assertNotEqual(again.name, "Mutated")
        self.assertNotIn("r-south-port", again.closed_route_ids)


class TestInMemoryRepository(RepositoryBehaviour, unittest.TestCase):
    def make_repo(self):
        return InMemoryScenarioRepository()


class TestJsonRepository(RepositoryBehaviour, unittest.TestCase):
    def make_repo(self):
        tmp = tempfile.mkdtemp()
        return JsonScenarioRepository(os.path.join(tmp, "scenarios.json"))


class TestSqliteRepository(RepositoryBehaviour, unittest.TestCase):
    def make_repo(self):
        return SqliteScenarioRepository(":memory:")

    def test_sqlite_file_persists_across_instances(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "scenarios.db")
            scenario = build_default_scenario()
            repo = SqliteScenarioRepository(path)
            repo.save(scenario)
            repo.close()
            reopened = SqliteScenarioRepository(path)
            self.assertEqual(reopened.get(scenario.id).name, scenario.name)
            reopened.close()


class TestAdapters(unittest.TestCase):
    def test_console_adapter(self):
        stream = io.StringIO()
        adapter = ConsoleNotificationAdapter(stream=stream)
        adapter.send(Alert(AlertLevel.WARNING, "Ash rising", tick=3))
        self.assertIn("WARNING", stream.getvalue())
        self.assertEqual(len(adapter.sent), 1)

    def test_file_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "alerts.log")
            FileNotificationAdapter(path).send(
                Alert(AlertLevel.INFO, "Started", tick=0))
            with open(path, encoding="utf-8") as fh:
                self.assertIn("Started", fh.read())

    def test_geojson_import(self):
        data = {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature",
                 "properties": {"id": "town", "name": "Town",
                                "kind": "residential", "population": 500,
                                "vulnerable_population": 100},
                 "geometry": {"type": "Point", "coordinates": [10, 10]}},
                {"type": "Feature",
                 "properties": {"id": "hall", "name": "Hall",
                                "kind": "shelter", "capacity": 400},
                 "geometry": {"type": "Point", "coordinates": [20, 10]}},
                {"type": "Feature",
                 "properties": {"id": "dock", "name": "Dock",
                                "kind": "port",
                                "ferry_capacity_per_tick": 80},
                 "geometry": {"type": "Point", "coordinates": [30, 10]}},
                {"type": "Feature",
                 "properties": {"id": "r1", "from": "town", "to": "hall",
                                "capacity_per_tick": 200},
                 "geometry": {"type": "LineString",
                              "coordinates": [[10, 10], [20, 10]]}},
            ],
        }
        island = GeoJsonImportAdapter().import_island(data)
        self.assertEqual(island.total_population, 500)
        self.assertEqual(len(island.shelters), 1)
        self.assertEqual(len(island.ports), 1)
        self.assertIn("r1", island.routes)
        with self.assertRaises(ValidationError):
            GeoJsonImportAdapter().import_island({"type": "Nope"})

    def test_icalendar_export(self):
        alerts = [Alert(AlertLevel.EMERGENCY, "Evacuate; now", tick=5,
                        scenario_id="s1")]
        text = ICalendarAlertAdapter().export(alerts)
        self.assertIn("BEGIN:VCALENDAR", text)
        self.assertIn("DTSTART:20270101T090500Z", text)
        self.assertIn("Evacuate\\; now", text)  # escaped separator
        self.assertIn("not a real", text)


if __name__ == "__main__":
    unittest.main()
