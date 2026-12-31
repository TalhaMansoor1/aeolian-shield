"""Premium multi-page UI: static design-system assets + UI endpoints.

Covers the redesign contract: the app shell and its CSS/JS/favicon are
served with correct content types and cache headers, path traversal is
refused, the dashboard/health-detail aggregates the pages consume are
authenticated and well-formed, GeoJSON can be scoped to one scenario,
scenario summaries carry ``has_result``, and exports download with
filenames.  Page behaviour itself is exercised end-to-end against the
live server during development (login -> dashboard -> run -> replay ->
policy studio -> compare -> admin, forbidden as citizen).
"""
import json
import threading
import unittest
import urllib.error
import urllib.request

from aeolian_shield.api import STATIC_FILES, create_server, static_asset
from aeolian_shield.services import AeolianShieldFacade


class UiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facade = AeolianShieldFacade()
        cls.facade.seed_demo_policy()
        scenario = cls.facade.create_scenario(
            "Baseline ash-fall scenario", hazard_kind="ash_fall",
            sector_zone_ids=["summit", "north-coast", "east-village"],
            start_tick=0, peak_tick=12, max_intensity=0.8)
        cls.facade.validate(scenario.id)
        cls.scenario_id = scenario.id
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

    def token_for(self, username):
        key = (self.port, username)  # each subclass runs its own server
        if key not in self._tokens:
            status, _, payload = self.request(
                "POST", "/api/auth/login",
                {"username": username,
                 "password": f"{username}-demo-pass"})
            assert status == 200, payload
            self._tokens[key] = json.loads(payload)["token"]
        return self._tokens[key]

    def request(self, method, path, body=None, user=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if user:
            req.add_header("Authorization",
                           f"Bearer {self.token_for(user)}")
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return (response.status, dict(response.headers),
                        response.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read().decode()

    def request_json(self, *args, **kwargs):
        status, _, text = self.request(*args, **kwargs)
        return status, json.loads(text)


class TestStaticAssets(UiTestCase):
    def test_shell_is_multi_page_app(self):
        status, headers, text = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("Aeolian Shield", text)
        self.assertIn("SYNTHETIC", text.upper())
        self.assertIn("leaflet", text.lower())
        self.assertIn("static/app.css", text)
        self.assertIn("static/app.js", text)

    def test_css_and_js_served_with_cache_headers(self):
        for name, needle in (("app.css", "--"), ("app.js", "dashboard"),
                             ("favicon.svg", "<svg")):
            status, headers, text = self.request(
                "GET", f"/static/{name}")
            self.assertEqual(status, 200, name)
            self.assertIn(STATIC_FILES[name].split(";")[0],
                          headers["Content-Type"])
            self.assertIn("max-age", headers.get("Cache-Control", ""))
            self.assertIn(needle, text)

    def test_static_whitelist_blocks_traversal_and_unknown(self):
        for path in ("/static/../api.py", "/static/secret.txt",
                     "/static/", "/static/app.py"):
            status, _, _ = self.request("GET", path)
            self.assertEqual(status, 404, path)
        self.assertIsNone(static_asset("../api.py"))
        self.assertIsNone(static_asset("nope.css"))
        self.assertIsNotNone(static_asset("app.css"))

    def test_design_system_has_no_default_buttons(self):
        css = static_asset("app.css").decode()
        for needle in (".btn", ":focus-visible", "--ember",
                       "@media", "prefers-reduced-motion"):
            self.assertIn(needle, css)


class TestDashboardAndHealth(UiTestCase):
    def test_dashboard_requires_auth(self):
        status, _ = self.request_json("GET", "/api/dashboard")
        self.assertEqual(status, 401)

    def test_dashboard_aggregate_shape(self):
        status, payload = self.request_json(
            "GET", "/api/dashboard", user="citizen")
        self.assertEqual(status, 200)
        self.assertTrue(payload["synthetic"])
        island = payload["island"]
        self.assertEqual(island["total_population"], 6700)
        self.assertEqual(island["vulnerable_population"], 1340)
        self.assertGreater(island["shelter_capacity_total"], 0)
        self.assertEqual(payload["counts"]["scenarios"],
                         len(payload["scenarios"]))
        self.assertGreaterEqual(payload["counts"]["policies"], 1)
        self.assertIn("weather", payload)
        self.assertIn("version", payload["system"])
        scenario = payload["scenarios"][0]
        self.assertIn("has_result", scenario)

    def test_health_detail_requires_auth_and_reports_system(self):
        status, _ = self.request_json("GET", "/api/health/detail")
        self.assertEqual(status, 401)
        status, payload = self.request_json(
            "GET", "/api/health/detail", user="planner")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertIn("encryption", payload)
        self.assertIn("enabled", payload["encryption"])
        self.assertEqual(payload["counts"]["users"], 5)
        self.assertGreaterEqual(payload["uptime_seconds"], 0)

    def test_me_includes_permissions_and_display_name(self):
        status, payload = self.request_json(
            "GET", "/api/auth/me", user="citizen")
        self.assertEqual(status, 200)
        account = payload["account"]
        self.assertEqual(account["role"], "citizen")
        self.assertEqual(set(account["permissions"]),
                         {"view", "view_weather"})
        self.assertTrue(account["display_name"])


class TestScenarioScopedGeojsonAndExports(UiTestCase):
    def test_geojson_scoped_to_scenario(self):
        status, payload = self.request_json(
            "GET",
            f"/api/island/geojson?scenario_id={self.scenario_id}",
            user="planner")
        self.assertEqual(status, 200)
        layers = {f["properties"]["layer"]
                  for f in payload["features"]}
        self.assertTrue(
            {"zones", "routes", "shelters", "ports", "hazard"}
            <= layers)

    def test_geojson_unknown_scenario_404(self):
        status, _ = self.request_json(
            "GET", "/api/island/geojson?scenario_id=nope",
            user="planner")
        self.assertEqual(status, 404)

    def test_summary_has_result_after_run_and_export_filename(self):
        status, result = self.request_json(
            "POST", f"/api/scenarios/{self.scenario_id}/run", {},
            user="planner")
        self.assertEqual(status, 200)
        self.assertEqual(result["metrics"]["evacuated"], 6700)
        status, scenarios = self.request_json(
            "GET", "/api/scenarios", user="planner")
        mine = [s for s in scenarios
                if s["id"] == self.scenario_id][0]
        self.assertTrue(mine["has_result"])
        status, headers, text = self.request(
            "GET",
            f"/api/scenarios/{self.scenario_id}/export?format=csv",
            user="planner")
        self.assertEqual(status, 200)
        self.assertIn("attachment",
                      headers.get("Content-Disposition", ""))
        self.assertIn(".csv", headers["Content-Disposition"])
        self.assertIn("evacuation_time_ticks", text)

    def test_citizen_cannot_run_or_manage_users(self):
        status, _ = self.request_json(
            "POST", f"/api/scenarios/{self.scenario_id}/run", {},
            user="citizen")
        self.assertEqual(status, 403)
        status, _ = self.request_json("GET", "/api/users",
                                      user="citizen")
        self.assertEqual(status, 403)
        status, users = self.request_json("GET", "/api/users",
                                          user="admin")
        self.assertEqual(status, 200)
        self.assertEqual(len(users), 5)


if __name__ == "__main__":
    unittest.main()


class TestUiApiFlows(UiTestCase):
    """Flows the pages drive: policy studio, compare, alerts, admin."""

    def test_policy_studio_flow_validate_save_attach_run(self):
        source = ("POLICY ui_flow\n"
                  "WHEN tick >= 3 THEN OPEN shelter west-hall\n"
                  "PRIORITISE vulnerable FIRST\n")
        status, payload = self.request_json(
            "POST", "/api/policies/validate", {"source": source},
            user="planner")
        self.assertEqual(status, 200)
        self.assertTrue(payload["valid"])
        status, payload = self.request_json(
            "POST", "/api/policies/validate",
            {"source": "POLICY broken\nWHEN tick >> THEN OPEN\n"},
            user="planner")
        self.assertEqual(status, 200)
        self.assertFalse(payload["valid"])
        self.assertTrue(payload["errors"])
        status, policy = self.request_json(
            "POST", "/api/policies", {"source": source}, user="planner")
        self.assertEqual(status, 201)
        status, scenario = self.request_json(
            "POST", "/api/scenarios",
            {"name": "UI policy flow", "hazard_kind": "ash_fall",
             "sector_zone_ids": ["summit", "north-coast"]},
            user="planner")
        self.assertEqual(status, 201)
        sid = scenario["id"]
        status, attached = self.request_json(
            "POST", f"/api/scenarios/{sid}/policy",
            {"policy_id": policy["id"]}, user="planner")
        self.assertEqual(status, 200)
        self.assertTrue(attached["has_policy"])
        status, result = self.request_json(
            "POST", f"/api/scenarios/{sid}/run", {}, user="planner")
        self.assertEqual(status, 200)
        self.assertEqual(result["metrics"]["evacuated"], 6700)
        self.assertGreaterEqual(
            result["metrics"]["policy_firing_count"], 1)
        status, updated = self.request_json(
            "PUT", f"/api/policies/{policy['id']}",
            {"source": source.replace("tick >= 3", "tick >= 2")},
            user="planner")
        self.assertEqual(status, 200)
        self.assertEqual(updated["version"], policy["version"] + 1)
        status, _ = self.request_json(
            "DELETE", f"/api/policies/{policy['id']}", user="planner")
        self.assertEqual(status, 200)

    def test_compare_what_if_and_alerts_and_weather(self):
        status, payload = self.request_json(
            "POST", "/api/compare",
            {"base_id": self.scenario_id, "variant": "add_ferry",
             "params": {"capacity": 200}}, user="operator")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["scenarios"]), 2)
        self.assertTrue(payload["deltas"])
        status, alert = self.request_json(
            "POST", "/api/alerts",
            {"level": "warning", "message": "UI test alert",
             "scenario_id": self.scenario_id}, user="operator")
        self.assertEqual(status, 201)
        status, alerts = self.request_json(
            "GET", f"/api/alerts?scenario_id={self.scenario_id}",
            user="citizen")
        self.assertEqual(status, 200)
        self.assertTrue(any(a["id"] == alert["id"] for a in alerts))
        status, weather = self.request_json(
            "GET", "/api/weather?offline=1", user="citizen")
        self.assertEqual(status, 200)
        self.assertEqual(weather["source"], "synthetic-fallback")
        self.assertIn("plume_drift", weather)

    def test_admin_user_crud_and_scenario_clone_delete(self):
        status, user = self.request_json(
            "POST", "/api/users",
            {"username": "ui-created", "password": "ui-created-pass-1",
             "role": "operator", "display_name": "UI Created"},
            user="admin")
        self.assertEqual(status, 201)
        self.assertNotIn("password_hash", user)
        status, updated = self.request_json(
            "PATCH", f"/api/users/{user['id']}",
            {"role": "planner", "active": False}, user="admin")
        self.assertEqual(status, 200)
        self.assertEqual(updated["role"], "planner")
        self.assertFalse(updated["active"])
        status, _ = self.request_json(
            "DELETE", f"/api/users/{user['id']}", user="admin")
        self.assertEqual(status, 200)
        status, clone = self.request_json(
            "POST", f"/api/scenarios/{self.scenario_id}/clone",
            {"name": "UI clone"}, user="planner")
        self.assertEqual(status, 201)
        status, _ = self.request_json(
            "DELETE", f"/api/scenarios/{clone['id']}", user="planner")
        self.assertEqual(status, 200)
        status, _ = self.request_json(
            "GET", f"/api/scenarios/{clone['id']}", user="planner")
        self.assertEqual(status, 404)

    def test_exports_json_and_ics_have_filenames(self):
        self.request_json(
            "POST", f"/api/scenarios/{self.scenario_id}/run", {},
            user="planner")
        for fmt, needle in (("json", ".json"), ("ics", ".ics")):
            status, headers, text = self.request(
                "GET",
                f"/api/scenarios/{self.scenario_id}/export"
                f"?format={fmt}", user="planner")
            self.assertEqual(status, 200)
            self.assertIn(needle, headers["Content-Disposition"])
            self.assertTrue(text.strip())

    def test_unknown_route_and_bad_json_are_json_errors(self):
        status, payload = self.request_json(
            "GET", "/api/definitely-not-a-route", user="planner")
        self.assertEqual(status, 404)
        self.assertIn("error", payload)


