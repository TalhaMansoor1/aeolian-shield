"""REST API (stdlib http.server), Leaflet web UI and SVG fallback map.

MVC mapping (core-requirements area 4):
  * Model      -- domain.py + services.py (facade/services) + simulation
                  core; no HTTP or HTML knowledge.
  * View       -- the static design-system frontend in ``static/``
                  (index.html + app.css + app.js: hash-routed multi-page
                  product UI -- dashboard, live Leaflet/OSM map with
                  offline SVG fallback, scenarios, simulation replay,
                  compare, Policy Studio, alerts, admin, settings).
                  ``render_svg`` remains the server-side map fallback.
                  Views only format data; all logic stays in services.
  * Controller -- ``Handler._dispatch``: parses requests, authenticates
                  (signed bearer token, security.py), enforces RBAC per
                  endpoint, calls the facade, maps errors to status
                  codes (400/401/403/404/409).

Endpoints (JSON in/out; Bearer token required except /, health, login):
  GET    /                              web UI shell (static/index.html)
  GET    /static/{app.css,app.js,favicon.svg}  design-system assets
  GET    /api/health/detail             system status (Settings page)
  GET    /api/dashboard                 command-dashboard aggregate
  GET    /api/health                    public
  POST   /api/auth/login                {username, password} -> token
  GET    /api/auth/me                   current account
  GET    /api/island                    synthetic island
  GET    /api/island/geojson            GeoJSON layers for the map
  GET    /api/weather                   Open-Meteo weather (fallback)
  GET    /api/scenarios                 list          (CRUD)
  POST   /api/scenarios                 create
  GET    /api/scenarios/{id}            read
  PUT|PATCH /api/scenarios/{id}         update (draft only, else 409)
  DELETE /api/scenarios/{id}            delete
  POST   /api/scenarios/{id}/clone      clone-to-edit
  POST   /api/scenarios/{id}/validate
  POST   /api/scenarios/{id}/policy     attach stored policy {policy_id}
  POST   /api/scenarios/{id}/run        {policy_id?, policy_source?,
                                         use_weather?}
  GET    /api/scenarios/{id}/result
  GET    /api/scenarios/{id}/export?format=json|csv|ics
  POST   /api/compare
  GET    /api/alerts                    POST /api/alerts (issue)
  GET    /api/policies                  list          (CRUD)
  POST   /api/policies                  create {source, name?}
  POST   /api/policies/validate         editor feedback {source}
  GET    /api/policies/{id}             read (incl. version history)
  PUT|PATCH /api/policies/{id}          update (versioned)
  DELETE /api/policies/{id}             delete
  GET    /api/users                     admin only    (CRUD)
  POST   /api/users                     admin only
  GET    /api/users/{id}                admin only
  PUT|PATCH /api/users/{id}             admin only
  DELETE /api/users/{id}                admin only

Authentication: PBKDF2 password hashing + HMAC-signed expiring bearer
tokens (security.py); RBAC enforced server-side per endpoint.  The old
trust-the-X-Role-header behaviour survives only as a dev fallback behind
AEOLIAN_ALLOW_ROLE_HEADER=1 (default off).
"""
from __future__ import annotations

import html
import json
import math
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__

from .config import AppConfig
from .domain import user_for_role
from .errors import (InvalidStateTransition, NotFoundError,
                     ValidationError)
from .security import (ROLE_PERMISSIONS, AuthenticationError,
                       AuthorizationError, has_permission)
from .seed import build_synthetic_island
from .services import AeolianShieldFacade
from .weather import STROMBOLI

#: synthetic island is overlaid on the real Aeolian area (Stromboli) for
#: the Leaflet map; zone x/y (0..100) map linearly to lon/lat around it.
MAP_CENTRE = STROMBOLI          # (lat, lon)
MAP_SPAN_DEG = 0.09             # ~10 km across


