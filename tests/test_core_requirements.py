"""Integration tests for the lecturer's four core-requirement areas:

1. Data/Repository/DB CRUD + persistence + formulae
2. Third-party services (Leaflet/OSM GeoJSON, Open-Meteo weather fallback)
3. Complex custom logic (evacuation policy DSL driving the engine)
4. NFRs/architecture (auth/RBAC, encryption export, performance cache)
"""
import json
import threading
import unittest
import urllib.error
import urllib.request

from aeolian_shield.api import create_server, island_geojson
from aeolian_shield.policy import DEMO_POLICY_SOURCE
from aeolian_shield.repositories import (InMemoryDocumentRepository,
                                         JsonDocumentRepository,
                                         SqliteDocumentRepository,
                                         migrate_document)
from aeolian_shield.security import AuthService, PassthroughCipher
from aeolian_shield.services import AeolianShieldFacade
from aeolian_shield.simulation import (congestion_ratio, evacuation_rate,
                                       shelter_load_ratio,
                                       vulnerable_coverage)
from aeolian_shield.weather import OpenMeteoAdapter


class TestFormulae(unittest.TestCase):
    def test_data_handling_formulae(self):
        self.assertAlmostEqual(evacuation_rate(6700, 6700), 1.0)
        self.assertAlmostEqual(evacuation_rate(3350, 6700), 0.5)
        self.assertEqual(evacuation_rate(0, 0), 1.0)
        self.assertAlmostEqual(vulnerable_coverage(670, 1340), 0.5)
        self.assertAlmostEqual(shelter_load_ratio(900, 1800), 0.5)
        self.assertAlmostEqual(congestion_ratio(250, 500), 0.5)
        self.assertEqual(congestion_ratio(10, 0), 0.0)


class TestDocumentRepositories(unittest.TestCase):
    def _crud(self, repo):
        repo.save("a", {"id": "a", "v": 1})
        self.assertEqual(repo.get("a")["v"], 1)
        repo.save("a", {"id": "a", "v": 2})
        self.assertEqual(repo.list()[0]["v"], 2)
        repo.delete("a")
        with self.assertRaises(Exception):
            repo.get("a")

    def test_all_document_repositories_crud(self):
        import tempfile, os
        self._crud(InMemoryDocumentRepository("policies"))
        self._crud(SqliteDocumentRepository("policies"))
        with tempfile.TemporaryDirectory() as tmp:
            self._crud(JsonDocumentRepository(
                "policies", os.path.join(tmp, "policies.json")))

    def test_schema_migration_v1_to_v2(self):
        old = {"id": "s1", "name": "old"}
        migrated = migrate_document("scenario", old)
        self.assertEqual(migrated["schema_version"], 2)
        self.assertIsNone(migrated["policy_id"])
        self.assertEqual(migrated["version"], 1)


