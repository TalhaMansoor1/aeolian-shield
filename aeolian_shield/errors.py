"""Typed exception hierarchy for Aeolian Shield.

Every error raised by the domain/service layers derives from
``AeolianError`` so callers (API, CLI) can map failures to status codes
without catching bare ``Exception``.
"""
from __future__ import annotations


class AeolianError(Exception):
    """Base class for all Aeolian Shield errors."""


class ValidationError(AeolianError):
    """Input failed validation (bad values, unknown strategy, ...)."""


class NotFoundError(AeolianError):
    """A referenced entity (scenario, zone, route, ...) does not exist."""


class InvalidStateTransition(AeolianError):
    """A scenario state-machine transition that is not legal from here."""


class CapacityError(AeolianError):
    """An allocation or movement exceeded a capacity constraint."""


class SimulationError(AeolianError):
    """The simulation engine could not complete a run."""
