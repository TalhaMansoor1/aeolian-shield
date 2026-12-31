"""Discrete-time evacuation simulation engine.

Model: population groups are allocated to shelters by an
``AllocationStrategy``; people who cannot be sheltered head for a port and
leave by ferry (throughput-limited).  Movement is simulated tick by tick:
each tick, chunks of people enter routes subject to per-route capacity
(people/tick), per-zone departure capacity, closed routes, and hazard
impassability; paths are re-planned each tick with Dijkstra over
hazard/congestion-weighted edges, so blocked routes cause rerouting.
A seeded RNG makes runs fully deterministic for a given scenario seed.
"""
from __future__ import annotations

import math
import random
import threading
from dataclasses import dataclass, field

from .domain import Alert, AlertLevel
from .errors import SimulationError
from .graph import IslandGraph, dijkstra
from .strategies import allocation_strategy, routing_strategy

#: maximum people departing one zone per tick (node capacity)
ZONE_DEPARTURE_CAPACITY = 2000


# --------------------------------------------------------------------------- #
# Data-handling formulae (core-requirements area 1: standard formulae).
# Each is a pure function, unit-tested, and used by the metrics below.
# --------------------------------------------------------------------------- #
def evacuation_rate(evacuated: int, total_population: int) -> float:
    """evacuated / total population, in [0, 1] (1.0 if nobody to move)."""
    return evacuated / total_population if total_population else 1.0


def vulnerable_coverage(vulnerable_evacuated: int,
                        vulnerable_total: int) -> float:
    """vulnerable evacuated / vulnerable total, in [0, 1]."""
    return (vulnerable_evacuated / vulnerable_total
            if vulnerable_total else 1.0)


def shelter_load_ratio(load: int, effective_capacity: int) -> float:
    """shelter load / effective capacity (capacity limited by supplies)."""
    return load / effective_capacity if effective_capacity else 0.0


def congestion_ratio(people_on_route: int,
                     capacity_per_tick: int) -> float:
    """route flow this tick / route capacity per tick (1.0 = saturated)."""
    return (people_on_route / capacity_per_tick
            if capacity_per_tick else 0.0)


@dataclass
class TickSnapshot:
    """One tick of the replay timeline."""
    tick: int
    evacuated: int
    sheltered: int
    ferried: int
    in_transit: int
    waiting: int
    shelter_loads: dict = field(default_factory=dict)
    route_congestion: dict = field(default_factory=dict)  # route_id -> 0..1+
    hazard_max_intensity: float = 0.0
    policy_firings: list = field(default_factory=list)  # firings this tick

    def to_dict(self) -> dict:
        return {"tick": self.tick, "evacuated": self.evacuated,
                "sheltered": self.sheltered, "ferried": self.ferried,
                "in_transit": self.in_transit, "waiting": self.waiting,
                "shelter_loads": dict(self.shelter_loads),
                "route_congestion": {k: round(v, 3) for k, v in
                                     self.route_congestion.items()},
                "hazard_max_intensity": round(self.hazard_max_intensity, 3),
                "policy_firings": self.policy_firings}


@dataclass
class SimulationResult:
    scenario_id: str
    scenario_name: str
    metrics: dict
    timeline: list = field(default_factory=list)   # list[TickSnapshot]
    alerts: list = field(default_factory=list)     # list[Alert]
    allocation: dict = field(default_factory=dict)
    policy_firings: list = field(default_factory=list)  # list[dict]
    weather: dict | None = None   # third-party weather used, if any

    def to_dict(self) -> dict:
        return {"scenario_id": self.scenario_id,
                "scenario_name": self.scenario_name,
                "metrics": self.metrics,
                "timeline": [t.to_dict() for t in self.timeline],
                "alerts": [a.to_dict() for a in self.alerts],
                "allocation": self.allocation,
                "policy_firings": self.policy_firings,
                "weather": self.weather,
                "synthetic": True}


