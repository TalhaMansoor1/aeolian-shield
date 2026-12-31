"""Third-party weather integration: Open-Meteo adapter + plume drift logic.

The island and its population are synthetic, but the weather is real: this
adapter queries the free Open-Meteo forecast API (no API key) for actual
Aeolian coordinates -- Stromboli and Vulcano -- and turns the returned
wind into a volcanic-plume drift estimate.  That estimate is the custom
logic wrapping the third-party data: meteorological wind direction is the
direction the wind blows *from*, so a plume drifts toward the opposite
bearing, and zones lying within +/-45 degrees of that bearing are flagged
as potentially downwind (``plume_sector_hint``).

Resilience contract: ``get_weather`` never raises for network problems.
Responses are cached for a TTL; on any failure (exception, malformed JSON,
missing fields) or when ``allow_network=False``, a deterministic synthetic
fallback snapshot is returned instead, clearly labelled via ``source`` so
the UI/report can disclose that the figures are not live.

The default HTTP fetch uses ``urllib.request`` from the standard library:
zero extra dependency for one small JSON GET, so the module works in the
bare Python 3.12 environment; ``requests`` remains optional.  Tests inject
a fake ``fetch`` callable and a fake clock, so no live network is needed.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from .errors import ValidationError

__all__ = [
    "COMPASS_POINTS", "OpenMeteoAdapter", "STROMBOLI", "VULCANO",
    "WeatherSnapshot", "angular_difference", "compass_for_bearing",
    "plume_sector_hint",
]

#: Approximate real coordinates (lat, lon) of Aeolian volcanoes.
STROMBOLI = (38.789, 15.213)
VULCANO = (38.404, 14.962)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
_CURRENT_FIELDS = "temperature_2m,weather_code,wind_speed_10m," \
                  "wind_direction_10m"

COMPASS_POINTS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def compass_for_bearing(bearing_deg: float) -> str:
    """8-point compass label for a bearing (0=N, 90=E, clockwise)."""
    index = int(((bearing_deg % 360.0) + 22.5) // 45.0) % 8
    return COMPASS_POINTS[index]


def angular_difference(a_deg: float, b_deg: float) -> float:
    """Smallest absolute angle between two bearings, in [0, 180]."""
    return abs((a_deg - b_deg + 180.0) % 360.0 - 180.0)


@dataclass
class WeatherSnapshot:
    """One weather observation (live, cached, or synthetic fallback).

    ``wind_direction_deg`` follows the meteorological convention: the
    direction the wind blows *from* (270 = wind from the west).
    ``source`` is ``"open-meteo"``, ``"cache"`` or ``"synthetic-fallback"``
    so consumers can label non-live data honestly.  ``observed_at`` is the
    provider's observation time string; ``fetched_at`` is epoch seconds
    when this snapshot was obtained.
    """

    latitude: float
    longitude: float
    wind_speed_kmh: float
    wind_direction_deg: float
    temperature_c: float
    weather_code: int
    observed_at: str = ""
    source: str = "synthetic-fallback"
    fetched_at: float = field(default_factory=time.time)

    def __post_init__(self):
        self.latitude = float(self.latitude)
        self.longitude = float(self.longitude)
        self.wind_speed_kmh = float(self.wind_speed_kmh)
        self.wind_direction_deg = float(self.wind_direction_deg) % 360.0
        self.temperature_c = float(self.temperature_c)
        self.weather_code = int(self.weather_code)
        self.fetched_at = float(self.fetched_at)

    @property
    def wind_to_deg(self) -> float:
        """Bearing the wind blows *toward* (opposite of the FROM bearing)."""
        return (self.wind_direction_deg + 180.0) % 360.0

    def plume_drift(self) -> dict:
        """Where a summit plume would drift under this wind.

        Returns ``{bearing_deg, compass, speed_kmh, description}`` where
        the bearing is the downwind (TO) direction.
        """
        bearing = self.wind_to_deg
        compass = compass_for_bearing(bearing)
        if self.wind_speed_kmh <= 0:
            description = "Calm wind: plume rises roughly vertically"
        else:
            description = (
                f"Plume drifts toward {compass} ({bearing:.0f} deg) at "
                f"{self.wind_speed_kmh:.1f} km/h")
        return {"bearing_deg": bearing, "compass": compass,
                "speed_kmh": self.wind_speed_kmh,
                "description": description}

    def to_dict(self) -> dict:
        return {
            "latitude": self.latitude, "longitude": self.longitude,
            "wind_speed_kmh": self.wind_speed_kmh,
            "wind_direction_deg": self.wind_direction_deg,
            "wind_to_deg": self.wind_to_deg,
            "temperature_c": self.temperature_c,
            "weather_code": self.weather_code,
            "observed_at": self.observed_at, "source": self.source,
            "fetched_at": self.fetched_at,
            "plume_drift": self.plume_drift(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "WeatherSnapshot":
        return cls(
            latitude=d["latitude"], longitude=d["longitude"],
            wind_speed_kmh=d["wind_speed_kmh"],
            wind_direction_deg=d["wind_direction_deg"],
            temperature_c=d["temperature_c"],
            weather_code=d["weather_code"],
            observed_at=d.get("observed_at", ""),
            source=d.get("source", "synthetic-fallback"),
            fetched_at=d.get("fetched_at", time.time()),
        )


def plume_sector_hint(snapshot: WeatherSnapshot,
                      zone_bearings: dict) -> list:
    """Zone ids lying downwind of the summit under ``snapshot``'s wind.

    ``zone_bearings`` maps zone id -> bearing (degrees, clockwise from
    north) of that zone as seen from the summit.  A zone is flagged when
    its bearing is within +/-45 degrees of the plume-drift bearing,
    handling wrap-around across 0/360.  Input order is preserved.  This
    is a hint for scenario design, not a dispersion model.
    """
    drift = snapshot.plume_drift()["bearing_deg"]
    flagged = []
    for zone_id, bearing in zone_bearings.items():
        if angular_difference(float(bearing), drift) <= 45.0:
            flagged.append(zone_id)
    return flagged


def _default_fetch(url: str, timeout: float) -> dict:
    """GET ``url`` with urllib (stdlib) and parse the JSON body."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "AeolianShield/1.0 (SE exam project)"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class OpenMeteoAdapter:
    """Adapter over the Open-Meteo forecast API with cache + fallback.

    ``fetch(url, timeout) -> dict`` is injectable for tests; the default
    uses :func:`_default_fetch`.  ``clock`` is injectable so cache TTL
    behaviour is testable without sleeping.
    """

    def __init__(self, fetch=None, cache_ttl_seconds: float = 900,
                 timeout: float = 5.0, clock=time.time):
        self._fetch = fetch or _default_fetch
        self.cache_ttl_seconds = float(cache_ttl_seconds)
        self.timeout = float(timeout)
        self._clock = clock
        self._cache: dict[tuple[float, float], WeatherSnapshot] = {}

    @staticmethod
    def build_url(latitude: float, longitude: float) -> str:
        return (f"{OPEN_METEO_URL}?latitude={latitude}"
                f"&longitude={longitude}&current={_CURRENT_FIELDS}")

    def get_weather(self, latitude: float, longitude: float,
                    allow_network: bool = True) -> WeatherSnapshot:
        """Current weather at a point; never raises for network problems.

        Fresh cache entries are returned with ``source="cache"`` (even
        when ``allow_network`` is False).  Otherwise the API is queried
        and parsed; any failure -- or ``allow_network=False`` with no
        fresh cache -- yields the deterministic synthetic fallback.
        Invalid coordinates are a programming error and raise
        :class:`ValidationError`.
        """
        latitude, longitude = float(latitude), float(longitude)
        if not (-90.0 <= latitude <= 90.0) \
                or not (-180.0 <= longitude <= 180.0):
            raise ValidationError(
                f"coordinates out of range: {latitude}, {longitude}")
        key = (round(latitude, 4), round(longitude, 4))
        cached = self._cache.get(key)
        if cached is not None and \
                self._clock() - cached.fetched_at < self.cache_ttl_seconds:
            return replace(cached, source="cache")
        if not allow_network:
            return self._synthetic_fallback(latitude, longitude)
        try:
            payload = self._fetch(self.build_url(latitude, longitude),
                                  self.timeout)
            snapshot = self._parse(payload, latitude, longitude)
        except Exception:
            # Deliberately broad: DNS, HTTP, timeout, bad JSON, missing
            # fields -- all degrade to the labelled fallback, never crash
            # a planning session because a third-party API is down.
            return self._synthetic_fallback(latitude, longitude)
        self._cache[key] = snapshot
        return snapshot

    def _parse(self, payload, latitude: float,
               longitude: float) -> WeatherSnapshot:
        if not isinstance(payload, dict):
            raise ValueError("weather payload is not a JSON object")
        current = payload.get("current")
        if not isinstance(current, dict):
            raise ValueError("weather payload has no 'current' object")
        # KeyError/TypeError/ValueError here are caught by get_weather.
        wind_speed = float(current["wind_speed_10m"])
        if wind_speed < 0:
            raise ValueError("negative wind speed in payload")
        return WeatherSnapshot(
            latitude=latitude, longitude=longitude,
            wind_speed_kmh=wind_speed,
            wind_direction_deg=float(current["wind_direction_10m"]),
            temperature_c=float(current["temperature_2m"]),
            weather_code=int(current["weather_code"]),
            observed_at=str(current.get("time") or self._now_iso()),
            source="open-meteo",
            fetched_at=self._clock(),
        )

    def _now_iso(self) -> str:
        return datetime.fromtimestamp(self._clock(),
                                      tz=timezone.utc).isoformat()

    def _synthetic_fallback(self, latitude: float,
                            longitude: float) -> WeatherSnapshot:
        """Deterministic stand-in weather derived from coordinates only.

        The same (lat, lon) always yields the same wind/temperature/code,
        so offline demos and tests are reproducible; only ``observed_at``
        /``fetched_at`` reflect the (injectable) clock.  Values are
        plausible Aeolian ranges, not measurements -- hence the explicit
        ``synthetic-fallback`` source label.
        """
        digest = hashlib.sha256(
            f"{latitude:.4f},{longitude:.4f}".encode("ascii")).digest()
        wind_speed = 5.0 + digest[0] % 31          # 5..35 km/h
        wind_direction = float((digest[1] * 256 + digest[2]) % 360)
        temperature = 12.0 + digest[3] % 17        # 12..28 deg C
        weather_code = (0, 1, 2, 3, 61)[digest[4] % 5]
        return WeatherSnapshot(
            latitude=latitude, longitude=longitude,
            wind_speed_kmh=wind_speed,
            wind_direction_deg=wind_direction,
            temperature_c=temperature,
            weather_code=weather_code,
            observed_at=self._now_iso(),
            source="synthetic-fallback",
            fetched_at=self._clock(),
        )

    @staticmethod
    def plume_sector_hint(snapshot: WeatherSnapshot,
                          zone_bearings: dict) -> list:
        """Delegate to the module-level :func:`plume_sector_hint`."""
        return plume_sector_hint(snapshot, zone_bearings)