def _congestion_colour(ratio: float) -> str:
    if ratio >= 0.85:
        return "#d32f2f"   # red: saturated
    if ratio >= 0.45:
        return "#f9a825"   # amber: busy
    return "#2e7d32"       # green: free-flowing


def zone_lonlat(zone):
    lat0, lon0 = MAP_CENTRE
    lon = lon0 + (zone.x - 50) / 100 * MAP_SPAN_DEG
    lat = lat0 + (50 - zone.y) / 100 * MAP_SPAN_DEG * 0.8
    return [round(lon, 6), round(lat, 6)]


def island_geojson(facade: AeolianShieldFacade,
                   scenario_id: str | None = None) -> dict:
    """GeoJSON FeatureCollection: zones, routes (congestion-coloured),
    shelters, ports and the hazard sector, for Leaflet layer control."""
    island = build_synthetic_island()
    congestion = {}
    result = facade.last_result()
    hazard = None
    scenarios = facade.list_scenarios()
    if scenario_id:
        chosen = facade.get_scenario(scenario_id)
        hazard = chosen.hazard
        island = chosen.effective_island()
        result = facade.results.get(scenario_id)
    elif scenarios:
        hazard = scenarios[-1].hazard
    if result is not None:
        island = facade.get_scenario(result.scenario_id).effective_island()
        for snap in result.timeline:
            for rid, ratio in snap.route_congestion.items():
                congestion[rid] = max(congestion.get(rid, 0.0), ratio)
    features = []
    for zone in island.zones.values():
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point",
                         "coordinates": zone_lonlat(zone)},
            "properties": {"layer": "zones", "id": zone.id,
                           "name": zone.name, "kind": zone.kind.value,
                           "population": zone.population,
                           "vulnerable_population":
                               zone.vulnerable_population}})
    for route in island.routes.values():
        ratio = congestion.get(route.id, 0.0)
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [
                zone_lonlat(island.zone(route.source_id)),
                zone_lonlat(island.zone(route.dest_id))]},
            "properties": {"layer": "routes", "id": route.id,
                           "capacity_per_tick": route.capacity_per_tick,
                           "closed": route.closed,
                           "congestion": round(ratio, 3),
                           "colour": "#9e9e9e" if route.closed
                           else _congestion_colour(ratio)}})
    for shelter in island.shelters.values():
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates":
                         zone_lonlat(island.zone(shelter.zone_id))},
            "properties": {"layer": "shelters", "id": shelter.id,
                           "name": shelter.name,
                           "capacity": shelter.capacity,
                           "accessible": shelter.accessible,
                           "open": shelter.open}})
    for port in island.ports.values():
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates":
                         zone_lonlat(island.zone(port.zone_id))},
            "properties": {"layer": "ports", "id": port.id,
                           "name": port.name,
                           "ferry_capacity_per_tick":
                               port.ferry_capacity_per_tick,
                           "open": port.open}})
    if hazard is not None and hazard.sector_zone_ids:
        summit = island.zones.get("summit")
        ring = []
        if summit is not None:
            ring.append(zone_lonlat(summit))
        for zid in sorted(hazard.sector_zone_ids):
            if zid in island.zones:
                ring.append(zone_lonlat(island.zones[zid]))
        if len(ring) >= 3:
            ring.append(ring[0])
            features.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"layer": "hazard", "name": hazard.name,
                               "sector_zone_ids":
                                   sorted(hazard.sector_zone_ids)}})
    return {"type": "FeatureCollection", "features": features,
            "synthetic": True,
            "note": "Synthetic island overlaid on the Stromboli area for "
                    "training visualisation; not real geography data."}


