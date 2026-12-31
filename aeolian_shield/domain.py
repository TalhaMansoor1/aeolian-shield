"""Core domain model for Aeolian Shield (synthetic island simulator).

Pattern: State -- ``Scenario`` is a state machine over ``ScenarioState``
(draft -> validated -> running <-> paused -> completed -> archived); illegal
transitions raise :class:`InvalidStateTransition`.

Hazards and users are polymorphic ABC hierarchies: each ``Hazard`` subclass
defines its own ``intensity_at(tick, zone)`` profile, and each ``User``
subclass defines its own permission set.
"""
from __future__ import annotations

import copy
import math
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from .errors import InvalidStateTransition, NotFoundError, ValidationError


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class AlertLevel(Enum):
    INFO = "info"
    WATCH = "watch"
    WARNING = "warning"
    EMERGENCY = "emergency"


class ScenarioState(Enum):
    DRAFT = "draft"
    VALIDATED = "validated"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ZoneKind(Enum):
    RESIDENTIAL = "residential"
    PORT = "port"
    SHELTER = "shelter"
    SUMMIT = "summit"
    AGRICULTURAL = "agricultural"
    COMMERCIAL = "commercial"


class TransportMode(Enum):
    WALK = "walk"
    BUS = "bus"
    CAR = "car"
    FERRY = "ferry"


# --------------------------------------------------------------------------- #
# Island geography
# --------------------------------------------------------------------------- #
@dataclass
class Zone:
    id: str
    name: str
    kind: ZoneKind
    x: float  # map coordinates, 0..100 (synthetic)
    y: float
    population: int = 0
    vulnerable_population: int = 0

    def __post_init__(self):
        if self.population < 0 or self.vulnerable_population < 0:
            raise ValidationError("zone populations must be >= 0")
        if self.vulnerable_population > self.population:
            raise ValidationError("vulnerable population exceeds population")

    def distance_to(self, other: "Zone") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "kind": self.kind.value,
                "x": self.x, "y": self.y, "population": self.population,
                "vulnerable_population": self.vulnerable_population}

    @classmethod
    def from_dict(cls, d: dict) -> "Zone":
        return cls(d["id"], d["name"], ZoneKind(d["kind"]), d["x"], d["y"],
                   d.get("population", 0), d.get("vulnerable_population", 0))


@dataclass
class Route:
    id: str
    source_id: str
    dest_id: str
    distance_km: float
    capacity_per_tick: int
    mode: TransportMode = TransportMode.BUS
    base_time_ticks: float = 1.0
    closed: bool = False

    def __post_init__(self):
        if self.capacity_per_tick <= 0:
            raise ValidationError("route capacity_per_tick must be > 0")
        if self.base_time_ticks <= 0:
            raise ValidationError("route base_time_ticks must be > 0")

    def other_end(self, zone_id: str) -> str:
        if zone_id == self.source_id:
            return self.dest_id
        if zone_id == self.dest_id:
            return self.source_id
        raise ValidationError(f"zone {zone_id} is not on route {self.id}")

    def to_dict(self) -> dict:
        return {"id": self.id, "source_id": self.source_id,
                "dest_id": self.dest_id, "distance_km": self.distance_km,
                "capacity_per_tick": self.capacity_per_tick,
                "mode": self.mode.value,
                "base_time_ticks": self.base_time_ticks,
                "closed": self.closed}

    @classmethod
    def from_dict(cls, d: dict) -> "Route":
        return cls(d["id"], d["source_id"], d["dest_id"], d["distance_km"],
                   d["capacity_per_tick"], TransportMode(d.get("mode", "bus")),
                   d.get("base_time_ticks", 1.0), d.get("closed", False))


@dataclass
class Shelter:
    id: str
    name: str
    zone_id: str
    capacity: int
    accessible: bool = True
    supplies: int = 0  # person-days of supplies; 0 means "not supply-limited"
    open: bool = True

    def __post_init__(self):
        if self.capacity < 0:
            raise ValidationError("shelter capacity must be >= 0")

    @property
    def effective_capacity(self) -> int:
        """Capacity limited by supplies when a supply figure is given."""
        if self.supplies > 0:
            return min(self.capacity, self.supplies)
        return self.capacity

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "zone_id": self.zone_id,
                "capacity": self.capacity, "accessible": self.accessible,
                "supplies": self.supplies, "open": self.open}

    @classmethod
    def from_dict(cls, d: dict) -> "Shelter":
        return cls(d["id"], d["name"], d["zone_id"], d["capacity"],
                   d.get("accessible", True), d.get("supplies", 0),
                   d.get("open", True))


