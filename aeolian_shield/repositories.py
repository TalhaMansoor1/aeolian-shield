"""Persistence behind a repository interface.

Pattern: Repository -- ``ScenarioRepository`` is the ABC; in-memory, JSON
file and SQLite implementations have identical behaviour (save/get/list/
delete, raising ``NotFoundError`` for missing ids) so services never depend
on a storage technology.  This is deliberately not a DB-focused design:
scenarios serialise to plain dicts via ``Scenario.to_dict``.
"""
from __future__ import annotations

import copy
import json
import os
import sqlite3
import threading
from abc import ABC, abstractmethod

from .domain import Scenario
from .errors import NotFoundError


class ScenarioRepository(ABC):
    """Repository pattern: storage-agnostic scenario persistence."""

    @abstractmethod
    def save(self, scenario: Scenario) -> Scenario:
        """Insert or replace a scenario; returns it."""

    @abstractmethod
    def get(self, scenario_id: str) -> Scenario:
        """Return the scenario or raise ``NotFoundError``."""

    @abstractmethod
    def list(self) -> list:
        """All scenarios, ordered by name."""

    @abstractmethod
    def delete(self, scenario_id: str) -> None:
        """Remove a scenario or raise ``NotFoundError``."""

    def exists(self, scenario_id: str) -> bool:
        try:
            self.get(scenario_id)
            return True
        except NotFoundError:
            return False

    @staticmethod
    def _round_trip(scenario: Scenario) -> Scenario:
        """Deep-copy via serialisation so stored state cannot be mutated."""
        return Scenario.from_dict(copy.deepcopy(scenario.to_dict()))


class InMemoryScenarioRepository(ScenarioRepository):
    def __init__(self):
        self._store = {}
        self._lock = threading.Lock()

    def save(self, scenario):
        with self._lock:
            self._store[scenario.id] = self._round_trip(scenario)
        return scenario

    def get(self, scenario_id):
        with self._lock:
            stored = self._store.get(scenario_id)
        if stored is None:
            raise NotFoundError(f"unknown scenario: {scenario_id}")
        return self._round_trip(stored)

    def list(self):
        with self._lock:
            items = list(self._store.values())
        return sorted((self._round_trip(s) for s in items),
                      key=lambda s: s.name)

    def delete(self, scenario_id):
        with self._lock:
            if scenario_id not in self._store:
                raise NotFoundError(f"unknown scenario: {scenario_id}")
            del self._store[scenario_id]


