# Aeolian Shield — Volcanic Island Evacuation & Shelter Coordination Simulator

A planning/training **digital-twin simulator** for a **synthetic** volcanic
island ("Isola Finta", inspired by — but not modelling — Aeolian islands
such as Stromboli and Vulcano). Civil-protection planners, municipal
operators and shelter managers can define hazard scenarios, simulate
population movement to shelters and ferry ports, compare what-if variants
(close a road, add a ferry, open a shelter), issue simulated alerts, replay
the timeline and export results. Citizens get read-only access.

> **⚠️ Synthetic-data disclaimer.** This is a university Software
> Engineering project by Talha Mansoor Qureshi (matricola 536138),
> developed individually as permitted by the lecturer. The island, its population, geography and hazards
> are entirely fictional. It is **not a real emergency system**, has **no
> real alert feeds**, and must never be used for real evacuation decisions.

## Screenshots

![Simulation results](docs/screenshots/simulation.png)

![Policy Studio](docs/screenshots/policy-studio.png)

![Scenarios](docs/screenshots/scenarios.png)

Design diagrams (use case, class, sequence, component, deployment, data schema and more) are in [`docs/diagrams/`](docs/diagrams/).

## Highlights

- **Domain model**: island zones/nodes, routes, shelters, ports and
  population groups (with vulnerable counts and accessibility needs);
  polymorphic hazards (ash fall, lava flow sector, gas plume, tsunami
  alert) with intensity-over-time profiles; role-based users (planner,
  municipal operator, shelter manager, citizen).
- **Real algorithms**: Dijkstra shortest paths over hazard- and
  congestion-weighted edges (fastest / safest / balanced objectives);
  discrete-time flow simulation with per-route and per-zone capacities,
  closed/blocked routes with rerouting, and ferry throughput limits;
  constrained shelter allocation (capacity, accessibility, supplies) via
  interchangeable strategies (nearest / capacity-balanced /
  vulnerable-first); deterministic seeded RNG.
- **What-if comparison**: clone a scenario with one change — close a
  route, add ferry capacity, open a shelter — and compare evacuation
  time, unassigned people, shelter loads, bottleneck routes and
  vulnerable-population coverage.
- **Outputs**: simulated alerts, tick-by-tick timeline for replay,
  JSON/CSV export and an iCalendar-style (`.ics`) alert log.
- **Evacuation policy DSL** (complex custom logic): a small language with
  lexer, recursive-descent parser, semantic validation and a tick-by-tick
  interpreter — `WHEN hazard.ash_fall >= 0.70 THEN CLOSE route …`,
  `ALLOCATE BY … WHERE accessible = true`, `ROUTE BY safest WITH
  hazard_weight 2.0`. Policies are CRUD-managed and versioned; no policy
  choice is hardcoded. Demo policy cuts evacuation from 15 to 11 ticks.
- **Third-party services**: Leaflet.js + OpenStreetMap interactive map
  (GeoJSON layers, layer control, offline SVG fallback) and the
  Open-Meteo weather API (wind modulates ash/gas plume sector; cached,
  timeout-guarded, deterministic synthetic fallback offline).
- **Premium multi-page web product**: hand-written design system
  (`aeolian_shield/static/` — no CSS framework) with a dark ops-console
  theme, brand identity, custom controls, and ten hash-routed pages —
  Login, Command Dashboard, Live Map, Scenarios, Simulation replay,
  Compare, Policy Studio, Alerts, Admin/Users and Settings. Every
  button is wired to the JSON API; the UI is role-aware (citizens are
  read-only) while server-side RBAC remains the enforcement.
- **Full CRUD** for scenarios, policies and user accounts over REST,
  behind repository interfaces (in-memory / JSON / SQLite).
- **Security**: PBKDF2 password hashing, HMAC-signed expiring tokens,
  server-side RBAC (admin/planner/operator/shelter_manager/citizen),
  Fernet encryption of sensitive persisted fields when
  `AEOLIAN_ENCRYPTION_KEY` is set (via `cryptography`, the single
  third-party runtime dependency in `requirements.txt`).

## How to run

Requires Python 3.12+. From the repository root:

```bash
pip install -r requirements.txt   # cryptography (at-rest encryption)
```