@dataclass
class Port:
    id: str
    name: str
    zone_id: str
    ferry_capacity_per_tick: int
    open: bool = True

    def __post_init__(self):
        if self.ferry_capacity_per_tick < 0:
            raise ValidationError("ferry capacity must be >= 0")

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "zone_id": self.zone_id,
                "ferry_capacity_per_tick": self.ferry_capacity_per_tick,
                "open": self.open}

    @classmethod
    def from_dict(cls, d: dict) -> "Port":
        return cls(d["id"], d["name"], d["zone_id"],
                   d["ferry_capacity_per_tick"], d.get("open", True))


@dataclass
class PopulationGroup:
    id: str
    name: str
    zone_id: str
    size: int
    vulnerable_count: int = 0
    needs_accessible: bool = False

    def __post_init__(self):
        if self.size < 0 or not (0 <= self.vulnerable_count <= self.size):
            raise ValidationError("invalid population group sizes")

    @property
    def vulnerable(self) -> bool:
        """Vulnerable flag: group contains vulnerable people / needs access."""
        return self.vulnerable_count > 0 or self.needs_accessible

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "zone_id": self.zone_id,
                "size": self.size, "vulnerable_count": self.vulnerable_count,
                "needs_accessible": self.needs_accessible}

    @classmethod
    def from_dict(cls, d: dict) -> "PopulationGroup":
        return cls(d["id"], d["name"], d["zone_id"], d["size"],
                   d.get("vulnerable_count", 0),
                   d.get("needs_accessible", False))


@dataclass
class Island:
    id: str
    name: str
    zones: dict = field(default_factory=dict)
    routes: dict = field(default_factory=dict)
    shelters: dict = field(default_factory=dict)
    ports: dict = field(default_factory=dict)
    groups: list = field(default_factory=list)
    synthetic: bool = True

    def add_zone(self, zone: Zone) -> Zone:
        self.zones[zone.id] = zone
        return zone

    def add_route(self, route: Route) -> Route:
        for zid in (route.source_id, route.dest_id):
            if zid not in self.zones:
                raise NotFoundError(f"route {route.id}: unknown zone {zid}")
        self.routes[route.id] = route
        return route

    def add_shelter(self, shelter: Shelter) -> Shelter:
        if shelter.zone_id not in self.zones:
            raise NotFoundError(f"shelter {shelter.id}: unknown zone")
        self.shelters[shelter.id] = shelter
        return shelter

    def add_port(self, port: Port) -> Port:
        if port.zone_id not in self.zones:
            raise NotFoundError(f"port {port.id}: unknown zone")
        self.ports[port.id] = port
        return port

    def add_group(self, group: PopulationGroup) -> PopulationGroup:
        if group.zone_id not in self.zones:
            raise NotFoundError(f"group {group.id}: unknown zone")
        self.groups.append(group)
        return group

    def zone(self, zone_id: str) -> Zone:
        try:
            return self.zones[zone_id]
        except KeyError:
            raise NotFoundError(f"unknown zone: {zone_id}") from None

    @property
    def total_population(self) -> int:
        return sum(g.size for g in self.groups)

    @property
    def vulnerable_population(self) -> int:
        return sum(g.vulnerable_count for g in self.groups)

    def clone(self) -> "Island":
        return Island.from_dict(copy.deepcopy(self.to_dict()))

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "synthetic": self.synthetic,
                "zones": [z.to_dict() for z in self.zones.values()],
                "routes": [r.to_dict() for r in self.routes.values()],
                "shelters": [s.to_dict() for s in self.shelters.values()],
                "ports": [p.to_dict() for p in self.ports.values()],
                "groups": [g.to_dict() for g in self.groups]}

    @classmethod
    def from_dict(cls, d: dict) -> "Island":
        island = cls(d["id"], d["name"], synthetic=d.get("synthetic", True))
        for z in d.get("zones", []):
            island.add_zone(Zone.from_dict(z))
        for r in d.get("routes", []):
            island.add_route(Route.from_dict(r))
        for s in d.get("shelters", []):
            island.add_shelter(Shelter.from_dict(s))
        for p in d.get("ports", []):
            island.add_port(Port.from_dict(p))
        for g in d.get("groups", []):
            island.add_group(PopulationGroup.from_dict(g))
        return island