class TestFacadeCrudAndPolicy(unittest.TestCase):
    def setUp(self):
        self.facade = AeolianShieldFacade()

    def _scenario(self, name="CRUD scenario"):
        return self.facade.create_scenario(
            name, hazard_kind="ash_fall",
            sector_zone_ids=["summit", "north-coast", "east-village"],
            start_tick=0, peak_tick=12, max_intensity=0.8)

    def test_scenario_crud_and_state_guard(self):
        scenario = self._scenario()
        updated = self.facade.update_scenario(
            scenario.id, {"name": "Renamed", "max_ticks": 40})
        self.assertEqual(updated.name, "Renamed")
        self.assertEqual(updated.version, 2)
        self.facade.validate(scenario.id)
        with self.assertRaises(Exception):  # validated: clone-to-edit
            self.facade.update_scenario(scenario.id, {"name": "Nope"})
        clone = self.facade.clone_scenario(scenario.id, "Editable copy")
        self.assertEqual(clone.state.value, "draft")
        self.facade.delete_scenario(clone.id)
        with self.assertRaises(Exception):
            self.facade.get_scenario(clone.id)

    def test_policy_crud_versioning_and_validation(self):
        record = self.facade.create_policy(DEMO_POLICY_SOURCE)
        self.assertEqual(record["version"], 1)
        updated = self.facade.update_policy(
            record["id"],
            source=DEMO_POLICY_SOURCE.replace(">= 0.70", ">= 0.60"))
        self.assertEqual(updated["version"], 2)
        self.assertEqual(len(updated["history"]), 1)
        with self.assertRaises(Exception):
            self.facade.create_policy("POLICY broken\nWHEN tick >> 1")
        feedback = self.facade.validate_policy_source(
            "POLICY x\nWHEN tick >= THEN OPEN shelter west-hall")
        self.assertFalse(feedback["valid"])
        self.assertIsNotNone(feedback["errors"][0]["line"])
        self.facade.delete_policy(record["id"])
        self.assertEqual(self.facade.list_policies(), [])

    def test_policy_drives_simulation_deterministically(self):
        baseline = self._scenario("baseline")
        self.facade.validate(baseline.id)
        base_result = self.facade.run_simulation(baseline.id)
        policy = self.facade.seed_demo_policy()
        driven = self._scenario("policy-driven")
        self.facade.attach_policy(driven.id, policy["id"])
        self.facade.validate(driven.id)
        result = self.facade.run_simulation(driven.id)
        self.assertEqual(result.metrics["policy_name"], "ash_response")
        self.assertGreaterEqual(result.metrics["policy_firing_count"], 4)
        self.assertGreater(result.metrics["shelter_loads"]["west-hall"], 0)
        self.assertLess(result.metrics["evacuation_time_ticks"],
                        base_result.metrics["evacuation_time_ticks"])
        again = self.facade.run_simulation(driven.id)
        self.assertEqual(again.metrics, result.metrics)

    def test_weather_fallback_modulates_sector(self):
        adapter = OpenMeteoAdapter(
            fetch=lambda url, timeout: (_ for _ in ()).throw(
                OSError("offline")))
        facade = AeolianShieldFacade(weather_adapter=adapter)
        scenario = facade.create_scenario(
            "weather", hazard_kind="ash_fall",
            sector_zone_ids=["summit"], start_tick=0, peak_tick=12,
            max_intensity=0.8)
        facade.validate(scenario.id)
        result = facade.run_simulation(scenario.id, use_weather=True)
        self.assertEqual(result.weather["source"], "synthetic-fallback")
        self.assertIn("plume_drift", result.weather)

    def test_user_crud_and_encrypted_export(self):
        account = self.facade.create_user(
            "newplanner", "newplanner-pass", "planner")
        self.assertEqual(
            self.facade.get_user(account.id).username, "newplanner")
        self.facade.update_user(account.id, role="operator")
        self.assertEqual(self.facade.get_user(account.id).role, "operator")
        self.facade.delete_user(account.id)
        # at-rest encryption of the credential store (cipher injected)
        auth = AuthService(cipher=PassthroughCipher(), iterations=1000)
        auth.create_account("secretuser", "secretuser-pass", "citizen")
        state = auth.export_state()
        stored = state["accounts"][0]["password_hash"]
        self.assertTrue(stored.startswith("enc:v1:"))
        self.assertNotIn("secretuser-pass", json.dumps(state))


