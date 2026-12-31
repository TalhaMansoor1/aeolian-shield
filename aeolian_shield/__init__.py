"""Aeolian Shield - synthetic volcanic island evacuation simulator.

Planning/training digital twin for a fictional island.  Not a real
emergency system; no real alert feeds.  Python 3.12; single third-party
runtime dependency (cryptography, for at-rest encryption) plus Leaflet/
OpenStreetMap and Open-Meteo service integrations with offline fallbacks.
"""
from .config import AppConfig
from .domain import (Alert, AlertLevel, Admin, Citizen, Island, MunicipalOperator,
                     Planner, Scenario, ScenarioState, ShelterManager)
from .errors import (AeolianError, CapacityError, InvalidStateTransition,
                     NotFoundError, SimulationError, ValidationError)
from .seed import build_default_scenario, build_synthetic_island
from .services import AeolianShieldFacade

__version__ = "2.1.0"
__all__ = [
    "AeolianShieldFacade", "AppConfig", "Alert", "AlertLevel",
    "AeolianError", "CapacityError", "Citizen", "InvalidStateTransition",
    "Admin", "Island", "MunicipalOperator", "NotFoundError", "Planner", "Scenario",
    "ScenarioState", "ShelterManager", "SimulationError", "ValidationError",
    "build_default_scenario", "build_synthetic_island",
]