def render_svg(facade: AeolianShieldFacade) -> str:
    """SVG island map: zones, congestion-coloured routes, shelters, ports,
    and the hazard sector of the most recent scenario/result."""
    island = build_synthetic_island()
    scenarios = facade.list_scenarios()
    hazard = scenarios[-1].hazard if scenarios else None
    congestion = {}
    result = facade.last_result()
    if result is not None:
        for snap in result.timeline:
            for rid, ratio in snap.route_congestion.items():
                congestion[rid] = max(congestion.get(rid, 0.0), ratio)
        island = facade.get_scenario(result.scenario_id).effective_island()

    def sx(x):
        return 40 + x * 7.2

    def sy(y):
        return 30 + y * 5.4

    parts = ['<svg viewBox="0 0 800 580" width="100%" role="img" '
             'aria-label="Synthetic island map" '
             'style="background:#e3f2fd;border:1px solid #90a4ae">']
    # island body
    parts.append('<ellipse cx="400" cy="300" rx="330" ry="250" '
                 'fill="#fff8e1" stroke="#8d6e63" stroke-width="2"/>')
    # hazard sector wedge from the summit across sector zones
    if hazard is not None and hazard.sector_zone_ids:
        summit = island.zones.get("summit")
        points = []
        if summit is not None:
            points.append(f"{sx(summit.x):.0f},{sy(summit.y):.0f}")
        for zid in sorted(hazard.sector_zone_ids):
            zone = island.zones.get(zid)
            if zone is not None:
                points.append(f"{sx(zone.x):.0f},{sy(zone.y):.0f}")
        if len(points) >= 3:
            parts.append(
                f'<polygon points="{" ".join(points)}" '
                f'fill="rgba(211,47,47,0.25)" stroke="#d32f2f" '
                f'stroke-dasharray="6,4"/>')
            parts.append(
                f'<text x="{sx(50):.0f}" y="{sy(8):.0f}" font-size="13" '
                f'fill="#b71c1c" text-anchor="middle">hazard sector: '
                f'{html.escape(hazard.name)}</text>')
    # routes coloured by congestion
    for route in island.routes.values():
        a, b = island.zone(route.source_id), island.zone(route.dest_id)
        colour = "#9e9e9e" if route.closed else _congestion_colour(
            congestion.get(route.id, 0.0))
        dash = ' stroke-dasharray="4,4"' if route.closed else ""
        parts.append(
            f'<line x1="{sx(a.x):.0f}" y1="{sy(a.y):.0f}" '
            f'x2="{sx(b.x):.0f}" y2="{sy(b.y):.0f}" stroke="{colour}" '
            f'stroke-width="4" stroke-linecap="round"{dash}>'
            f'<title>{html.escape(route.id)} congestion '
            f'{congestion.get(route.id, 0.0):.2f}</title></line>')
    # zones
    for zone in island.zones.values():
        radius = 10 + min(16, zone.population / 150)
        fill = "#ef9a9a" if zone.kind.value == "summit" else "#a5d6a7"
        parts.append(
            f'<circle cx="{sx(zone.x):.0f}" cy="{sy(zone.y):.0f}" '
            f'r="{radius:.0f}" fill="{fill}" stroke="#37474f"/>')
        parts.append(
            f'<text x="{sx(zone.x):.0f}" y="{sy(zone.y) + radius + 13:.0f}" '
            f'font-size="11" text-anchor="middle" fill="#263238">'
            f'{html.escape(zone.name)}'
            f'{" (" + str(zone.population) + ")" if zone.population else ""}'
            f'</text>')
    # shelters (squares) and ports (anchors as text markers)
    for shelter in island.shelters.values():
        zone = island.zone(shelter.zone_id)
        fill = "#1565c0" if shelter.open else "#bdbdbd"
        parts.append(
            f'<rect x="{sx(zone.x) + 12:.0f}" y="{sy(zone.y) - 22:.0f}" '
            f'width="16" height="16" fill="{fill}">'
            f'<title>{html.escape(shelter.name)} capacity '
            f'{shelter.capacity}{"" if shelter.open else " (closed)"}'
            f'</title></rect>')
        parts.append(
            f'<text x="{sx(zone.x) + 20:.0f}" y="{sy(zone.y) - 10:.0f}" '
            f'font-size="11" fill="white" text-anchor="middle">S</text>')
    for port in island.ports.values():
        zone = island.zone(port.zone_id)
        parts.append(
            f'<text x="{sx(zone.x) - 18:.0f}" y="{sy(zone.y) - 12:.0f}" '
            f'font-size="15" fill="#0d47a1">⚓<title>'
            f'{html.escape(port.name)} ferry '
            f'{port.ferry_capacity_per_tick}/tick</title></text>')
    parts.append("</svg>")
    return "".join(parts)