```bash
# CLI demo: seed, run baseline + one what-if, print metrics comparison
python3 -m aeolian_shield demo

# Web UI + REST API on http://127.0.0.1:8000/ (seeded baseline scenario)
# Then log in as planner / planner-demo-pass (admin / admin-demo-pass
# for user management; demo accounts are classroom-only).
python3 -m aeolian_shield serve --seed --port 8000

# Export a baseline run as JSON / CSV / iCalendar alert log
python3 -m aeolian_shield export --format json
python3 -m aeolian_shield export --format csv --output result.csv
python3 -m aeolian_shield export --format ics --output alerts.ics

# Evacuation policy DSL: print + validate the demo policy, or a file
python3 -m aeolian_shield policy demo
python3 -m aeolian_shield policy validate my-policy.txt

# Third-party weather (Open-Meteo, Stromboli; --offline = fallback)
python3 -m aeolian_shield weather
python3 benchmarks/benchmark.py   # performance evidence
```

Demo logins (classroom only — change/remove in any real deployment):
`admin/admin-demo-pass`, `planner/planner-demo-pass`,
`operator/operator-demo-pass`, `shelter/shelter-demo-pass`,
`citizen/citizen-demo-pass`.

Example demo result (seed 42): baseline ash-fall scenario evacuates all
6,700 synthetic residents in **15 ticks** (4,400 sheltered, 2,300 ferried,
vulnerable coverage 1.0); adding +200 ferry capacity/tick cuts evacuation
time to **12 ticks**.

### Tests

```bash
python3 -m unittest discover -s tests -v   # 220 tests
python3 run_tests.py --coverage            # + stdlib-trace line coverage
make test                                  # same, via Makefile
make coverage
```

Line coverage measured with the standard-library `trace` module (package
modules only; exclusions: `tests/`, `aeolian_shield/__main__.py`,
`run_tests.py`): **90.1% (4076/4522 executable lines)**.

### Docker

```bash
docker build -t aeolian-shield:latest .
docker run --rm -p 8000:8000 aeolian-shield:latest
# or
docker compose up --build
```

The image is based on `python:3.12-slim`, runs as a non-root user, serves
on port 8000 with a seeded baseline scenario, and mounts a volume at
`/app/data` for persisted data.

## REST API

JSON in/out. Authenticate with `POST /api/auth/login`, then send
`Authorization: Bearer <token>`; RBAC is enforced server-side per
endpoint (`401` unauthenticated, `403` insufficient role, `400`
validation, `404` not found, `409` illegal state transition — e.g.
editing a non-draft scenario; clone to edit). The old `X-Role` header is
honoured only behind `AEOLIAN_ALLOW_ROLE_HEADER=1` (dev only, default
off).

| Method | Path | Description |
|---|---|---|
| GET | `/` | Web UI: Leaflet/OSM map (SVG fallback), login, policy editor, run/compare |
| GET | `/api/health` | Health check + synthetic-data disclaimer (public) |
| POST | `/api/auth/login` | `{username, password}` → signed bearer token |
| GET | `/api/auth/me` | Current account |
| GET | `/api/island` | Synthetic island (zones, routes, shelters, ports, groups) |
| GET | `/api/island/geojson` | GeoJSON layers for the Leaflet map |
| GET | `/api/weather` | Open-Meteo weather + plume drift (`?offline=1` = fallback) |
| GET/POST | `/api/scenarios` | List / create scenarios (CRUD) |
| GET/PUT/PATCH/DELETE | `/api/scenarios/{id}` | Read / update (draft only) / delete |
| POST | `/api/scenarios/{id}/clone` | Clone-to-edit |
| POST | `/api/scenarios/{id}/validate` | Validate (draft → validated) |
| POST | `/api/scenarios/{id}/policy` | Attach stored policy `{policy_id}` |
| POST | `/api/scenarios/{id}/run` | Run (`policy_id`/`policy_source`/`use_weather` optional) |
| GET/POST | `/api/policies` | List / create evacuation policies (DSL, versioned) |
| POST | `/api/policies/validate` | DSL validation feedback with line/column |
| GET/PUT/PATCH/DELETE | `/api/policies/{id}` | Policy CRUD |
| GET/POST | `/api/users` | User accounts (admin only) |
| GET/PUT/PATCH/DELETE | `/api/users/{id}` | User CRUD (admin only) |
| GET | `/api/scenarios/{id}/result` | Last simulation result for a scenario |
| GET | `/api/scenarios/{id}/export?format=json\|csv\|ics` | Export result / alert log |
| POST | `/api/compare` | Compare `scenario_ids` (≥2), or `base_id` + `variant` (`close_route`/`add_ferry`/`open_shelter`) + `params` |
| GET | `/api/alerts` | Simulated alerts (optional `?scenario_id=`) |

```bash
curl -s localhost:8000/api/health
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"planner","password":"planner-demo-pass"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -s -X POST localhost:8000/api/scenarios \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Ash fall","hazard_kind":"ash_fall",
       "sector_zone_ids":["summit","north-coast","east-village"]}'
```

