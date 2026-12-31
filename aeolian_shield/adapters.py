"""Adapters to external formats and notification channels.

Pattern: Adapter -- ``NotificationChannel`` implementations adapt alerts to
console/file sinks; ``GeoJsonImportAdapter`` adapts a GeoJSON-like dict to
the domain ``Island``; ``ICalendarAlertAdapter`` adapts alerts to iCalendar
(.ics) text.  The domain never knows these formats.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone

from .domain import (Island, PopulationGroup, Port, Route, Shelter,
                     TransportMode, Zone, ZoneKind)
from .errors import ValidationError


class NotificationChannel(ABC):
    """Adapter pattern: deliver an alert to some external sink."""

    @abstractmethod
    def send(self, alert) -> None:
        """Deliver one alert."""


class ConsoleNotificationAdapter(NotificationChannel):
    """Prints alerts; also keeps them in ``sent`` for inspection/tests."""

    def __init__(self, stream=None):
        self.stream = stream
        self.sent = []

    def send(self, alert):
        self.sent.append(alert)
        line = (f"[tick {alert.tick}] {alert.level.value.upper()}: "
                f"{alert.message}")
        if self.stream is not None:
            print(line, file=self.stream)
        else:
            print(line)


class FileNotificationAdapter(NotificationChannel):
    """Appends alerts as lines to a log file."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def send(self, alert):
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(f"tick={alert.tick} level={alert.level.value} "
                     f"scenario={alert.scenario_id} {alert.message}\n")


class GeoJsonImportAdapter:
    """Adapter pattern: GeoJSON-like FeatureCollection -> Island.

    Point features with ``properties.kind`` in zone kinds become zones
    (``population``/``vulnerable_population`` optional); points with
    ``kind == "shelter"``/``"port"`` also create a shelter/port in that
    zone; LineString features with ``properties.from``/``to`` zone ids
    become routes.  Coordinates are synthetic map units (0..100).
    """

    def import_island(self, data: dict, island_id="imported-island",
                      name="Imported synthetic island") -> Island:
        if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
            raise ValidationError("expected a GeoJSON FeatureCollection dict")
        island = Island(island_id, name)
        pending = []
        for feature in data.get("features", []):
            props = feature.get("properties", {})
            geometry = feature.get("geometry", {})
            kind = props.get("kind", "residential")
            if geometry.get("type") == "Point":
                x, y = geometry["coordinates"][:2]
                zone_id = props.get("id") or props.get("name", "zone")
                zone_kind = ZoneKind(kind) if kind in ZoneKind._value2member_map_ \
                    else ZoneKind.RESIDENTIAL
                island.add_zone(Zone(zone_id, props.get("name", zone_id),
                                     zone_kind, float(x), float(y),
                                     int(props.get("population", 0)),
                                     int(props.get("vulnerable_population", 0))))
                if kind == "shelter":
                    island.add_shelter(Shelter(
                        props.get("shelter_id", f"shelter-{zone_id}"),
                        props.get("name", zone_id), zone_id,
                        int(props.get("capacity", 0)),
                        bool(props.get("accessible", True)),
                        int(props.get("supplies", 0)),
                        bool(props.get("open", True))))
                if kind == "port":
                    island.add_port(Port(
                        props.get("port_id", f"port-{zone_id}"),
                        props.get("name", zone_id), zone_id,
                        int(props.get("ferry_capacity_per_tick", 0)),
                        bool(props.get("open", True))))
                if props.get("population"):
                    island.add_group(PopulationGroup(
                        f"group-{zone_id}", props.get("name", zone_id),
                        zone_id, int(props["population"]),
                        int(props.get("vulnerable_population", 0)),
                        bool(props.get("needs_accessible", False))))
            elif geometry.get("type") == "LineString":
                pending.append(props)
        for props in pending:
            island.add_route(Route(
                props.get("id") or f"route-{props['from']}-{props['to']}",
                props["from"], props["to"],
                float(props.get("distance_km", 1.0)),
                int(props.get("capacity_per_tick", 100)),
                TransportMode(props.get("mode", "bus")),
                float(props.get("base_time_ticks", 1.0)),
                bool(props.get("closed", False))))
        return island


class ICalendarAlertAdapter:
    """Adapter pattern: alerts -> iCalendar (.ics) text.

    Tick ``t`` maps to base time + t minutes (synthetic schedule), so the
    export is deterministic.
    """

    def __init__(self, base_time=None):
        self.base_time = base_time or datetime(2027, 1, 1, 9, 0,
                                               tzinfo=timezone.utc)

    @staticmethod
    def _escape(text: str) -> str:
        return (text.replace("\\", "\\\\").replace(";", "\\;")
                .replace(",", "\\,").replace("\n", "\\n"))

    def export(self, alerts) -> str:
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
                 "PRODID:-//Aeolian Shield//Synthetic Simulator//EN",
                 "CALSCALE:GREGORIAN"]
        for alert in alerts:
            start = self.base_time + timedelta(minutes=alert.tick)
            end = start + timedelta(minutes=15)
            fmt = "%Y%m%dT%H%M%SZ"
            lines += [
                "BEGIN:VEVENT",
                f"UID:{alert.id}@aeolian-shield.synthetic",
                f"DTSTAMP:{self.base_time.strftime(fmt)}",
                f"DTSTART:{start.strftime(fmt)}",
                f"DTEND:{end.strftime(fmt)}",
                f"SUMMARY:[{alert.level.value.upper()}] "
                f"{self._escape(alert.message)}",
                "DESCRIPTION:Synthetic training alert - not a real "
                "emergency notification.",
                "END:VEVENT",
            ]
        lines.append("END:VCALENDAR")
        return "\r\n".join(lines) + "\r\n"