class JsonScenarioRepository(ScenarioRepository):
    """One JSON file holding {scenario_id: scenario_dict}."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if not os.path.exists(path):
            self._write({})

    def _read(self) -> dict:
        with open(self.path, encoding="utf-8") as fh:
            return json.load(fh)

    def _write(self, data: dict) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
        os.replace(tmp, self.path)  # atomic on POSIX

    def save(self, scenario):
        with self._lock:
            data = self._read()
            data[scenario.id] = scenario.to_dict()
            self._write(data)
        return scenario

    def get(self, scenario_id):
        with self._lock:
            data = self._read()
        if scenario_id not in data:
            raise NotFoundError(f"unknown scenario: {scenario_id}")
        return Scenario.from_dict(migrate_document("scenario", data[scenario_id]))

    def list(self):
        with self._lock:
            data = self._read()
        return sorted((Scenario.from_dict(migrate_document("scenario", d)) for d in data.values()),
                      key=lambda s: s.name)

    def delete(self, scenario_id):
        with self._lock:
            data = self._read()
            if scenario_id not in data:
                raise NotFoundError(f"unknown scenario: {scenario_id}")
            del data[scenario_id]
            self._write(data)


class SqliteScenarioRepository(ScenarioRepository):
    """SQLite table scenarios(id TEXT PRIMARY KEY, data TEXT)."""

    def __init__(self, path: str = ":memory:"):
        self.path = path
        self._lock = threading.Lock()
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)),
                        exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS scenarios "
                "(id TEXT PRIMARY KEY, name TEXT, data TEXT)")
            self._conn.commit()

    def save(self, scenario):
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO scenarios (id, name, data) "
                "VALUES (?, ?, ?)",
                (scenario.id, scenario.name,
                 json.dumps(scenario.to_dict())))
            self._conn.commit()
        return scenario

    def get(self, scenario_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM scenarios WHERE id = ?",
                (scenario_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"unknown scenario: {scenario_id}")
        return Scenario.from_dict(migrate_document("scenario", json.loads(row[0])))

    def list(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM scenarios ORDER BY name").fetchall()
        return [Scenario.from_dict(migrate_document("scenario", json.loads(r[0]))) for r in rows]

    def delete(self, scenario_id):
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM scenarios WHERE id = ?", (scenario_id,))
            self._conn.commit()
            if cursor.rowcount == 0:
                raise NotFoundError(f"unknown scenario: {scenario_id}")

    def close(self):
        with self._lock:
            self._conn.close()


# --------------------------------------------------------------------------- #
# Generic document repositories (policies, user accounts) + schema versioning
# --------------------------------------------------------------------------- #
#: Current persisted-document schema version.  v1 scenario documents lacked
#: policy_id/policy_source/version; ``migrate_document`` upgrades them.
SCHEMA_VERSION = 2


def migrate_document(kind: str, data: dict) -> dict:
    """Upgrade a persisted document to ``SCHEMA_VERSION`` (idempotent)."""
    data = dict(data)
    version = int(data.get("schema_version", 1))
    if kind == "scenario" and version < 2:
        data.setdefault("policy_id", None)
        data.setdefault("policy_source", None)
        data.setdefault("version", 1)
    data["schema_version"] = SCHEMA_VERSION
    return data


class DocumentRepository(ABC):
    """CRUD repository for JSON documents in a named collection.

    Used for evacuation policies and user accounts, so every entity type
    gets the same create/read/update/delete contract as scenarios.
    """

    def __init__(self, collection: str):
        self.collection = collection

    @abstractmethod
    def save(self, doc_id: str, document: dict) -> dict:
        """Insert or replace a document; returns it."""

    @abstractmethod
    def get(self, doc_id: str) -> dict:
        """Return the document or raise ``NotFoundError``."""

    @abstractmethod
    def list(self) -> list:
        """All documents, ordered by id."""

    @abstractmethod
    def delete(self, doc_id: str) -> None:
        """Remove a document or raise ``NotFoundError``."""


class InMemoryDocumentRepository(DocumentRepository):
    def __init__(self, collection: str):
        super().__init__(collection)
        self._store = {}
        self._lock = threading.Lock()

    def save(self, doc_id, document):
        with self._lock:
            self._store[doc_id] = copy.deepcopy(document)
        return document

    def get(self, doc_id):
        with self._lock:
            doc = self._store.get(doc_id)
        if doc is None:
            raise NotFoundError(f"unknown {self.collection}: {doc_id}")
        return copy.deepcopy(doc)

    def list(self):
        with self._lock:
            return [copy.deepcopy(self._store[k])
                    for k in sorted(self._store)]

    def delete(self, doc_id):
        with self._lock:
            if doc_id not in self._store:
                raise NotFoundError(
                    f"unknown {self.collection}: {doc_id}")
            del self._store[doc_id]


class JsonDocumentRepository(DocumentRepository):
    """One JSON file per collection: {doc_id: document}."""

    def __init__(self, collection: str, path: str):
        super().__init__(collection)
        self.path = path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if not os.path.exists(path):
            self._write({})

    def _read(self):
        with open(self.path, encoding="utf-8") as fh:
            return json.load(fh)

    def _write(self, data):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
        os.replace(tmp, self.path)

    def save(self, doc_id, document):
        with self._lock:
            data = self._read()
            data[doc_id] = document
            self._write(data)
        return document

    def get(self, doc_id):
        with self._lock:
            data = self._read()
        if doc_id not in data:
            raise NotFoundError(f"unknown {self.collection}: {doc_id}")
        return data[doc_id]

    def list(self):
        with self._lock:
            data = self._read()
        return [data[k] for k in sorted(data)]

    def delete(self, doc_id):
        with self._lock:
            data = self._read()
            if doc_id not in data:
                raise NotFoundError(
                    f"unknown {self.collection}: {doc_id}")
            del data[doc_id]
            self._write(data)


class SqliteDocumentRepository(DocumentRepository):
    """SQLite table documents(collection, id, data) with composite PK."""

    def __init__(self, collection: str, path: str = ":memory:"):
        super().__init__(collection)
        self.path = path
        self._lock = threading.Lock()
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)),
                        exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS documents "
                "(collection TEXT, id TEXT, data TEXT, "
                "PRIMARY KEY (collection, id))")
            self._conn.commit()

    def save(self, doc_id, document):
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO documents VALUES (?, ?, ?)",
                (self.collection, doc_id, json.dumps(document)))
            self._conn.commit()
        return document

    def get(self, doc_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM documents "
                "WHERE collection = ? AND id = ?",
                (self.collection, doc_id)).fetchone()
        if row is None:
            raise NotFoundError(f"unknown {self.collection}: {doc_id}")
        return json.loads(row[0])

    def list(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM documents WHERE collection = ? "
                "ORDER BY id", (self.collection,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def delete(self, doc_id):
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM documents WHERE collection = ? AND id = ?",
                (self.collection, doc_id))
            self._conn.commit()
            if cursor.rowcount == 0:
                raise NotFoundError(
                    f"unknown {self.collection}: {doc_id}")

    def close(self):
        with self._lock:
            self._conn.close()