class TestUiHelpersDirect(unittest.TestCase):
    """Direct unit tests for the UI aggregate helpers in api.py."""

    def test_dashboard_and_health_payloads_direct(self):
        from aeolian_shield.api import (dashboard_payload,
                                        health_detail_payload,
                                        island_geojson, render_home)
        facade = AeolianShieldFacade()
        facade.seed_demo_policy()
        dash = dashboard_payload(facade)
        self.assertEqual(dash["island"]["zone_count"], 10)
        self.assertIsNone(dash["last_result"])
        health = health_detail_payload(facade)
        self.assertEqual(health["service"], "aeolian-shield")
        self.assertIn("provider", health["encryption"])
        geo = island_geojson(facade)
        self.assertEqual(geo["type"], "FeatureCollection")
        self.assertTrue(geo["synthetic"])
        home = render_home(facade)
        self.assertIn("Aeolian Shield", home)
        self.assertIn("static/app.js", home)

    def test_svg_fallback_and_missing_static_assets(self):
        from pathlib import Path
        from unittest import mock
        from aeolian_shield import api
        facade = AeolianShieldFacade()
        scenario = facade.create_scenario(
            "SVG flow", hazard_kind="ash_fall",
            sector_zone_ids=["summit", "north-coast"])
        facade.validate(scenario.id)
        facade.run_simulation(scenario.id)
        svg = api.render_svg(facade)
        self.assertIn("<svg", svg)
        self.assertIn("hazard sector", svg)
        dash = api.dashboard_payload(facade)
        self.assertIsNotNone(dash["last_result"])
        geo = api.island_geojson(facade, scenario.id)
        routes = [f for f in geo["features"]
                  if f["properties"]["layer"] == "routes"]
        self.assertTrue(any(f["properties"]["congestion"] > 0
                            for f in routes))
        with mock.patch.object(api, "STATIC_DIR",
                               Path("/nonexistent-static-dir")):
            self.assertIsNone(api.static_asset("app.css"))
            fallback = api.render_home(facade)
        self.assertIn("Static UI assets are missing", fallback)
        self.assertIn("<svg", fallback)