# --------------------------------------------------------------------------- #
# Hazards (polymorphic)
# --------------------------------------------------------------------------- #
class Hazard(ABC):
    """Abstract hazard. Subclasses define the intensity profile over time."""

    kind = "hazard"
    #: intensity at/above which a route touching the zone is impassable
    block_threshold = 0.95

    def __init__(self, sector_zone_ids, start_tick=0, peak_tick=10,
                 max_intensity=1.0, name=None):
        if peak_tick < start_tick:
            raise ValidationError("peak_tick must be >= start_tick")
        if not (0.0 <= max_intensity <= 1.0):
            raise ValidationError("max_intensity must be in [0, 1]")
        self.sector_zone_ids = set(sector_zone_ids)
        self.start_tick = int(start_tick)
        self.peak_tick = int(peak_tick)
        self.max_intensity = float(max_intensity)
        self.name = name or self.kind

    def _ramp(self, tick: int) -> float:
        """Linear ramp 0 -> 1 between start and peak, then held."""
        if tick < self.start_tick:
            return 0.0
        if self.peak_tick == self.start_tick:
            return 1.0
        return min(1.0, (tick - self.start_tick) /
                   (self.peak_tick - self.start_tick))

    @abstractmethod
    def intensity_at(self, tick: int, zone) -> float:
        """Hazard intensity in ``zone`` at ``tick``, in [0, 1]."""

    def edge_weight_factor(self, tick: int, route: Route, island: Island) -> float:
        """Multiplicative hazard penalty for traversing ``route``.

        Returns ``math.inf`` when the route is impassable at this tick.
        """
        intensity = max(self.intensity_at(tick, island.zone(route.source_id)),
                        self.intensity_at(tick, island.zone(route.dest_id)))
        if intensity >= self.block_threshold:
            return math.inf
        return 1.0 + 4.0 * intensity

    def _in_sector(self, zone) -> bool:
        zone_id = zone.id if isinstance(zone, Zone) else str(zone)
        return zone_id in self.sector_zone_ids

    def to_dict(self) -> dict:
        return {"kind": self.kind, "name": self.name,
                "sector_zone_ids": sorted(self.sector_zone_ids),
                "start_tick": self.start_tick, "peak_tick": self.peak_tick,
                "max_intensity": self.max_intensity}

    @classmethod
    def from_dict(cls, d: dict) -> "Hazard":
        klass = HAZARD_TYPES.get(d.get("kind"))
        if klass is None:
            raise ValidationError(f"unknown hazard kind: {d.get('kind')}")
        return klass(d.get("sector_zone_ids", []),
                     start_tick=d.get("start_tick", 0),
                     peak_tick=d.get("peak_tick", 10),
                     max_intensity=d.get("max_intensity", 1.0),
                     name=d.get("name"))


class AshFallHazard(Hazard):
    """Gradual, wide-area ash fall: slows movement, rarely blocks outright."""

    kind = "ash_fall"
    block_threshold = 0.98

    def intensity_at(self, tick, zone):
        base = self.max_intensity * self._ramp(tick)
        return base if self._in_sector(zone) else base * 0.35


class LavaFlowHazard(Hazard):
    """Sector-confined lava flow: lethal/blocking inside the sector."""

    kind = "lava_flow"
    block_threshold = 0.7

    def intensity_at(self, tick, zone):
        if not self._in_sector(zone):
            return 0.0
        return self.max_intensity * self._ramp(tick)


