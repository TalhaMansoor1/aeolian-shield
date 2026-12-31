"""Service layer (SOA-style boundaries) and the application facade.

Pattern: Facade -- ``AeolianShieldFacade`` is the single entry point used
by the REST API and CLI; it coordinates ScenarioService, AllocationService,
AlertService and AnalyticsService, the repository, the event bus and the
simulation engine, hiding that wiring from callers.
"""
from __future__ import annotations

import csv
import io
import json
import os
import secrets
import uuid
from datetime import datetime, timezone

from .adapters import ConsoleNotificationAdapter, ICalendarAlertAdapter
from .domain import Alert, AlertLevel, ScenarioState
from .errors import NotFoundError, ValidationError
from .patterns import EventBus, ScenarioFactory
from .repositories import (InMemoryDocumentRepository,
                           InMemoryScenarioRepository,
                           SqliteDocumentRepository,
                           SqliteScenarioRepository)
from .seed import build_synthetic_island
from .simulation import SimulationEngine
from .strategies import allocation_strategy


class ScenarioService:
    """Scenario lifecycle use cases."""

    def __init__(self, repository, event_bus=None):
        self.repository = repository
        self.event_bus = event_bus

    def create(self, scenario):
        self.repository.save(scenario)
        if self.event_bus:
            self.event_bus.publish("scenario_created", scenario)
        return scenario

    def get(self, scenario_id):
        return self.repository.get(scenario_id)

    def list(self):
        return self.repository.list()

    def validate(self, scenario_id):
        scenario = self.repository.get(scenario_id)
        scenario.validate()
        self.repository.save(scenario)
        if self.event_bus:
            self.event_bus.publish("scenario_validated", scenario)
        return scenario

    def archive(self, scenario_id):
        scenario = self.repository.get(scenario_id)
        scenario.archive()
        self.repository.save(scenario)
        return scenario


class AllocationService:
    """Shelter allocation use case (strategy selected per scenario)."""

    def allocate(self, scenario):
        island = scenario.effective_island()
        strategy = allocation_strategy(scenario.allocation_strategy)
        return strategy.allocate(island.groups,
                                 list(island.shelters.values()), island)


class AlertService:
    """Issues simulated alerts through a notification channel adapter."""

    def __init__(self, channel=None, event_bus=None):
        self.channel = channel or ConsoleNotificationAdapter()
        self.event_bus = event_bus
        self.alerts = []
        if event_bus is not None:
            event_bus.subscribe("alert", self._on_alert_event)

    def _on_alert_event(self, event_type, alert):
        # Engine alerts arrive via the bus; record without re-sending to a
        # noisy console by default (channel still receives manual alerts).
        if alert not in self.alerts:
            self.alerts.append(alert)

    def issue(self, level, message, tick=0, scenario_id=None, zone_id=None):
        if isinstance(level, str):
            try:
                level = AlertLevel(level)
            except ValueError:
                raise ValidationError(f"unknown alert level: {level}") \
                    from None
        alert = Alert(level, message, tick=tick, scenario_id=scenario_id,
                      zone_id=zone_id)
        self.alerts.append(alert)
        self.channel.send(alert)
        return alert

    def list(self, scenario_id=None):
        if scenario_id is None:
            return list(self.alerts)
        return [a for a in self.alerts if a.scenario_id == scenario_id]


class AnalyticsService:
    """Metrics comparison across scenario results."""

    COMPARED_KEYS = ("evacuation_time_ticks", "evacuated", "unassigned",
                     "vulnerable_coverage", "evacuation_rate",
                     "allocation_unassigned", "ferried", "sheltered")

    def compare(self, results) -> dict:
        """results: list[SimulationResult] -> per-scenario metrics + deltas
        of every later scenario against the first (baseline)."""
        if not results:
            raise ValidationError("compare needs at least one result")
        entries = [{"scenario_id": r.scenario_id,
                    "scenario_name": r.scenario_name,
                    "metrics": {k: r.metrics.get(k)
                                for k in self.COMPARED_KEYS},
                    "shelter_loads": r.metrics.get("shelter_loads", {}),
                    "bottleneck_routes": r.metrics.get("bottleneck_routes",
                                                       [])}
                   for r in results]
        baseline = entries[0]["metrics"]
        deltas = []
        for entry in entries[1:]:
            delta = {}
            for key in self.COMPARED_KEYS:
                base, value = baseline.get(key), entry["metrics"].get(key)
                if isinstance(base, (int, float)) and \
                        isinstance(value, (int, float)):
                    delta[key] = round(value - base, 4)
            deltas.append({"scenario_id": entry["scenario_id"],
                           "scenario_name": entry["scenario_name"],
                           "vs_baseline": delta})
        return {"baseline_scenario_id": entries[0]["scenario_id"],
                "scenarios": entries, "deltas": deltas}


