"""Real-HTTP API tests: server on an ephemeral port in a thread.

Authentication is real: tests log in with the seeded demo accounts and
send signed bearer tokens.  ``role=`` in the helper means "act as that
demo user", not a trusted header.
"""
import json
import threading
import unittest
import urllib.error
import urllib.request

from aeolian_shield.api import create_server
from aeolian_shield.services import AeolianShieldFacade


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facade = AeolianShieldFacade()
        cls.server = create_server("127.0.0.1", 0, cls.facade)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    _tokens = {}
    _demo_users = {"admin": "admin", "planner": "planner",
                   "operator": "operator", "shelter_manager": "shelter",
                   "citizen": "citizen"}

    def token_for(self, role):
        if role not in self._tokens:
            username = self._demo_users[role]
            status, payload = self.request_json(
                "POST", "/api/auth/login",
                {"username": username,
                 "password": f"{username}-demo-pass"})
            assert status == 200, payload
            self._tokens[role] = payload["token"]
        return self._tokens[role]

    def request(self, method, path, body=None, role=None, raw=None,
                token=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = raw if raw is not None else (
            json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token is None and role:
            token = self.token_for(role)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                text = response.read().decode()
                return response.status, text
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode()

    def request_json(self, *args, **kwargs):
        status, text = self.request(*args, **kwargs)
        return status, json.loads(text)


class TestApi(ApiTestCase):
    def test_health(self):
        status, payload = self.request_json("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["synthetic"])

    def test_island(self):
        status, payload = self.request_json("GET", "/api/island",
                                            role="citizen")
        self.assertEqual(status, 200)
        self.assertEqual(payload["total_population"], 6700)
        self.assertTrue(payload["zones"])

    def test_home_page_is_multi_page_app_shell(self):
        # Premium redesign: / serves the design-system SPA shell; the
        # pages themselves live in /static/app.js (see tests/test_ui.py).
        status, text = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Aeolian Shield", text)
        self.assertIn("SYNTHETIC", text.upper())
        self.assertIn("leaflet", text.lower())
        self.assertIn("static/app.css", text)
        self.assertIn("static/app.js", text)

    def test_create_validate_run_result_flow(self):
        status, created = self.request_json(
            "POST", "/api/scenarios",
            {"name": "API scenario", "hazard_kind": "ash_fall",
             "sector_zone_ids": ["summit", "north-coast"]},
            role="planner")
        self.assertEqual(status, 201)
        sid = created["id"]
        status, validated = self.request_json(
            "POST", f"/api/scenarios/{sid}/validate", {}, role="operator")
        self.assertEqual(status, 200)
        self.assertEqual(validated["state"], "validated")
        status, result = self.request_json(
            "POST", f"/api/scenarios/{sid}/run", {}, role="planner")
        self.assertEqual(status, 200)
        self.assertIn("evacuation_time_ticks", result["metrics"])
        self.assertTrue(result["timeline"])
        status, fetched = self.request_json(
            "GET", f"/api/scenarios/{sid}/result", role="planner")
        self.assertEqual(status, 200)
        self.assertEqual(fetched["metrics"], result["metrics"])
        status, alerts = self.request_json("GET", "/api/alerts",
                                           role="planner")
        self.assertEqual(status, 200)
        self.assertTrue(alerts)

    def test_citizen_is_read_only(self):
        status, _ = self.request_json(
            "POST", "/api/scenarios", {"name": "Nope"}, role="citizen")
        self.assertEqual(status, 403)
        # no token at all: 401 (the X-Role header is not trusted)
        status, _ = self.request_json(
            "POST", "/api/scenarios", {"name": "Nope"})
        self.assertEqual(status, 401)
        # ...but citizens may read
        status, _ = self.request_json("GET", "/api/scenarios",
                                      role="citizen")
        self.assertEqual(status, 200)

    def test_compare_endpoint_with_what_if(self):
        _, created = self.request_json(
            "POST", "/api/scenarios", {"name": "Compare base"},
            role="planner")
        sid = created["id"]
        self.request_json("POST", f"/api/scenarios/{sid}/validate", {},
                          role="planner")
        status, comparison = self.request_json(
            "POST", "/api/compare",
            {"base_id": sid, "variant": "add_ferry",
             "params": {"capacity": 200}}, role="planner")
        self.assertEqual(status, 200)
        self.assertEqual(len(comparison["scenarios"]), 2)
        self.assertTrue(comparison["deltas"])

    def test_unknown_scenario_404_and_bad_json_400(self):
        status, _ = self.request_json("GET", "/api/scenarios/nope/result",
                                      role="planner")
        self.assertEqual(status, 404)
        status, _ = self.request("POST", "/api/scenarios", raw=b"{bad json",
                                 role="planner")
        self.assertEqual(status, 400)
        status, _ = self.request_json("GET", "/api/nowhere",
                                      role="planner")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