class GasPlumeHazard(Hazard):
    """Volcanic gas plume: strong in sector, moderate downwind fringe."""

    kind = "gas_plume"
    block_threshold = 0.9

    def intensity_at(self, tick, zone):
        # Plume pulses: intensity oscillates deterministically with tick.
        pulse = 0.85 + 0.15 * math.sin(tick / 3.0)
        base = self.max_intensity * self._ramp(tick) * pulse
        return base if self._in_sector(zone) else base * 0.2


class TsunamiAlertHazard(Hazard):
    """Tsunami alert: sudden onset, affects coastal/port zones in sector."""

    kind = "tsunami_alert"
    block_threshold = 0.85

    def intensity_at(self, tick, zone):
        if tick < self.start_tick or not self._in_sector(zone):
            return 0.0
        # Sudden wave, then exponential decay after the peak.
        if tick <= self.peak_tick:
            return self.max_intensity
        decay = math.exp(-(tick - self.peak_tick) / 8.0)
        return self.max_intensity * decay


HAZARD_TYPES = {k.kind: k for k in
                (AshFallHazard, LavaFlowHazard, GasPlumeHazard,
                 TsunamiAlertHazard)}


# --------------------------------------------------------------------------- #
# Users / roles (polymorphic permissions)
# --------------------------------------------------------------------------- #
class User(ABC):
    role = "user"

    def __init__(self, id=None, name=""):
        self.id = id or _new_id("user")
        self.name = name or self.role

    @property
    @abstractmethod
    def permissions(self) -> set:
        """Set of action strings this role may perform."""

    def can(self, action: str) -> bool:
        return action in self.permissions

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "role": self.role,
                "permissions": sorted(self.permissions)}


class Planner(User):
    """Civil-protection planner: full control of scenarios and alerts."""
    role = "planner"

    @property
    def permissions(self):
        return {"view", "view_weather", "create_scenario",
                "update_scenario", "delete_scenario", "validate", "run",
                "compare", "allocate", "issue_alert", "export", "archive",
                "create_policy", "update_policy", "delete_policy"}


class Admin(User):
    """System administrator: every action, including user management."""
    role = "admin"

    @property
    def permissions(self):
        return {"view", "view_weather", "create_scenario",
                "update_scenario", "delete_scenario", "validate", "run",
                "compare", "allocate", "issue_alert", "export", "archive",
                "create_policy", "update_policy", "delete_policy",
                "manage_users"}


class MunicipalOperator(User):
    """Municipal operator: runs scenarios and issues alerts."""
    role = "operator"

    @property
    def permissions(self):
        return {"view", "view_weather", "create_scenario",
                "update_scenario", "validate", "run", "compare",
                "issue_alert", "export"}


class ShelterManager(User):
    """Shelter manager: allocation and shelter operations."""
    role = "shelter_manager"

    @property
    def permissions(self):
        return {"view", "view_weather", "allocate", "export"}


class Citizen(User):
    """Citizen: read-only access to published information."""
    role = "citizen"

    @property
    def permissions(self):
        return {"view", "view_weather"}


USER_TYPES = {k.role: k for k in
              (Planner, Admin, MunicipalOperator, ShelterManager, Citizen)}


def user_for_role(role: str) -> User:
    klass = USER_TYPES.get((role or "citizen").strip().lower())
    if klass is None:
        raise ValidationError(f"unknown role: {role}")
    return klass()


# --------------------------------------------------------------------------- #
# Alerts
# --------------------------------------------------------------------------- #
@dataclass
class Alert:
    level: AlertLevel
    message: str
    tick: int = 0
    scenario_id: str | None = None
    zone_id: str | None = None
    id: str = field(default_factory=lambda: _new_id("alert"))

    def to_dict(self) -> dict:
        return {"id": self.id, "level": self.level.value,
                "message": self.message, "tick": self.tick,
                "scenario_id": self.scenario_id, "zone_id": self.zone_id}

    @classmethod
    def from_dict(cls, d: dict) -> "Alert":
        return cls(AlertLevel(d["level"]), d["message"], d.get("tick", 0),
                   d.get("scenario_id"), d.get("zone_id"),
                   d.get("id") or _new_id("alert"))