## Architecture overview

Layered, service-oriented design (SOA-style service boundaries) with
explicit OOP throughout:

```
Web UI / REST API (api.py)      CLI (cli.py)
            \                    /
             AeolianShieldFacade          <- Facade pattern
   ┌──────────────┬──────────────┬──────────────┬──────────────┐
ScenarioService  AllocationService  AlertService  AnalyticsService
   │                  │                 │               │
ScenarioRepository  AllocationStrategy  NotificationChannel  metrics
(Repository)        (Strategy)          (Adapter)        comparison
   │
SimulationEngine — discrete ticks, Dijkstra routing (graph.py),
                   hazard/congestion-weighted edges, seeded RNG
   │
Domain (domain.py) — Island, Zone, Route, Shelter, Port,
PopulationGroup, Hazard hierarchy, User hierarchy, Scenario
(State pattern), Alert
```

Cross-cutting: `EventBus` (Observer) carries `alert`, `tick` and
`simulation_completed` events; `ScenarioFactory`/`HazardFactory`
(Factory) build scenarios and hazards; `AppConfig` (Singleton) holds
process-wide configuration; typed exceptions live in `errors.py`.

### Design patterns

| Pattern | Where |
|---|---|
| Repository | `repositories.py` — `ScenarioRepository` ABC + in-memory/JSON/SQLite |
| Factory | `patterns.py` — `ScenarioFactory`, `HazardFactory` |
| Observer | `patterns.py` — `EventBus` (subscribe/publish) |
| Strategy | `strategies.py` — routing (fastest/safest/balanced) and allocation (nearest/capacity-balanced/vulnerable-first) |
| Adapter | `adapters.py` — notification channels, GeoJSON import, iCalendar alert export |
| Facade | `services.py` — `AeolianShieldFacade` over the four services |
| State | `domain.py` — `Scenario` lifecycle draft→validated→running⇄paused→completed→archived |
| Singleton | `config.py` — `AppConfig` |

## Project structure

```
aeolian_shield/                  <- repository root
├── README.md
├── Dockerfile
├── docker-compose.yml
├── Makefile                     # test / demo / serve / coverage / docker
├── run_tests.py                 # test runner + stdlib-trace coverage
├── .github/workflows/ci.yml     # checkout, setup-python 3.12, compileall,
│                                # unittest, demo smoke test
├── aeolian_shield/              <- Python package
│   ├── __init__.py  __main__.py  cli.py       # CLI: demo / serve / export
│   ├── api.py                   # REST API + SVG web UI (http.server)
│   ├── config.py                # AppConfig (Singleton)
│   ├── errors.py                # typed exception hierarchy
│   ├── domain.py                # domain model, hazards, users, Scenario (State)
│   ├── graph.py                 # IslandGraph + Dijkstra
│   ├── strategies.py            # routing & allocation strategies (Strategy)
│   ├── simulation.py            # discrete-time SimulationEngine, metrics, timeline
│   ├── patterns.py              # EventBus (Observer), factories (Factory)
│   ├── repositories.py          # scenario repositories (Repository)
│   ├── adapters.py              # notification/GeoJSON/iCalendar (Adapter)
│   ├── services.py              # services + AeolianShieldFacade (Facade)
│   └── seed.py                  # build_synthetic_island(), default scenario
└── tests/
    ├── test_domain.py               # state machine, hazards, roles, Singleton
    ├── test_graph_strategies.py     # Dijkstra, routing/allocation strategies
    ├── test_simulation_services.py  # engine, facade, what-if, exports, patterns
    ├── test_repositories_adapters.py# all 3 repositories, adapters
    ├── test_api.py                  # real-HTTP API tests (ephemeral port)
    ├── test_acceptance.py           # UC-1..UC-8 acceptance tests
    └── test_cli.py                  # CLI demo/export
```

## Use cases (acceptance tests)

UC-1 create scenario · UC-2 define hazard · UC-3 run simulation ·
UC-4 allocate shelters · UC-5 what-if comparison · UC-6 issue alerts ·
UC-7 replay/export · UC-8 citizen read-only. Each is implemented as an
acceptance test in `tests/test_acceptance.py` (UC-8's HTTP `403`
enforcement is covered in `tests/test_api.py`).


## Schemas / diagrams

Twelve schemas (use-case, class ×2, state, activity, sequence, component,
data ER-style, island network, tick algorithm, deployment, policy DSL) are in
`docs/diagrams/` as PNG (≥2400 px wide) plus PlantUML `.puml` sources;
`docs/diagrams/render_diagrams.py` regenerates the PNGs. They are collected
at full size in Appendix A of the report.