LEAFLET_VERSION = "1.9.4"   # pinned third-party library (CDN)

#: Hand-written design-system frontend (no CSS framework; offline-safe
#: except the Leaflet CDN, which has an SVG fallback in app.js).
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_FILES = {
    "index.html": "text/html; charset=utf-8",
    "app.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "favicon.svg": "image/svg+xml",
}
_STARTED_AT = time.time()


def static_asset(name: str) -> bytes | None:
    """Read a whitelisted static asset, or None (path traversal-proof)."""
    if name not in STATIC_FILES:
        return None
    path = STATIC_DIR / name
    try:
        return path.read_bytes()
    except OSError:
        return None


def render_home(facade: AeolianShieldFacade) -> str:
    """View: the multi-page product UI shell (static/index.html).

    The shell is a hash-routed single-page application with distinct
    pages (login, dashboard, live map, scenarios, simulation replay,
    compare, Policy Studio, alerts, admin, settings); all data comes
    from the JSON API, so the View holds no business logic (MVC).
    """
    asset = static_asset("index.html")
    if asset is not None:
        return asset.decode("utf-8")
    label = html.escape(AppConfig.get_instance().synthetic_label)
    return ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<title>Aeolian Shield</title></head><body>"
            "<h1>Aeolian Shield</h1><p><strong>" + label + "</strong></p>"
            "<p>Static UI assets are missing from this installation; "
            "the JSON API under /api/ is still available.</p>"
            + render_svg(facade) + "</body></html>")


def _summary(facade: AeolianShieldFacade, scenario) -> dict:
    """Scenario summary enriched for the UI (has_result flag)."""
    payload = scenario.summary()
    payload["has_result"] = scenario.id in facade.results
    return payload


def dashboard_payload(facade: AeolianShieldFacade) -> dict:
    """Aggregate for the Command Dashboard (one round-trip for the UI)."""
    island = build_synthetic_island()
    scenarios = facade.list_scenarios()
    policies = facade.list_policies()
    alerts = facade.list_alerts()
    last = facade.last_result()
    try:
        weather = facade.get_weather(allow_network=False).to_dict()
    except Exception:
        weather = None
    return {
        "island": {
            "id": island.id, "name": island.name,
            "total_population": island.total_population,
            "vulnerable_population": island.vulnerable_population,
            "zone_count": len(island.zones),
            "route_count": len(island.routes),
            "shelter_capacity_total": sum(
                sh.capacity for sh in island.shelters.values()),
            "shelter_open_capacity": sum(
                sh.effective_capacity
                for sh in island.shelters.values()),
            "ferry_capacity_per_tick": sum(
                port.ferry_capacity_per_tick
                for port in island.ports.values() if port.open),
            "shelters": [sh.to_dict()
                         for sh in island.shelters.values()],
            "ports": [port.to_dict()
                      for port in island.ports.values()],
        },
        "counts": {"scenarios": len(scenarios),
                   "policies": len(policies),
                   "alerts": len(alerts)},
        "scenarios": [_summary(facade, sc) for sc in scenarios],
        "policies": [{"id": pol["id"], "name": pol["name"],
                      "version": pol["version"],
                      "updated_at": pol["updated_at"]}
                     for pol in policies],
        "alerts": [a.to_dict() for a in alerts[-10:]][::-1],
        "last_result": ({"scenario_id": last.scenario_id,
                         "scenario_name": last.scenario_name,
                         "metrics": last.metrics}
                        if last is not None else None),
        "weather": weather,
        "system": {"version": __version__,
                   "encryption_enabled":
                       facade.auth.cipher is not None},
        "synthetic": True,
    }