# --------------------------------------------------------------------------- #
# Scenario (State pattern)
# --------------------------------------------------------------------------- #
#: Legal transitions: action -> {from_state: to_state}
_TRANSITIONS = {
    "validate": {ScenarioState.DRAFT: ScenarioState.VALIDATED},
    "start": {ScenarioState.VALIDATED: ScenarioState.RUNNING},
    "pause": {ScenarioState.RUNNING: ScenarioState.PAUSED},
    "resume": {ScenarioState.PAUSED: ScenarioState.RUNNING},
    "complete": {ScenarioState.RUNNING: ScenarioState.COMPLETED,
                 ScenarioState.PAUSED: ScenarioState.COMPLETED},
    "archive": {ScenarioState.COMPLETED: ScenarioState.ARCHIVED,
                ScenarioState.DRAFT: ScenarioState.ARCHIVED,
                ScenarioState.VALIDATED: ScenarioState.ARCHIVED},
}


class Scenario:
    """A what-if planning scenario over a synthetic island.

    Pattern: State -- lifecycle transitions are guarded by ``_TRANSITIONS``;
    illegal moves raise :class:`InvalidStateTransition`.
    """

    def __init__(self, name, island, hazard, id=None,
                 state=ScenarioState.DRAFT, closed_route_ids=None,
                 extra_ferry_capacity=0, opened_shelter_ids=None,
                 routing_strategy="balanced",
                 allocation_strategy="vulnerable_first",
                 max_ticks=60, seed=42, policy_id=None,
                 policy_source=None, version=1):
        if not name:
            raise ValidationError("scenario name is required")
        self.id = id or _new_id("scenario")
        self.name = name
        self.island = island
        self.hazard = hazard
        self.state = state if isinstance(state, ScenarioState) \
            else ScenarioState(state)
        self.closed_route_ids = set(closed_route_ids or [])
        self.extra_ferry_capacity = int(extra_ferry_capacity)
        self.opened_shelter_ids = set(opened_shelter_ids or [])
        self.routing_strategy = routing_strategy
        self.allocation_strategy = allocation_strategy
        self.max_ticks = int(max_ticks)
        self.seed = int(seed)
        #: attached evacuation policy (DSL): id of the stored policy and a
        #: source snapshot, so a run stays reproducible if the stored
        #: policy is later edited (policies are versioned separately).
        self.policy_id = policy_id
        self.policy_source = policy_source
        #: optimistic-concurrency / audit version, bumped on every update
        self.version = int(version)

    # -- state machine ----------------------------------------------------- #
    def _transition(self, action: str) -> ScenarioState:
        allowed = _TRANSITIONS[action]
        if self.state not in allowed:
            raise InvalidStateTransition(
                f"cannot {action} a scenario in state {self.state.value}")
        self.state = allowed[self.state]
        return self.state

    def validate(self):
        problems = self.validation_problems()
        if problems:
            raise ValidationError("; ".join(problems))
        return self._transition("validate")

    def start(self):
        return self._transition("start")

    def pause(self):
        return self._transition("pause")

    def resume(self):
        return self._transition("resume")

    def complete(self):
        return self._transition("complete")

    def archive(self):
        return self._transition("archive")

    def validation_problems(self) -> list:
        problems = []
        if not self.island.zones:
            problems.append("island has no zones")
        if not self.island.groups:
            problems.append("island has no population groups")
        if self.max_ticks <= 0:
            problems.append("max_ticks must be > 0")
        for rid in self.closed_route_ids:
            if rid not in self.island.routes:
                problems.append(f"closed route not on island: {rid}")
        for sid in self.opened_shelter_ids:
            if sid not in self.island.shelters:
                problems.append(f"opened shelter not on island: {sid}")
        return problems

    #: fields a client may change through CRUD update (PUT/PATCH)
    EDITABLE_FIELDS = ("name", "routing_strategy", "allocation_strategy",
                       "max_ticks", "seed", "closed_route_ids",
                       "opened_shelter_ids", "extra_ferry_capacity",
                       "policy_id", "policy_source")

    def apply_update(self, changes: dict) -> "Scenario":
        """CRUD update with state guard: only drafts are editable.

        Non-draft scenarios are immutable evidence of a run; clients clone
        to edit (the API returns 409 with that guidance).  Unknown fields
        and invalid values raise ``ValidationError``; ``version`` bumps.
        Hazard replacement is handled by the service layer rebuilding the
        scenario, because hazard kind/sector are constructor-level.
        """
        if self.state != ScenarioState.DRAFT:
            raise InvalidStateTransition(
                f"cannot edit a scenario in state {self.state.value}; "
                f"clone it to edit")
        unknown = set(changes) - set(self.EDITABLE_FIELDS)
        if unknown:
            raise ValidationError(
                f"fields not editable: {sorted(unknown)}")
        for key, value in changes.items():
            if key in ("closed_route_ids", "opened_shelter_ids"):
                value = set(value or [])
            elif key in ("max_ticks", "seed", "extra_ferry_capacity"):
                value = int(value)
            setattr(self, key, value)
        if not self.name:
            raise ValidationError("scenario name is required")
        problems = self.validation_problems()
        if problems:
            raise ValidationError("; ".join(problems))
        self.version += 1
        return self

    # -- effective island (what-if modifications applied) ------------------ #
    def effective_island(self) -> Island:
        """Clone of the island with this scenario's modifications applied."""
        island = self.island.clone()
        for rid in self.closed_route_ids:
            if rid in island.routes:
                island.routes[rid].closed = True
        for sid in self.opened_shelter_ids:
            if sid in island.shelters:
                island.shelters[sid].open = True
        if self.extra_ferry_capacity and island.ports:
            # Extra ferry capacity goes to the largest open port.
            port = max(island.ports.values(),
                       key=lambda p: p.ferry_capacity_per_tick)
            port.ferry_capacity_per_tick += self.extra_ferry_capacity
            port.open = True
        return island

    def clone(self, new_name=None, new_id=None) -> "Scenario":
        data = copy.deepcopy(self.to_dict())
        data["id"] = new_id or _new_id("scenario")
        data["name"] = new_name or f"{self.name} (copy)"
        data["state"] = ScenarioState.DRAFT.value
        return Scenario.from_dict(data)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "state": self.state.value,
                "island": self.island.to_dict(),
                "hazard": self.hazard.to_dict(),
                "closed_route_ids": sorted(self.closed_route_ids),
                "extra_ferry_capacity": self.extra_ferry_capacity,
                "opened_shelter_ids": sorted(self.opened_shelter_ids),
                "routing_strategy": self.routing_strategy,
                "allocation_strategy": self.allocation_strategy,
                "max_ticks": self.max_ticks, "seed": self.seed,
                "policy_id": self.policy_id,
                "policy_source": self.policy_source,
                "version": self.version}

    @classmethod
    def from_dict(cls, d: dict) -> "Scenario":
        return cls(d["name"], Island.from_dict(d["island"]),
                   Hazard.from_dict(d["hazard"]), id=d["id"],
                   state=ScenarioState(d.get("state", "draft")),
                   closed_route_ids=d.get("closed_route_ids", []),
                   extra_ferry_capacity=d.get("extra_ferry_capacity", 0),
                   opened_shelter_ids=d.get("opened_shelter_ids", []),
                   routing_strategy=d.get("routing_strategy", "balanced"),
                   allocation_strategy=d.get("allocation_strategy",
                                             "vulnerable_first"),
                   max_ticks=d.get("max_ticks", 60),
                   seed=d.get("seed", 42),
                   policy_id=d.get("policy_id"),
                   policy_source=d.get("policy_source"),
                   version=d.get("version", 1))

    def summary(self) -> dict:
        return {"id": self.id, "name": self.name, "state": self.state.value,
                "hazard": self.hazard.to_dict(),
                "island_id": self.island.id,
                "closed_route_ids": sorted(self.closed_route_ids),
                "extra_ferry_capacity": self.extra_ferry_capacity,
                "opened_shelter_ids": sorted(self.opened_shelter_ids),
                "routing_strategy": self.routing_strategy,
                "allocation_strategy": self.allocation_strategy,
                "max_ticks": self.max_ticks, "seed": self.seed,
                "policy_id": self.policy_id,
                "has_policy": self.policy_source is not None,
                "version": self.version}
