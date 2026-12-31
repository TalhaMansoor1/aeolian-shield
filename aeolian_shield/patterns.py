"""Cross-cutting design patterns: Observer and Factory.

Pattern: Observer -- ``EventBus`` decouples producers (simulation engine,
services) from subscribers (alert service, logging, tests).
Pattern: Factory -- ``HazardFactory`` and ``ScenarioFactory`` centralise
construction of polymorphic hazards and fully-wired scenarios.
"""
from __future__ import annotations

import threading
from collections import defaultdict

from .domain import HAZARD_TYPES, Hazard, Scenario
from .errors import ValidationError


class EventBus:
    """Observer pattern: subscribe/publish with an in-memory history."""

    def __init__(self):
        self._subscribers = defaultdict(list)
        self._lock = threading.Lock()
        self.history = []  # list[(event_type, payload)]

    def subscribe(self, event_type: str, handler):
        with self._lock:
            self._subscribers[event_type].append(handler)
        return handler

    def unsubscribe(self, event_type: str, handler) -> bool:
        with self._lock:
            handlers = self._subscribers.get(event_type, [])
            if handler in handlers:
                handlers.remove(handler)
                return True
            return False

    def publish(self, event_type: str, payload=None) -> int:
        """Notify subscribers; returns how many handlers were called."""
        with self._lock:
            handlers = list(self._subscribers.get(event_type, []))
            handlers += list(self._subscribers.get("*", []))
            self.history.append((event_type, payload))
        for handler in handlers:
            handler(event_type, payload)
        return len(handlers)

    def clear(self):
        with self._lock:
            self._subscribers.clear()
            self.history.clear()


class HazardFactory:
    """Factory pattern: build a Hazard subclass by kind name."""

    @staticmethod
    def create(kind: str, sector_zone_ids, **kwargs) -> Hazard:
        klass = HAZARD_TYPES.get(kind)
        if klass is None:
            raise ValidationError(
                f"unknown hazard kind: {kind} "
                f"(known: {sorted(HAZARD_TYPES)})")
        return klass(sector_zone_ids, **kwargs)

    @staticmethod
    def kinds() -> list:
        return sorted(HAZARD_TYPES)


class ScenarioFactory:
    """Factory pattern: build validated-ready scenarios with defaults."""

    @staticmethod
    def create(name: str, island, hazard_kind: str = "ash_fall",
               sector_zone_ids=None, **scenario_kwargs) -> Scenario:
        if sector_zone_ids is None:
            sector_zone_ids = [z.id for z in island.zones.values()
                               if z.kind.value == "summit"]
        hazard_kwargs = {}
        for key in ("start_tick", "peak_tick", "max_intensity"):
            if key in scenario_kwargs:
                hazard_kwargs[key] = scenario_kwargs.pop(key)
        hazard = HazardFactory.create(hazard_kind, sector_zone_ids,
                                      **hazard_kwargs)
        return Scenario(name, island, hazard, **scenario_kwargs)