def health_detail_payload(facade: AeolianShieldFacade) -> dict:
    """System status for the Settings page (authenticated)."""
    try:
        weather_source = facade.get_weather(
            allow_network=False).source
    except Exception:
        weather_source = "unknown"
    cipher = facade.auth.cipher
    return {
        "status": "ok", "service": "aeolian-shield",
        "version": __version__, "synthetic": True,
        "disclaimer": AppConfig.get_instance().synthetic_label,
        "encryption": {
            "enabled": cipher is not None,
            "provider": (type(cipher).__name__ if cipher
                         else "disabled (no AEOLIAN_ENCRYPTION_KEY / "
                              "cryptography library)")},
        "weather": {"source": weather_source,
                    "provider": "Open-Meteo (offline synthetic "
                                "fallback)"},
        "counts": {"scenarios": len(facade.list_scenarios()),
                   "policies": len(facade.list_policies()),
                   "alerts": len(facade.list_alerts()),
                   "users": len(facade.list_users())},
        "uptime_seconds": round(time.time() - _STARTED_AT, 1),
    }


def make_handler(facade: AeolianShieldFacade):
    """Controller factory (MVC Controller): auth + RBAC + routing."""

    class Handler(BaseHTTPRequestHandler):
        server_version = f"AeolianShield/{__version__}"

        def log_message(self, *args):  # keep test output clean
            pass

        # -- helpers ------------------------------------------------------- #
        def _send_json(self, payload, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, text, status=200,
                       content_type="text/plain; charset=utf-8"):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, body, status=200,
                        content_type="application/octet-stream",
                        cache_control=None, filename=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if cache_control:
                self.send_header("Cache-Control", cache_control)
            if filename:
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode() or "{}")
            except (ValueError, UnicodeDecodeError):
                raise ValidationError("request body is not valid JSON") \
                    from None

        def _claims(self):
            """Authenticated claims or None.  Bearer token is the norm;
            X-Role is honoured only behind the dev-only config flag."""
            auth = self.headers.get("Authorization", "")
            if auth.lower().startswith("bearer "):
                return facade.authenticate_token(auth[7:].strip())
            if AppConfig.get_instance().allow_role_header:
                role = self.headers.get("X-Role")
                if role:
                    user = user_for_role(role)  # validates the role
                    return {"sub": "dev-header", "username": "dev",
                            "role": user.role}
            return None

        def _require(self, action):
            """Return claims, or send 401/403 and return None."""
            try:
                claims = self._claims()
            except AuthenticationError as exc:
                self._send_json({"error": str(exc)}, status=401)
                return None
            if claims is None:
                self._send_json(
                    {"error": "authentication required: POST "
                              "/api/auth/login and send the token as "
                              "'Authorization: Bearer <token>'"},
                    status=401)
                return None
            if not has_permission(claims["role"], action):
                self._send_json(
                    {"error": f"role '{claims['role']}' may not perform "
                              f"'{action}'"}, status=403)
                return None
            return claims

        # -- routing ------------------------------------------------------- #
        def _dispatch(self, method):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = parse_qs(parsed.query)
            try:
                # public endpoints
                if method == "GET" and path == "/":
                    return self._send_text(
                        render_home(facade),
                        content_type="text/html; charset=utf-8")
                if method == "GET" and path.startswith("/static/"):
                    name = path[len("/static/"):]
                    asset = static_asset(name)
                    if asset is None:
                        return self._send_json(
                            {"error": f"no static asset: {name}"},
                            status=404)
                    return self._send_bytes(
                        asset, content_type=STATIC_FILES[name],
                        cache_control="public, max-age=3600")
                if method == "GET" and path == "/api/health":
                    return self._send_json({
                        "status": "ok", "service": "aeolian-shield",
                        "synthetic": True,
                        "disclaimer": AppConfig.get_instance()
                        .synthetic_label})
                if method == "POST" and path == "/api/auth/login":
                    body = self._read_json()
                    return self._send_json(facade.login(
                        body.get("username", ""),
                        body.get("password", "")))
                if method == "GET" and path == "/api/health/detail":
                    if self._require("view") is None:
                        return
                    return self._send_json(
                        health_detail_payload(facade))
                if method == "GET" and path == "/api/dashboard":
                    if self._require("view") is None:
                        return
                    return self._send_json(dashboard_payload(facade))
                if method == "GET" and path == "/api/auth/me":
                    claims = self._require("view")
                    if claims is None:
                        return
                    try:
                        account = facade.get_user(
                            claims.get("sub")).to_dict()
                    except Exception:
                        role = claims.get("role")
                        account = {
                            "id": claims.get("sub"),
                            "username": claims.get("username"),
                            "role": role,
                            "display_name": claims.get("username"),
                            "permissions": sorted(
                                ROLE_PERMISSIONS.get(role, set()))}
                    return self._send_json({"account": account})

                # island / weather (read)
                if method == "GET" and path == "/api/island":
                    if self._require("view") is None:
                        return
                    island = build_synthetic_island()
                    payload = island.to_dict()
                    payload["total_population"] = island.total_population
                    payload["vulnerable_population"] = \
                        island.vulnerable_population
                    return self._send_json(payload)
                if method == "GET" and path == "/api/island/geojson":
                    if self._require("view") is None:
                        return
                    scenario_id = query.get("scenario_id", [None])[0]
                    return self._send_json(
                        island_geojson(facade, scenario_id))
                if method == "GET" and path == "/api/weather":
                    if self._require("view_weather") is None:
                        return
                    lat = query.get("lat", [None])[0]
                    lon = query.get("lon", [None])[0]
                    offline = query.get("offline", ["0"])[0] in (
                        "1", "true", "yes")
                    snapshot = facade.get_weather(
                        float(lat) if lat else None,
                        float(lon) if lon else None,
                        allow_network=not offline)
                    payload = snapshot.to_dict()
                    payload["plume_drift"] = snapshot.plume_drift()
                    return self._send_json(payload)

                # scenarios CRUD
                if path == "/api/scenarios" and method == "GET":
                    if self._require("view") is None:
                        return
                    return self._send_json(
                        [_summary(facade, sc)
                         for sc in facade.list_scenarios()])
                if path == "/api/scenarios" and method == "POST":
                    if self._require("create_scenario") is None:
                        return
                    body = self._read_json()
                    scenario = facade.create_scenario(
                        body.get("name", "Untitled scenario"),
                        hazard_kind=body.get("hazard_kind", "ash_fall"),
                        sector_zone_ids=body.get("sector_zone_ids"),
                        routing_strategy=body.get("routing_strategy",
                                                  "balanced"),
                        allocation_strategy=body.get(
                            "allocation_strategy", "vulnerable_first"),
                        seed=int(body.get("seed", 42)),
                        max_ticks=int(body.get("max_ticks", 60)),
                        start_tick=int(body.get("start_tick", 0)),
                        peak_tick=int(body.get("peak_tick", 12)),
                        max_intensity=float(body.get("max_intensity", 0.8)),
                        policy_id=body.get("policy_id"),
                        policy_source=body.get("policy_source"))
                    return self._send_json(_summary(facade, scenario),
                                           status=201)
                match = re.fullmatch(r"/api/scenarios/([^/]+)", path)
                if match and method == "GET":
                    if self._require("view") is None:
                        return
                    scenario = facade.get_scenario(match.group(1))
                    payload = _summary(facade, scenario)
                    payload["scenario"] = scenario.to_dict()
                    return self._send_json(payload)
                if match and method in ("PUT", "PATCH"):
                    if self._require("update_scenario") is None:
                        return
                    scenario = facade.update_scenario(
                        match.group(1), self._read_json())
                    return self._send_json(_summary(facade, scenario))
                if match and method == "DELETE":
                    if self._require("delete_scenario") is None:
                        return
                    facade.delete_scenario(match.group(1))
                    return self._send_json(
                        {"deleted": match.group(1)}, status=200)
                match = re.fullmatch(
                    r"/api/scenarios/([^/]+)/(validate|clone|run|policy)",
                    path)
                if match and method == "POST":
                    sid, action = match.group(1), match.group(2)
                    permission = {"validate": "validate",
                                  "clone": "create_scenario",
                                  "run": "run",
                                  "policy": "update_scenario"}[action]
                    if self._require(permission) is None:
                        return
                    body = self._read_json()
                    if action == "validate":
                        return self._send_json(
                            _summary(facade, facade.validate(sid)))
                    if action == "clone":
                        return self._send_json(
                            _summary(facade, facade.clone_scenario(
                                sid, body.get("name"))),
                            status=201)
                    if action == "policy":
                        return self._send_json(_summary(
                            facade, facade.attach_policy(
                                sid, body.get("policy_id"))))
                    result = facade.run_simulation(
                        sid, policy_id=body.get("policy_id"),
                        policy_source=body.get("policy_source"),
                        use_weather=bool(body.get("use_weather")))
                    return self._send_json(result.to_dict())
                match = re.fullmatch(r"/api/scenarios/([^/]+)/result", path)
                if method == "GET" and match:
                    if self._require("view") is None:
                        return
                    return self._send_json(
                        facade.get_result(match.group(1)).to_dict())
                match = re.fullmatch(r"/api/scenarios/([^/]+)/export", path)
                if method == "GET" and match:
                    if self._require("export") is None:
                        return
                    fmt = query.get("format", ["json"])[0]
                    sid = match.group(1)
                    if fmt == "csv":
                        return self._send_bytes(
                            facade.export_csv(sid).encode(),
                            content_type="text/csv; charset=utf-8",
                            filename=f"aeolian-{sid}.csv")
                    if fmt == "ics":
                        return self._send_bytes(
                            facade.export_alert_log(sid).encode(),
                            content_type="text/calendar; charset=utf-8",
                            filename=f"aeolian-{sid}-alerts.ics")
                    return self._send_bytes(
                        facade.export_json(sid).encode(),
                        content_type="application/json",
                        filename=f"aeolian-{sid}.json")
                if method == "POST" and path == "/api/compare":
                    if self._require("compare") is None:
                        return
                    body = self._read_json()
                    ids = body.get("scenario_ids")
                    if not ids and body.get("base_id") and \
                            body.get("variant"):
                        variant = facade.what_if(
                            body["base_id"], body["variant"],
                            **(body.get("params") or {}))
                        ids = [body["base_id"], variant.id]
                    if not ids or len(ids) < 2:
                        raise ValidationError(
                            "compare needs scenario_ids (>=2) or "
                            "base_id + variant")
                    return self._send_json(facade.compare_scenarios(ids))

                # alerts
                if path == "/api/alerts" and method == "GET":
                    if self._require("view") is None:
                        return
                    scenario_id = query.get("scenario_id", [None])[0]
                    return self._send_json(
                        [a.to_dict()
                         for a in facade.list_alerts(scenario_id)])
                if path == "/api/alerts" and method == "POST":
                    if self._require("issue_alert") is None:
                        return
                    body = self._read_json()
                    alert = facade.issue_alert(
                        body.get("level", "info"),
                        body.get("message", ""),
                        tick=int(body.get("tick", 0)),
                        scenario_id=body.get("scenario_id"),
                        zone_id=body.get("zone_id"))
                    return self._send_json(alert.to_dict(), status=201)

                # policies CRUD (+ editor validation)
                if path == "/api/policies/validate" and method == "POST":
                    if self._require("view") is None:
                        return
                    body = self._read_json()
                    return self._send_json(facade.validate_policy_source(
                        body.get("source", "")))
                if path == "/api/policies" and method == "GET":
                    if self._require("view") is None:
                        return
                    return self._send_json(facade.list_policies())
                if path == "/api/policies" and method == "POST":
                    if self._require("create_policy") is None:
                        return
                    body = self._read_json()
                    return self._send_json(facade.create_policy(
                        body.get("source", ""), name=body.get("name")),
                        status=201)
                match = re.fullmatch(r"/api/policies/([^/]+)", path)
                if match and method == "GET":
                    if self._require("view") is None:
                        return
                    return self._send_json(
                        facade.get_policy(match.group(1)))
                if match and method in ("PUT", "PATCH"):
                    if self._require("update_policy") is None:
                        return
                    body = self._read_json()
                    return self._send_json(facade.update_policy(
                        match.group(1), source=body.get("source"),
                        name=body.get("name")))
                if match and method == "DELETE":
                    if self._require("delete_policy") is None:
                        return
                    facade.delete_policy(match.group(1))
                    return self._send_json({"deleted": match.group(1)})

                # users CRUD (admin only)
                if path == "/api/users" and method == "GET":
                    if self._require("manage_users") is None:
                        return
                    return self._send_json(
                        [a.to_dict() for a in facade.list_users()])
                if path == "/api/users" and method == "POST":
                    if self._require("manage_users") is None:
                        return
                    body = self._read_json()
                    account = facade.create_user(
                        body.get("username", ""), body.get("password", ""),
                        body.get("role", "citizen"),
                        display_name=body.get("display_name", ""))
                    return self._send_json(account.to_dict(), status=201)
                match = re.fullmatch(r"/api/users/([^/]+)", path)
                if match and method == "GET":
                    if self._require("manage_users") is None:
                        return
                    return self._send_json(
                        facade.get_user(match.group(1)).to_dict())
                if match and method in ("PUT", "PATCH"):
                    if self._require("manage_users") is None:
                        return
                    body = self._read_json()
                    allowed = {k: body[k] for k in
                               ("role", "display_name", "active",
                                "password") if k in body}
                    return self._send_json(facade.update_user(
                        match.group(1), **allowed).to_dict())
                if match and method == "DELETE":
                    if self._require("manage_users") is None:
                        return
                    facade.delete_user(match.group(1))
                    return self._send_json({"deleted": match.group(1)})

                return self._send_json(
                    {"error": f"no route: {method} {path}"}, status=404)
            except AuthenticationError as exc:
                return self._send_json({"error": str(exc)}, status=401)
            except AuthorizationError as exc:
                return self._send_json({"error": str(exc)}, status=403)
            except NotFoundError as exc:
                return self._send_json({"error": str(exc)}, status=404)
            except InvalidStateTransition as exc:
                return self._send_json({"error": str(exc)}, status=409)
            except ValidationError as exc:
                return self._send_json({"error": str(exc)}, status=400)
            except Exception as exc:  # last-resort guard, still JSON
                return self._send_json(
                    {"error": f"internal error: {exc}"}, status=500)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_PUT(self):
            self._dispatch("PUT")

        def do_PATCH(self):
            self._dispatch("PATCH")

        def do_DELETE(self):
            self._dispatch("DELETE")

    return Handler


def create_server(host="127.0.0.1", port=8000, facade=None):
    facade = facade or AeolianShieldFacade()
    return ThreadingHTTPServer((host, port), make_handler(facade))


def serve(host="127.0.0.1", port=8000, seed=False, facade=None):
    facade = facade or AeolianShieldFacade.from_env()
    if seed:
        facade.seed_demo_policy()
        if not facade.list_scenarios():
            scenario = facade.create_scenario(
                "Baseline ash-fall scenario", hazard_kind="ash_fall",
                sector_zone_ids=["summit", "north-coast", "east-village"],
                start_tick=0, peak_tick=12, max_intensity=0.8)
            facade.validate(scenario.id)
    server = create_server(host, port, facade)
    print(f"Aeolian Shield (synthetic simulator) on "
          f"http://{host}:{server.server_address[1]}/")
    print("Demo logins: planner/planner-demo-pass, "
          "admin/admin-demo-pass (see README).")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
