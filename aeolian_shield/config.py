"""Application configuration.

Pattern: Singleton -- ``AppConfig`` guarantees a single shared instance per
process via ``__new__``; ``AppConfig.get_instance()`` is the canonical access
point.  ``reset_for_tests`` exists so tests can obtain a clean instance.
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass


@dataclass
class AppConfig:
    """Singleton pattern: process-wide configuration for Aeolian Shield."""

    host: str = "127.0.0.1"
    port: int = 8000
    seed: int = 42
    max_ticks: int = 60
    data_dir: str = "data"
    synthetic_label: str = (
        "SYNTHETIC TRAINING SIMULATOR - fictional island, not a real "
        "emergency system, no real alert feeds."
    )

    _instance: "AppConfig | None" = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialised = False
            return cls._instance

    def __init__(self, host=None, port=None, seed=None, max_ticks=None,
                 data_dir=None, allow_role_header=None):
        if getattr(self, "_initialised", False):
            # Singleton: later constructions return the existing instance
            # unchanged unless explicitly reconfigured via configure().
            return
        self.host = host or os.environ.get("AEOLIAN_HOST", "127.0.0.1")
        self.port = int(port or os.environ.get("AEOLIAN_PORT", "8000"))
        self.seed = int(seed if seed is not None else 42)
        self.max_ticks = int(max_ticks or 60)
        self.data_dir = data_dir or os.environ.get("AEOLIAN_DATA_DIR", "data")
        # Dev-only fallback: trust an X-Role header instead of a signed
        # auth token.  OFF by default; enable explicitly with
        # AEOLIAN_ALLOW_ROLE_HEADER=1 for local debugging only.
        self.allow_role_header = (
            allow_role_header if allow_role_header is not None
            else os.environ.get("AEOLIAN_ALLOW_ROLE_HEADER", "")
            .strip().lower() in ("1", "true", "yes"))
        self.synthetic_label = (
            "SYNTHETIC TRAINING SIMULATOR - fictional island, not a real "
            "emergency system, no real alert feeds."
        )
        self._initialised = True

    @classmethod
    def get_instance(cls) -> "AppConfig":
        """Return the single shared instance, creating it on first use."""
        return cls()

    def configure(self, **overrides) -> "AppConfig":
        for key, value in overrides.items():
            if not hasattr(self, key):
                raise AttributeError(f"unknown config key: {key}")
            setattr(self, key, value)
        return self

    @classmethod
    def reset_for_tests(cls) -> None:
        with cls._lock:
            cls._instance = None