class TestHttpCoreRequirements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facade = AeolianShieldFacade()
        cls.server = create_server("127.0.0.1", 0, cls.facade)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()
        cls.tokens = {}
        for user in ("admin", "planner", "citizen"):
            _, payload = cls._raw("POST", "/api/auth/login",
                                  {"username": user,
                                   "password": f"{user}-demo-pass"})
            cls.tokens[user] = payload["token"]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    @classmethod
    def _raw(cls, method, path, body=None, token=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{cls.port}{path}", data=data,
            method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def call(self, method, path, body=None, user="planner"):
        return self._raw(method, path, body,
                         token=self.tokens.get(user) if user else None)

    def test_auth_401_403_and_login(self):
        status, _ = self.call("GET", "/api/scenarios", user=None)
        self.assertEqual(status, 401)
        status, _ = self._raw("POST", "/api/auth/login",
                              {"username": "planner",
                               "password": "wrong-password"})
        self.assertEqual(status, 401)
        status, _ = self.call("POST", "/api/scenarios",
                              {"name": "citizen attempt"}, user="citizen")
        self.assertEqual(status, 403)
        status, me = self.call("GET", "/api/auth/me", user="admin")
        self.assertEqual(me["account"]["role"], "admin")

    def test_scenario_policy_user_crud_over_http(self):
        status, created = self.call("POST", "/api/scenarios",
                                    {"name": "HTTP CRUD"})
        self.assertEqual(status, 201)
        sid = created["id"]
        status, updated = self.call("PATCH", f"/api/scenarios/{sid}",
                                    {"name": "HTTP CRUD v2"})
        self.assertEqual((status, updated["version"]), (200, 2))
        status, policy = self.call("POST", "/api/policies",
                                   {"source": DEMO_POLICY_SOURCE})
        self.assertEqual(status, 201)
        status, attached = self.call(
            "POST", f"/api/scenarios/{sid}/policy",
            {"policy_id": policy["id"]})
        self.assertEqual(status, 200)
        self.assertTrue(attached["has_policy"])
        status, _ = self.call("DELETE", f"/api/policies/{policy['id']}")
        self.assertEqual(status, 200)
        # users: admin only
        status, _ = self.call("GET", "/api/users", user="planner")
        self.assertEqual(status, 403)
        status, user = self.call(
            "POST", "/api/users",
            {"username": "httpuser", "password": "httpuser-pass",
             "role": "citizen"}, user="admin")
        self.assertEqual(status, 201)
        self.assertNotIn("password_hash", user)
        status, _ = self.call("DELETE", f"/api/users/{user['id']}",
                              user="admin")
        self.assertEqual(status, 200)
        status, _ = self.call("DELETE", f"/api/scenarios/{sid}")
        self.assertEqual(status, 200)

    def test_geojson_and_weather_endpoints(self):
        status, geo = self.call("GET", "/api/island/geojson",
                                user="citizen")
        self.assertEqual(status, 200)
        layers = {f["properties"]["layer"] for f in geo["features"]}
        self.assertTrue({"zones", "routes", "shelters", "ports"}
                        <= layers)
        status, weather = self.call("GET", "/api/weather?offline=1",
                                    user="citizen")
        self.assertEqual(status, 200)
        self.assertEqual(weather["source"], "synthetic-fallback")
        self.assertIn("compass", weather["plume_drift"])

    def test_policy_validate_endpoint_feedback(self):
        status, feedback = self.call(
            "POST", "/api/policies/validate",
            {"source": "POLICY x\nWHEN nope >= 1 THEN ALERT warning"})
        self.assertEqual(status, 200)
        self.assertFalse(feedback["valid"])
        self.assertTrue(feedback["errors"])


if __name__ == "__main__":
    unittest.main()


class TestUseCases9And10(unittest.TestCase):
    """UC-9 manage evacuation policy; UC-10 log in / administer users."""

    def test_uc9_policy_management_lifecycle(self):
        facade = AeolianShieldFacade()
        feedback = facade.validate_policy_source(DEMO_POLICY_SOURCE)
        self.assertTrue(feedback["valid"])
        record = facade.create_policy(DEMO_POLICY_SOURCE)
        scenario = facade.create_scenario(
            "UC-9", hazard_kind="ash_fall",
            sector_zone_ids=["summit", "north-coast", "east-village"],
            start_tick=0, peak_tick=12, max_intensity=0.8)
        facade.attach_policy(scenario.id, record["id"])
        facade.validate(scenario.id)
        result = facade.run_simulation(scenario.id)
        self.assertGreater(result.metrics["policy_firing_count"], 0)

    def test_uc10_login_and_admin_user_management(self):
        facade = AeolianShieldFacade()
        login = facade.login("planner", "planner-demo-pass")
        claims = facade.authenticate_token(login["token"])
        self.assertEqual(claims["role"], "planner")
        with self.assertRaises(Exception):
            facade.login("planner", "not-the-password")
        account = facade.create_user("trainee", "trainee-pass", "citizen")
        self.assertIn(account.id,
                      [a.id for a in facade.list_users()])
        facade.delete_user(account.id)