@dataclass
class _Chunk:
    group_id: str
    count: int
    vulnerable: int
    zone_id: str
    dest_kind: str            # "shelter" | "port" | "none"
    dest_id: str | None
    dest_zone_id: str | None
    on_route: str | None = None
    route_dest: str | None = None
    ticks_left: int = 0
    arrived: bool = False     # sheltered or ferried away

    def split(self, moving: int) -> "_Chunk":
        """Split off ``moving`` people, keeping vulnerable counts conserved."""
        vuln_moving = int(round(self.vulnerable * moving / self.count)) \
            if self.count else 0
        vuln_moving = max(0, min(moving, vuln_moving, self.vulnerable))
        self.count -= moving
        self.vulnerable -= vuln_moving
        return _Chunk(self.group_id, moving, vuln_moving, self.zone_id,
                      self.dest_kind, self.dest_id, self.dest_zone_id)


class SimulationEngine:
    """Lock-guarded discrete-time engine; one run at a time per engine."""

    def __init__(self, event_bus=None):
        self._lock = threading.Lock()
        self.event_bus = event_bus

    # -- setup ------------------------------------------------------------- #
    def _initial_chunks(self, island, allocation):
        chunks = []
        groups = {g.id: g for g in island.groups}
        for group_id, assignments in allocation.assignments.items():
            group = groups[group_id]
            # distribute the group's vulnerable count across its chunks
            total = group.size or 1
            vuln_left = group.vulnerable_count
            pieces = list(assignments)
            un = allocation.unassigned.get(group_id, 0)
            if un:
                pieces.append((None, un))
            for i, (shelter_id, people) in enumerate(pieces):
                if i == len(pieces) - 1:
                    vuln = vuln_left
                else:
                    vuln = min(vuln_left,
                               int(round(group.vulnerable_count
                                         * people / total)))
                vuln_left -= vuln
                if shelter_id is not None:
                    shelter = island.shelters[shelter_id]
                    chunks.append(_Chunk(group_id, people, vuln,
                                         group.zone_id, "shelter",
                                         shelter_id, shelter.zone_id))
                else:
                    port = self._nearest_port(island, group.zone_id)
                    if port is None:
                        chunks.append(_Chunk(group_id, people, vuln,
                                             group.zone_id, "none",
                                             None, None))
                    else:
                        chunks.append(_Chunk(group_id, people, vuln,
                                             group.zone_id, "port",
                                             port.id, port.zone_id))
        return chunks

    @staticmethod
    def _nearest_port(island, zone_id):
        ports = [p for p in island.ports.values() if p.open]
        if not ports:
            return None
        zone = island.zone(zone_id)
        return min(ports, key=lambda p: zone.distance_to(
            island.zone(p.zone_id)))

    # -- main loop --------------------------------------------------------- #
    def run(self, scenario, policy=None, weather=None) -> SimulationResult:
        """Run a scenario, optionally driven by an evacuation policy.

        ``policy`` is a parsed ``policy.PolicyDocument`` (DSL): its
        directives override routing/allocation choices and weights, and
        its rules are evaluated every tick by ``PolicyRuntime``.
        ``weather`` is a ``weather.WeatherSnapshot`` (third-party
        Open-Meteo data or its synthetic fallback): for ash/gas hazards
        the plume sector is rotated downwind of the summit.
        """
        with self._lock:
            return self._run_locked(scenario, policy=policy,
                                    weather=weather)

    def _run_locked(self, scenario, policy=None,
                    weather=None) -> SimulationResult:
        island = scenario.effective_island()
        hazard = scenario.hazard
        if not island.groups:
            raise SimulationError("scenario island has no population groups")
        rng = random.Random(scenario.seed)
        weather_dict = self._apply_weather(island, hazard, weather)
        # Policy directives replace hardcoded strategy choices.
        routing = routing_strategy(
            (policy.routing if policy and policy.routing
             else scenario.routing_strategy),
            hazard_weight=policy.hazard_weight if policy else None,
            congestion_weight=(policy.congestion_weight
                               if policy else None))
        allocator = allocation_strategy(
            policy.allocation if policy and policy.allocation
            else scenario.allocation_strategy)
        runtime = None
        if policy is not None:
            from .policy import PolicyRuntime
            runtime = PolicyRuntime(policy)
        total_population = island.total_population
        total_vulnerable = island.vulnerable_population
        policy_firings: list = []
        alerts: list = []
        alerted_levels = set()

        def emit_alert(level, tick, message, dedupe=True):
            if dedupe and level in alerted_levels:
                return
            alerted_levels.add(level)
            alert = Alert(level, message, tick=tick,
                          scenario_id=scenario.id)
            alerts.append(alert)
            if self.event_bus:
                self.event_bus.publish("alert", alert)

        def policy_context(tick, evacuated_now, waiting_now,
                           congestion_now, loads_now):
            return {
                "tick": tick,
                "hazard_kind": hazard.name,
                "hazard_intensity": max(
                    (hazard.intensity_at(tick, z)
                     for z in island.zones.values()), default=0.0),
                "hazard": {hazard.name: max(
                    (hazard.intensity_at(tick, z)
                     for z in island.zones.values()), default=0.0)},
                "unassigned": total_population - evacuated_now,
                "waiting": waiting_now,
                "evacuated": evacuated_now,
                "sheltered": 0, "ferried": 0,
                "vulnerable_coverage": 0.0,
                "congestion": dict(congestion_now),
                "shelter_loads": dict(loads_now),
            }

        # Tick-0 policy evaluation happens BEFORE allocation, so rules
        # like "WHEN tick >= 0 THEN OPEN shelter west-hall" change the
        # allocation itself, not just later movement.
        extra_ferry = 0
        if runtime is not None:
            firings = runtime.evaluate(policy_context(
                0, 0, total_population, {}, {}))
            for firing in firings:
                extra_ferry += self._apply_policy_firing(
                    firing, island, [], emit_alert)
                policy_firings.append(firing.to_dict())
        allocation = allocator.allocate(
            island.groups, list(island.shelters.values()), island,
            accessible_only=bool(policy and policy.accessible_only),
            prioritise_vulnerable=bool(
                policy and policy.prioritise_vulnerable))
        chunks = self._initial_chunks(island, allocation)

        sheltered = ferried = 0
        sheltered_vuln = ferried_vuln = 0
        shelter_loads = {sid: 0 for sid in island.shelters}
        route_flow_total = {rid: 0 for rid in island.routes}
        route_max_congestion = {rid: 0.0 for rid in island.routes}
        congestion_prev: dict = {}
        timeline: list[TickSnapshot] = []
        last_arrival_tick = 0
        ticks_run = 0
        # remaining shelter capacity for mid-run policy re-allocation
        shelter_remaining = {
            sid: (sh.effective_capacity - allocation.shelter_loads.get(sid, 0)
                  if sh.open else 0)
            for sid, sh in island.shelters.items()}

        emit_alert(AlertLevel.INFO, 0,
                   f"Simulation started for '{scenario.name}' "
                   f"(synthetic island).")

        for tick in range(scenario.max_ticks + 1):
            ticks_run = tick
            hazard_max = max(
                (hazard.intensity_at(tick, z) for z in island.zones.values()),
                default=0.0)
            if hazard_max >= 0.5:
                emit_alert(AlertLevel.WARNING, tick,
                           f"{hazard.name} intensity reached "
                           f"{hazard_max:.2f}; evacuation routes affected.")
            if hazard_max >= 0.85:
                emit_alert(AlertLevel.EMERGENCY, tick,
                           f"{hazard.name} at emergency intensity "
                           f"{hazard_max:.2f} in sector "
                           f"{sorted(hazard.sector_zone_ids)}.")

            # 0) policy rules for this tick (edge-triggered; tick 0 was
            #    already evaluated pre-allocation, so it cannot refire)
            tick_firings = []
            if runtime is not None and tick > 0:
                waiting_now = sum(c.count for c in chunks
                                  if not c.arrived and not c.on_route)
                ctx = policy_context(tick, sheltered + ferried,
                                     waiting_now, congestion_prev,
                                     shelter_loads)
                ctx["sheltered"] = sheltered
                ctx["ferried"] = ferried
                ctx["vulnerable_coverage"] = vulnerable_coverage(
                    sheltered_vuln + ferried_vuln, total_vulnerable)
                for firing in runtime.evaluate(ctx):
                    extra_ferry += self._apply_policy_firing(
                        firing, island, chunks, emit_alert,
                        shelter_remaining=shelter_remaining)
                    policy_firings.append(firing.to_dict())
                    tick_firings.append(firing.to_dict())

            # 1) advance chunks already on a route
            for chunk in chunks:
                if chunk.on_route and not chunk.arrived:
                    chunk.ticks_left -= 1
                    if chunk.ticks_left <= 0:
                        chunk.zone_id = chunk.route_dest
                        chunk.on_route = None
                        chunk.route_dest = None

            # 2) arrivals at destination shelters
            for chunk in chunks:
                if (not chunk.arrived and chunk.on_route is None
                        and chunk.dest_kind == "shelter"
                        and chunk.zone_id == chunk.dest_zone_id):
                    chunk.arrived = True
                    sheltered += chunk.count
                    sheltered_vuln += chunk.vulnerable
                    shelter_loads[chunk.dest_id] += chunk.count
                    last_arrival_tick = tick

            # 3) ferry boarding at ports (throughput-limited)
            ferry_left = {p.id: p.ferry_capacity_per_tick
                          for p in island.ports.values() if p.open}
            if extra_ferry and ferry_left:
                biggest = max(ferry_left, key=lambda pid: ferry_left[pid])
                ferry_left[biggest] += extra_ferry
            new_chunks = []
            for chunk in chunks:
                if (not chunk.arrived and chunk.on_route is None
                        and chunk.dest_kind == "port"
                        and chunk.zone_id == chunk.dest_zone_id
                        and ferry_left.get(chunk.dest_id, 0) > 0):
                    board = min(chunk.count, ferry_left[chunk.dest_id])
                    ferry_left[chunk.dest_id] -= board
                    if board == chunk.count:
                        chunk.arrived = True
                        ferried += board
                        ferried_vuln += chunk.vulnerable
                    else:
                        leaving = chunk.split(board)
                        leaving.arrived = True
                        ferried += board
                        ferried_vuln += leaving.vulnerable
                        new_chunks.append(leaving)
                    last_arrival_tick = tick
            chunks.extend(new_chunks)

            evacuated = sheltered + ferried
            if evacuated >= total_population:
                timeline.append(self._snapshot(
                    tick, evacuated, sheltered, ferried, chunks,
                    shelter_loads, {}, hazard_max))
                break
            if tick == scenario.max_ticks:
                timeline.append(self._snapshot(
                    tick, evacuated, sheltered, ferried, chunks,
                    shelter_loads, {}, hazard_max))
                break

            # 4) movement: re-plan paths, enter routes within capacity
            graph = IslandGraph.build(island, hazard, tick=tick,
                                      congestion=congestion_prev,
                                      weight_fn=routing.weight_fn())
            route_left = {rid: r.capacity_per_tick
                          for rid, r in island.routes.items()}
            zone_departures = {zid: ZONE_DEPARTURE_CAPACITY
                               for zid in island.zones}
            route_used = {rid: 0 for rid in island.routes}
            order = [c for c in chunks
                     if not c.arrived and c.on_route is None
                     and c.dest_zone_id is not None
                     and c.zone_id != c.dest_zone_id]
            rng.shuffle(order)  # seeded: deterministic tie-breaking
            # Optimisation: many chunks share (zone, destination) pairs;
            # cache Dijkstra results per tick instead of re-running the
            # search per chunk (benchmarks/benchmark.py measures this).
            path_cache: dict = {}
            spawned = []
            for chunk in order:
                if chunk.count <= 0:
                    continue
                cache_key = (chunk.zone_id, chunk.dest_zone_id)
                if cache_key not in path_cache:
                    path_cache[cache_key] = dijkstra(
                        graph, chunk.zone_id, chunk.dest_zone_id)[0]
                path = path_cache[cache_key]
                if len(path) < 2:
                    continue  # blocked / unreachable this tick: wait
                edge = graph.edge(path[0], path[1])
                if edge is None:
                    continue
                moving = min(chunk.count, route_left[edge.route_id],
                             zone_departures[chunk.zone_id])
                if moving <= 0:
                    continue
                route = island.routes[edge.route_id]
                travel_ticks = max(
                    1, math.ceil(route.base_time_ticks
                                 * min(edge.hazard_factor, 3.0)))
                if moving == chunk.count:
                    traveller = chunk
                else:
                    traveller = chunk.split(moving)
                    spawned.append(traveller)
                traveller.on_route = edge.route_id
                traveller.route_dest = path[1]
                traveller.ticks_left = travel_ticks
                route_left[edge.route_id] -= moving
                zone_departures[chunk.zone_id] -= moving
                route_used[edge.route_id] += moving
            chunks.extend(spawned)
            chunks = [c for c in chunks if c.count > 0 or c.arrived]

            congestion_now = {}
            for rid, used in route_used.items():
                if used:
                    ratio = congestion_ratio(
                        used, island.routes[rid].capacity_per_tick)
                    congestion_now[rid] = ratio
                    route_flow_total[rid] += used
                    route_max_congestion[rid] = max(
                        route_max_congestion[rid], ratio)
            congestion_prev = congestion_now

            evacuated = sheltered + ferried
            snap = self._snapshot(
                tick, evacuated, sheltered, ferried, chunks, shelter_loads,
                congestion_now, hazard_max)
            snap.policy_firings = tick_firings
            timeline.append(snap)
            if self.event_bus:
                self.event_bus.publish("tick", timeline[-1])

        evacuated = sheltered + ferried
        vulnerable_evacuated = sheltered_vuln + ferried_vuln
        bottlenecks = sorted(
            ({"route_id": rid,
              "max_congestion": round(route_max_congestion[rid], 3),
              "total_flow": route_flow_total[rid]}
             for rid in island.routes if route_flow_total[rid] > 0),
            key=lambda b: (-b["max_congestion"], -b["total_flow"],
                           b["route_id"]))[:5]
        metrics = {
            "evacuation_time_ticks": (last_arrival_tick
                                      if evacuated == total_population
                                      else scenario.max_ticks),
            "ticks_run": ticks_run,
            "total_population": total_population,
            "evacuated": evacuated,
            "sheltered": sheltered,
            "ferried": ferried,
            "unassigned": total_population - evacuated,
            "allocation_unassigned": allocation.total_unassigned,
            "shelter_loads": dict(shelter_loads),
            "bottleneck_routes": bottlenecks,
            "vulnerable_total": total_vulnerable,
            "vulnerable_evacuated": vulnerable_evacuated,
            "vulnerable_coverage": round(vulnerable_coverage(
                vulnerable_evacuated, total_vulnerable), 4),
            "evacuation_rate": round(evacuation_rate(
                evacuated, total_population), 4),
            "shelter_load_ratios": {
                sid: round(shelter_load_ratio(
                    load, island.shelters[sid].effective_capacity), 4)
                for sid, load in shelter_loads.items()},
            "policy_name": policy.name if policy else None,
            "policy_firing_count": len(policy_firings),
        }
        emit_alert(AlertLevel.INFO if evacuated == total_population
                   else AlertLevel.WATCH,
                   ticks_run,
                   f"Simulation finished: {evacuated}/{total_population} "
                   f"evacuated in {metrics['evacuation_time_ticks']} ticks.")
        # the finish alert reuses INFO which may already be emitted; ensure
        # it is recorded even if the level was used before
        if not any(a.tick == ticks_run and "finished" in a.message
                   for a in alerts):
            alerts.append(Alert(
                AlertLevel.INFO if evacuated == total_population
                else AlertLevel.WATCH,
                f"Simulation finished: {evacuated}/{total_population} "
                f"evacuated in {metrics['evacuation_time_ticks']} ticks.",
                tick=ticks_run, scenario_id=scenario.id))
        result = SimulationResult(scenario.id, scenario.name, metrics,
                                  timeline, alerts, allocation.to_dict(),
                                  policy_firings=policy_firings,
                                  weather=weather_dict)
        if self.event_bus:
            self.event_bus.publish("simulation_completed", result)
        return result

    @staticmethod
    def _apply_weather(island, hazard, weather):
        """Rotate ash/gas plume sector downwind using third-party wind.

        Custom logic wrapping the Open-Meteo adapter output: bearings of
        zones from the summit (screen coords: x east, y south) within
        +/-45 degrees of the wind's drift bearing become the sector.
        Returns a JSON-able weather record for the result, or None.
        """
        if weather is None:
            return None
        record = weather.to_dict() if hasattr(weather, "to_dict") \
            else dict(weather)
        if hazard.name in ("ash_fall", "gas_plume"):
            summit = island.zones.get("summit")
            drift = None
            if hasattr(weather, "plume_drift"):
                drift = weather.plume_drift()["bearing_deg"]
            elif isinstance(weather, dict):
                drift = (weather.get("plume_drift") or {}).get(
                    "bearing_deg")
            if summit is not None and drift is not None:
                sector = []
                for zone in island.zones.values():
                    if zone.id == summit.id:
                        sector.append(zone.id)
                        continue
                    bearing = (math.degrees(math.atan2(
                        zone.x - summit.x, -(zone.y - summit.y))) % 360)
                    diff = abs((bearing - drift + 180) % 360 - 180)
                    if diff <= 45:
                        sector.append(zone.id)
                if len(sector) > 1:
                    hazard.sector_zone_ids = set(sector)
                    record["plume_sector_zone_ids"] = sorted(sector)
        return record

    def _apply_policy_firing(self, firing, island, chunks, emit_alert,
                             shelter_remaining=None) -> int:
        """Apply one policy firing's actions; returns extra ferry added."""
        extra_ferry = 0
        for action in firing.actions:
            if action.kind == "close_route" and \
                    action.target in island.routes:
                island.routes[action.target].closed = True
            elif action.kind == "open_route" and \
                    action.target in island.routes:
                island.routes[action.target].closed = False
            elif action.kind == "open_shelter" and \
                    action.target in island.shelters:
                shelter = island.shelters[action.target]
                was_closed = not shelter.open
                shelter.open = True
                if was_closed and shelter_remaining is not None:
                    shelter_remaining[shelter.id] = \
                        shelter.effective_capacity
                    self._reallocate_to_shelter(
                        island, chunks, shelter, shelter_remaining)
            elif action.kind == "close_shelter" and \
                    action.target in island.shelters:
                shelter = island.shelters[action.target]
                shelter.open = False
                # waiting chunks bound there head for a port instead
                for chunk in chunks:
                    if (not chunk.arrived and chunk.on_route is None
                            and chunk.dest_kind == "shelter"
                            and chunk.dest_id == shelter.id):
                        port = self._nearest_port(island, chunk.zone_id)
                        if port is not None:
                            chunk.dest_kind = "port"
                            chunk.dest_id = port.id
                            chunk.dest_zone_id = port.zone_id
            elif action.kind == "add_ferry":
                extra_ferry += int(action.value or 0)
            elif action.kind == "alert":
                level = AlertLevel(str(action.value or "warning"))
                emit_alert(level, firing.tick,
                           action.message or
                           f"Policy alert ({level.value}) at tick "
                           f"{firing.tick}.", dedupe=False)
        return extra_ferry

    @staticmethod
    def _reallocate_to_shelter(island, chunks, shelter,
                               shelter_remaining):
        """Move waiting port-bound chunks into a newly opened shelter."""
        for chunk in list(chunks):
            room = shelter_remaining.get(shelter.id, 0)
            if room <= 0:
                break
            if (chunk.arrived or chunk.on_route is not None
                    or chunk.dest_kind != "port"):
                continue
            move = min(chunk.count, room)
            if move == chunk.count:
                chunk.dest_kind = "shelter"
                chunk.dest_id = shelter.id
                chunk.dest_zone_id = shelter.zone_id
            else:
                piece = chunk.split(move)
                piece.dest_kind = "shelter"
                piece.dest_id = shelter.id
                piece.dest_zone_id = shelter.zone_id
                chunks.append(piece)
            shelter_remaining[shelter.id] -= move

    @staticmethod
    def _snapshot(tick, evacuated, sheltered, ferried, chunks,
                  shelter_loads, congestion, hazard_max) -> TickSnapshot:
        in_transit = sum(c.count for c in chunks
                         if not c.arrived and c.on_route)
        waiting = sum(c.count for c in chunks
                      if not c.arrived and not c.on_route)
        return TickSnapshot(tick, evacuated, sheltered, ferried, in_transit,
                            waiting, dict(shelter_loads), dict(congestion),
                            hazard_max)