class PolicyService:
    """CRUD + versioning for evacuation policies (DSL documents).

    Every create/update parses and semantically validates the DSL source
    against the island, so an invalid policy can never be stored or run.
    Updates bump ``version`` and keep the previous sources in ``history``.
    """

    def __init__(self, repository=None, island=None):
        self.repository = repository or InMemoryDocumentRepository(
            "policies")
        self.island = island or build_synthetic_island()

    def _parse_and_validate(self, source):
        from .policy import PolicyError, parse_policy, validate_policy
        try:
            document = parse_policy(source)
        except PolicyError as exc:
            raise ValidationError(str(exc)) from None
        problems = validate_policy(document, self.island)
        if problems:
            raise ValidationError("; ".join(problems))
        return document

    def validate_source(self, source) -> dict:
        """Validation feedback for the policy editor (never raises)."""
        from .policy import PolicyError, parse_policy, validate_policy
        try:
            document = parse_policy(source)
        except PolicyError as exc:
            return {"valid": False,
                    "errors": [{"message": exc.message,
                                "line": exc.line,
                                "column": exc.column}]}
        problems = validate_policy(document, self.island)
        return {"valid": not problems,
                "errors": [{"message": m, "line": None, "column": None}
                           for m in problems],
                "policy": document.to_dict() if not problems else None}

    def create(self, source, name=None):
        document = self._parse_and_validate(source)
        now = datetime.now(timezone.utc).isoformat()
        record = {"id": f"policy-{uuid.uuid4().hex[:8]}",
                  "name": name or document.name,
                  "source": source, "version": 1,
                  "created_at": now, "updated_at": now,
                  "history": []}
        self.repository.save(record["id"], record)
        return record

    def get(self, policy_id):
        return self.repository.get(policy_id)

    def list(self):
        return self.repository.list()

    def update(self, policy_id, source=None, name=None):
        record = self.repository.get(policy_id)
        if source is not None:
            self._parse_and_validate(source)
            record["history"].append(
                {"version": record["version"],
                 "source": record["source"],
                 "updated_at": record["updated_at"]})
            record["source"] = source
        if name:
            record["name"] = name
        record["version"] += 1
        record["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.repository.save(policy_id, record)
        return record

    def delete(self, policy_id):
        self.repository.delete(policy_id)

    def document_for(self, policy_id):
        """Parsed PolicyDocument for a stored policy."""
        from .policy import parse_policy
        return parse_policy(self.repository.get(policy_id)["source"])


class AeolianShieldFacade:
    """Facade pattern: one entry point for API/CLI over all services."""

    def __init__(self, repository=None, event_bus=None,
                 notification_channel=None, policy_repository=None,
                 auth_service=None, token_service=None,
                 weather_adapter=None, seed_demo_accounts=True):
        self.repository = repository or InMemoryScenarioRepository()
        self.event_bus = event_bus or EventBus()
        self.scenarios = ScenarioService(self.repository, self.event_bus)
        self.allocations = AllocationService()
        self.alerts = AlertService(notification_channel, self.event_bus)
        self.analytics = AnalyticsService()
        self.engine = SimulationEngine(self.event_bus)
        self.results = {}  # scenario_id -> SimulationResult
        self.island = build_synthetic_island()
        self.policies = PolicyService(policy_repository, self.island)
        # -- security: real authentication + RBAC (security.py) ---------- #
        from .security import AuthService, TokenService
        cipher = None
        try:
            from .security import FernetFieldCipher
            cipher = FernetFieldCipher.from_env()
        except Exception:
            cipher = None  # documented fallback: no at-rest encryption
        secret = os.environ.get("AEOLIAN_SECRET_KEY") or \
            secrets.token_hex(32)
        self.tokens = token_service or TokenService(secret)
        self.auth = auth_service or AuthService(
            token_service=self.tokens, cipher=cipher)
        if seed_demo_accounts:
            self.auth.seed_demo_accounts()
        # -- third-party weather (Open-Meteo adapter, offline fallback) -- #
        if weather_adapter is None:
            from .weather import OpenMeteoAdapter
            weather_adapter = OpenMeteoAdapter()
        self.weather = weather_adapter

    @classmethod
    def from_env(cls):
        """Production wiring: SQLite persistence under AEOLIAN_DATA_DIR,
        encryption key / token secret from the environment."""
        data_dir = os.environ.get("AEOLIAN_DATA_DIR", "data")
        os.makedirs(data_dir, exist_ok=True)
        db_path = os.path.join(data_dir, "aeolian_shield.db")
        return cls(
            repository=SqliteScenarioRepository(db_path),
            policy_repository=SqliteDocumentRepository(
                "policies", db_path))

    # -- scenarios --------------------------------------------------------- #
    def create_scenario(self, name, hazard_kind="ash_fall",
                        sector_zone_ids=None, island=None, **kwargs):
        scenario = ScenarioFactory.create(
            name, island or build_synthetic_island(),
            hazard_kind=hazard_kind, sector_zone_ids=sector_zone_ids,
            **kwargs)
        return self.scenarios.create(scenario)

    def get_scenario(self, scenario_id):
        return self.scenarios.get(scenario_id)

    def list_scenarios(self):
        return self.scenarios.list()

    def validate(self, scenario_id):
        return self.scenarios.validate(scenario_id)

    def allocate(self, scenario_id):
        return self.allocations.allocate(self.scenarios.get(scenario_id))

    def update_scenario(self, scenario_id, changes: dict):
        """CRUD update (PUT/PATCH): draft-only, state-guarded."""
        scenario = self.scenarios.get(scenario_id)
        changes = dict(changes or {})
        hazard_keys = {"hazard_kind", "sector_zone_ids", "start_tick",
                       "peak_tick", "max_intensity"}
        hazard_changes = {k: changes.pop(k) for k in list(changes)
                          if k in hazard_keys}
        if hazard_changes:
            if scenario.state != ScenarioState.DRAFT:
                from .errors import InvalidStateTransition
                raise InvalidStateTransition(
                    f"cannot edit a scenario in state "
                    f"{scenario.state.value}; clone it to edit")
            rebuilt = ScenarioFactory.create(
                changes.pop("name", scenario.name), scenario.island,
                hazard_kind=hazard_changes.get(
                    "hazard_kind", scenario.hazard.name),
                sector_zone_ids=hazard_changes.get(
                    "sector_zone_ids",
                    sorted(scenario.hazard.sector_zone_ids)),
                start_tick=hazard_changes.get(
                    "start_tick", scenario.hazard.start_tick),
                peak_tick=hazard_changes.get(
                    "peak_tick", scenario.hazard.peak_tick),
                max_intensity=hazard_changes.get(
                    "max_intensity", scenario.hazard.max_intensity),
                routing_strategy=scenario.routing_strategy,
                allocation_strategy=scenario.allocation_strategy,
                max_ticks=scenario.max_ticks, seed=scenario.seed,
                policy_id=scenario.policy_id,
                policy_source=scenario.policy_source)
            rebuilt.id = scenario.id
            rebuilt.closed_route_ids = set(scenario.closed_route_ids)
            rebuilt.opened_shelter_ids = set(scenario.opened_shelter_ids)
            rebuilt.extra_ferry_capacity = scenario.extra_ferry_capacity
            rebuilt.version = scenario.version
            scenario = rebuilt
        if changes:
            scenario.apply_update(changes)
        elif hazard_changes:
            scenario.version += 1
        self.repository.save(scenario)
        return scenario

    def delete_scenario(self, scenario_id):
        self.repository.delete(scenario_id)
        self.results.pop(scenario_id, None)

    def clone_scenario(self, scenario_id, new_name=None):
        clone = self.scenarios.get(scenario_id).clone(
            new_name=new_name)
        return self.scenarios.create(clone)

    # -- policies (DSL CRUD) ----------------------------------------------- #
    def create_policy(self, source, name=None):
        return self.policies.create(source, name=name)

    def get_policy(self, policy_id):
        return self.policies.get(policy_id)

    def list_policies(self):
        return self.policies.list()

    def update_policy(self, policy_id, source=None, name=None):
        return self.policies.update(policy_id, source=source, name=name)

    def delete_policy(self, policy_id):
        self.policies.delete(policy_id)

    def validate_policy_source(self, source):
        return self.policies.validate_source(source)

    def seed_demo_policy(self):
        """Store the shipped demo policy once; returns its record."""
        from .policy import DEMO_POLICY_SOURCE
        for record in self.policies.list():
            if record["name"] == "ash_response":
                return record
        return self.policies.create(DEMO_POLICY_SOURCE)

    def attach_policy(self, scenario_id, policy_id):
        """Attach a stored policy (source snapshot) to a draft scenario."""
        record = self.policies.get(policy_id)
        return self.update_scenario(
            scenario_id, {"policy_id": policy_id,
                          "policy_source": record["source"]})

    # -- users / authentication -------------------------------------------- #
    def login(self, username, password):
        """Authenticate and return {token, account, expires_at}."""
        result = self.auth.login(username, password)
        result["token_type"] = "Bearer"
        return result

    def authenticate_token(self, token):
        """Verify a bearer token -> claims (raises AuthenticationError)."""
        return self.tokens.verify(token)

    def create_user(self, username, password, role, display_name=""):
        return self.auth.create_account(username, password, role,
                                        display_name=display_name)

    def list_users(self):
        return self.auth.list_accounts()

    def get_user(self, account_id):
        return self.auth.get_account(account_id)

    def update_user(self, account_id, **changes):
        return self.auth.update_account(account_id, **changes)

    def delete_user(self, account_id):
        self.auth.delete_account(account_id)

    # -- third-party weather ------------------------------------------------ #
    def get_weather(self, latitude=None, longitude=None,
                    allow_network=True):
        from .weather import STROMBOLI
        lat, lon = (latitude, longitude) if latitude is not None \
            else STROMBOLI
        snapshot = self.weather.get_weather(
            lat, lon, allow_network=allow_network)
        return snapshot

    # -- simulation -------------------------------------------------------- #
    def _resolve_policy(self, scenario, policy_id=None,
                        policy_source=None):
        from .policy import parse_policy, validate_policy
        source = policy_source or scenario.policy_source
        if source is None and (policy_id or scenario.policy_id):
            source = self.policies.get(
                policy_id or scenario.policy_id)["source"]
        if source is None:
            return None
        document = parse_policy(source)
        problems = validate_policy(document, scenario.island)
        if problems:
            raise ValidationError("; ".join(problems))
        return document

    def run_simulation(self, scenario_id, policy_id=None,
                       policy_source=None, use_weather=False,
                       weather_snapshot=None):
        scenario = self.scenarios.get(scenario_id)
        if scenario.state == ScenarioState.DRAFT:
            scenario.validate()
        if scenario.state == ScenarioState.COMPLETED:
            # Re-running a completed scenario runs an identical clone so
            # the recorded lifecycle of the original stays intact.
            run_target = scenario.clone(new_name=scenario.name)
            run_target.id = scenario.id
            run_target.validate()
        else:
            run_target = scenario
        policy = self._resolve_policy(scenario, policy_id, policy_source)
        weather = weather_snapshot
        if use_weather and weather is None:
            weather = self.get_weather()
        run_target.start()
        try:
            result = self.engine.run(run_target, policy=policy,
                                     weather=weather)
        except Exception:
            run_target.pause()
            raise
        run_target.complete()
        if run_target is scenario:
            self.repository.save(scenario)
        self.results[scenario_id] = result
        for alert in result.alerts:
            if alert not in self.alerts.alerts:
                self.alerts.alerts.append(alert)
        return result

    def get_result(self, scenario_id):
        if scenario_id not in self.results:
            # distinguish unknown scenario from not-yet-run
            self.scenarios.get(scenario_id)
            raise NotFoundError(
                f"scenario {scenario_id} has no simulation result yet")
        return self.results[scenario_id]

    def last_result(self):
        if not self.results:
            return None
        return list(self.results.values())[-1]

    # -- what-if variants -------------------------------------------------- #
    def what_if(self, base_id, variant, **params):
        """Clone a scenario with one change applied; returns the clone."""
        base = self.scenarios.get(base_id)
        if variant == "close_route":
            route_id = params.get("route_id")
            if route_id not in base.island.routes:
                raise NotFoundError(f"unknown route: {route_id}")
            clone = base.clone(new_name=f"{base.name} - close {route_id}")
            clone.closed_route_ids.add(route_id)
        elif variant == "add_ferry":
            capacity = int(params.get("capacity", 150))
            if capacity <= 0:
                raise ValidationError("ferry capacity must be > 0")
            clone = base.clone(
                new_name=f"{base.name} - add ferry (+{capacity}/tick)")
            clone.extra_ferry_capacity += capacity
        elif variant == "open_shelter":
            shelter_id = params.get("shelter_id")
            if shelter_id not in base.island.shelters:
                raise NotFoundError(f"unknown shelter: {shelter_id}")
            clone = base.clone(
                new_name=f"{base.name} - open {shelter_id}")
            clone.opened_shelter_ids.add(shelter_id)
        else:
            raise ValidationError(f"unknown what-if variant: {variant}")
        return self.scenarios.create(clone)

    def close_route(self, base_id, route_id):
        return self.what_if(base_id, "close_route", route_id=route_id)

    def add_ferry(self, base_id, capacity=150):
        return self.what_if(base_id, "add_ferry", capacity=capacity)

    def open_shelter(self, base_id, shelter_id):
        return self.what_if(base_id, "open_shelter", shelter_id=shelter_id)

    def compare_scenarios(self, scenario_ids):
        results = [self.run_simulation(sid) for sid in scenario_ids]
        return self.analytics.compare(results)

    # -- alerts / export --------------------------------------------------- #
    def issue_alert(self, level, message, **kwargs):
        return self.alerts.issue(level, message, **kwargs)

    def list_alerts(self, scenario_id=None):
        return self.alerts.list(scenario_id)

    def export_json(self, scenario_id) -> str:
        result = self.get_result(scenario_id)
        scenario = self.scenarios.get(scenario_id)
        payload = {"scenario": scenario.summary(),
                   "result": result.to_dict(),
                   "synthetic": True,
                   "disclaimer": "Synthetic training data - not a real "
                                 "emergency system."}
        return json.dumps(payload, indent=2)

    def export_csv(self, scenario_id) -> str:
        result = self.get_result(scenario_id)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["section", "key", "value"])
        for key, value in result.metrics.items():
            if isinstance(value, (dict, list)):
                continue
            writer.writerow(["metric", key, value])
        for shelter_id, load in sorted(
                result.metrics["shelter_loads"].items()):
            writer.writerow(["shelter_load", shelter_id, load])
        for bottleneck in result.metrics["bottleneck_routes"]:
            writer.writerow(["bottleneck_route", bottleneck["route_id"],
                             bottleneck["max_congestion"]])
        writer.writerow([])
        writer.writerow(["tick", "evacuated", "sheltered", "ferried",
                         "in_transit", "waiting", "hazard_max_intensity"])
        for snap in result.timeline:
            writer.writerow([snap.tick, snap.evacuated, snap.sheltered,
                             snap.ferried, snap.in_transit, snap.waiting,
                             round(snap.hazard_max_intensity, 3)])
        return buffer.getvalue()

    def export_alert_log(self, scenario_id=None) -> str:
        """iCalendar-style alert log (.ics text)."""
        alerts = self.list_alerts(scenario_id)
        if scenario_id is not None and not alerts:
            alerts = self.get_result(scenario_id).alerts
        return ICalendarAlertAdapter().export(alerts)
