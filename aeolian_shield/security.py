"""Authentication, role-based authorisation and field encryption.

Security design (Software Engineering exam project, synthetic simulator):

* Passwords are never stored in plain text.  They are hashed with
  PBKDF2-HMAC-SHA256 (``hashlib.pbkdf2_hmac``) with a random per-password
  salt and a high iteration count, and verified in constant time.
* Sessions use a small signed-token format implemented here with
  HMAC-SHA256 from the standard library -- no external JWT dependency.
  A token is ``base64url(header).base64url(payload).base64url(signature)``
  where the signature is HMAC-SHA256 over ``header.payload``.  The payload
  carries ``sub``/``username``/``role``/``iat``/``exp``/``jti`` claims.
  It is JWT-*like* (same shape, HS256) but this module does not claim full
  JWT/JWS specification compliance.
* Authorisation is a role -> permission-set matrix (``ROLE_PERMISSIONS``)
  that extends the polymorphic ``User`` permissions in ``domain.py`` with
  an ``admin`` role, scenario/policy CRUD actions and ``view_weather``.
* Sensitive fields (the stored password hash) can be encrypted at rest in
  exported/persisted state through a ``FieldCipher``.  The production
  implementation is Fernet (AES-128-CBC + HMAC) from the ``cryptography``
  package; no cipher is hand-rolled here.  ``PassthroughCipher`` exists
  only so tests/dev runs without ``cryptography`` can exercise the
  export/import plumbing -- it is NOT encryption.

Demo accounts seeded by :meth:`AuthService.seed_demo_accounts` are for the
classroom demo only and must be changed/removed in any real deployment.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .errors import AeolianError, NotFoundError, ValidationError

__all__ = [
    "Account", "AuthService", "AuthenticationError", "AuthorizationError",
    "DEFAULT_ITERATIONS", "DEMO_ACCOUNTS", "FieldCipher",
    "FernetFieldCipher", "PassthroughCipher", "ROLE_PERMISSIONS",
    "ALL_ACTIONS", "TokenService", "hash_password", "has_permission",
    "require_permission", "verify_password",
]


class AuthenticationError(AeolianError):
    """Login failed, or a session token is invalid/expired."""


class AuthorizationError(AeolianError):
    """The authenticated role may not perform the requested action."""


# --------------------------------------------------------------------------- #
# Password hashing (PBKDF2-HMAC-SHA256)
# --------------------------------------------------------------------------- #
DEFAULT_ITERATIONS = 260_000  # >= 200k; OWASP-class work factor for PBKDF2
_SALT_BYTES = 16
_DERIVED_KEY_BYTES = 32
_HASH_ALGORITHM = "pbkdf2_sha256"


def hash_password(password: str, iterations: int = DEFAULT_ITERATIONS) -> str:
    """Hash ``password``; return ``pbkdf2_sha256$iterations$salt_b64$hash_b64``.

    A fresh ``os.urandom`` salt (>= 16 bytes) is generated per call, so two
    hashes of the same password never produce the same encoded string.
    """
    if not isinstance(password, str) or not password:
        raise ValidationError("password must be a non-empty string")
    if not isinstance(iterations, int) or isinstance(iterations, bool) \
            or iterations < 1:
        raise ValidationError("iterations must be a positive integer")
    salt = os.urandom(_SALT_BYTES)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                  iterations, dklen=_DERIVED_KEY_BYTES)
    return "$".join((
        _HASH_ALGORITHM, str(iterations),
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(derived).decode("ascii"),
    ))


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time check of ``password`` against an encoded hash.

    Any malformed stored value returns ``False`` rather than raising, so a
    corrupted record behaves exactly like a wrong password.
    """
    if not isinstance(password, str) or not isinstance(encoded, str):
        return False
    try:
        algorithm, iterations_s, salt_b64, hash_b64 = encoded.split("$")
        if algorithm != _HASH_ALGORITHM:
            return False
        iterations = int(iterations_s)
        if iterations < 1:
            return False
        salt = base64.b64decode(salt_b64, validate=True)
        expected = base64.b64decode(hash_b64, validate=True)
        if not salt or not expected:
            return False
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                    salt, iterations, dklen=len(expected))
    return hmac.compare_digest(candidate, expected)


# --------------------------------------------------------------------------- #
# Role-based access control
# --------------------------------------------------------------------------- #
ALL_ACTIONS = frozenset({
    "view", "create_scenario", "update_scenario", "delete_scenario",
    "validate", "run", "compare", "allocate", "issue_alert", "export",
    "archive", "create_policy", "update_policy", "delete_policy",
    "manage_users", "view_weather",
})

# Extends domain.py's User permission sets (planner/operator/shelter_manager/
# citizen keep every action they had there) with admin, update/delete and
# policy actions.  ``view_weather`` is read-only public-safety information,
# so every authenticated role may see it; operators/planners additionally
# use it to judge plume drift.  Policy *viewing* for operators is covered
# by the generic ``view`` action -- only planners/admins mutate policies.
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin": set(ALL_ACTIONS),
    "planner": {
        "view", "create_scenario", "update_scenario", "delete_scenario",
        "validate", "run", "compare", "allocate", "issue_alert", "export",
        "archive", "create_policy", "update_policy", "delete_policy",
        "view_weather",
    },
    "operator": {
        "view", "create_scenario", "update_scenario", "validate", "run",
        "compare", "issue_alert", "export", "view_weather",
    },
    "shelter_manager": {"view", "allocate", "export", "view_weather"},
    "citizen": {"view", "view_weather"},
}


def _normalise_role(role) -> str:
    return role.strip().lower() if isinstance(role, str) else ""


def has_permission(role: str, action: str) -> bool:
    """True iff ``role`` may perform ``action`` (unknown roles: False)."""
    if not isinstance(action, str):
        return False
    return action in ROLE_PERMISSIONS.get(_normalise_role(role), set())


def require_permission(role: str, action: str) -> None:
    """Raise :class:`AuthorizationError` unless ``role`` may do ``action``."""
    if not has_permission(role, action):
        raise AuthorizationError(
            f"role '{_normalise_role(role) or role}' may not perform "
            f"'{action}'")


# --------------------------------------------------------------------------- #
# Accounts
# --------------------------------------------------------------------------- #
def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Account:
    """A login account.  ``password_hash`` is a PBKDF2 encoded string."""

    id: str
    username: str
    role: str
    password_hash: str
    display_name: str = ""
    active: bool = True
    created_at: str = field(default_factory=_utc_now_iso)
    version: int = 1

    def __post_init__(self):
        self.username = self.username.strip() \
            if isinstance(self.username, str) else self.username
        self.role = _normalise_role(self.role)

    @property
    def permissions(self) -> set[str]:
        return set(ROLE_PERMISSIONS.get(self.role, set()))

    def can(self, action: str) -> bool:
        return has_permission(self.role, action)

    def to_dict(self, include_hash: bool = False) -> dict:
        """Public dict by default -- the hash is never leaked unless asked."""
        data = {
            "id": self.id, "username": self.username, "role": self.role,
            "display_name": self.display_name, "active": self.active,
            "created_at": self.created_at, "version": self.version,
            "permissions": sorted(self.permissions),
        }
        if include_hash:
            data["password_hash"] = self.password_hash
        return data

    @classmethod
    def from_dict(cls, d: dict) -> "Account":
        return cls(
            id=d["id"], username=d["username"], role=d["role"],
            password_hash=d.get("password_hash", ""),
            display_name=d.get("display_name", ""),
            active=bool(d.get("active", True)),
            created_at=d.get("created_at") or _utc_now_iso(),
            version=int(d.get("version", 1)),
        )


# --------------------------------------------------------------------------- #
# Signed session tokens (HMAC-SHA256, JWT-like, stdlib only)
# --------------------------------------------------------------------------- #
def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _coerce_epoch(now) -> float:
    """Accept None (wall clock), epoch seconds, or an aware/naive datetime."""
    if now is None:
        return time.time()
    if isinstance(now, datetime):
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return now.timestamp()
    return float(now)


class TokenService:
    """Issue/verify HMAC-SHA256 signed tokens: ``header.payload.signature``.

    Header: ``{"alg": "HS256", "typ": "JWT"}``.  Payload claims: ``sub``
    (account id), ``username``, ``role``, ``iat``, ``exp`` (epoch seconds)
    and ``jti`` (unique token id).  Each part is base64url without padding;
    the signature covers the ASCII ``header.payload`` string.
    """

    def __init__(self, secret, ttl_seconds: int = 3600):
        if isinstance(secret, str):
            secret = secret.encode("utf-8")
        if not isinstance(secret, (bytes, bytearray)) or not secret:
            raise ValidationError("token secret must be non-empty bytes/str")
        if ttl_seconds <= 0:
            raise ValidationError("ttl_seconds must be > 0")
        self._secret = bytes(secret)
        self.ttl_seconds = int(ttl_seconds)

    def _sign(self, signing_input: str) -> str:
        digest = hmac.new(self._secret, signing_input.encode("ascii"),
                          hashlib.sha256).digest()
        return _b64url_encode(digest)

    def issue(self, account, now=None) -> str:
        """Create a signed token for an :class:`Account` (or account dict)."""
        if isinstance(account, dict):
            sub, username, role = (account.get("id"), account.get("username"),
                                   account.get("role"))
        else:
            sub, username, role = account.id, account.username, account.role
        issued = int(_coerce_epoch(now))
        header = {"alg": "HS256", "typ": "JWT"}
        payload = {
            "sub": sub, "username": username, "role": role,
            "iat": issued, "exp": issued + self.ttl_seconds,
            "jti": uuid.uuid4().hex,
        }
        signing_input = ".".join((
            _b64url_encode(json.dumps(header, separators=(",", ":"),
                                      sort_keys=True).encode("utf-8")),
            _b64url_encode(json.dumps(payload, separators=(",", ":"),
                                      sort_keys=True).encode("utf-8")),
        ))
        return f"{signing_input}.{self._sign(signing_input)}"

    def verify(self, token: str, now=None) -> dict:
        """Return the claims, or raise :class:`AuthenticationError`.

        Rejects malformed tokens, wrong ``alg``, bad signatures (constant-
        time comparison) and expired tokens.
        """
        if not isinstance(token, str):
            raise AuthenticationError("invalid token")
        parts = token.split(".")
        if len(parts) != 3 or not all(parts):
            raise AuthenticationError("invalid token format")
        header_b64, payload_b64, signature = parts
        expected = self._sign(f"{header_b64}.{payload_b64}")
        if not hmac.compare_digest(signature, expected):
            raise AuthenticationError("invalid token signature")
        try:
            header = json.loads(_b64url_decode(header_b64))
            claims = json.loads(_b64url_decode(payload_b64))
        except (ValueError, TypeError) as exc:
            raise AuthenticationError("invalid token encoding") from exc
        if not isinstance(header, dict) or header.get("alg") != "HS256" \
                or not isinstance(claims, dict):
            raise AuthenticationError("invalid token header")
        for claim in ("sub", "username", "role", "iat", "exp", "jti"):
            if claim not in claims:
                raise AuthenticationError(f"token missing claim: {claim}")
        try:
            expires = float(claims["exp"])
        except (TypeError, ValueError) as exc:
            raise AuthenticationError("invalid token expiry") from exc
        if _coerce_epoch(now) >= expires:
            raise AuthenticationError("token expired")
        return claims


# --------------------------------------------------------------------------- #
# Field encryption at rest (Fernet via `cryptography`; never hand-rolled)
# --------------------------------------------------------------------------- #
class FieldCipher(ABC):
    """Encrypt/decrypt a single string field for storage at rest."""

    @abstractmethod
    def encrypt(self, plaintext: str) -> str:
        """Return a marked, self-describing ciphertext string."""

    @abstractmethod
    def decrypt(self, ciphertext: str) -> str:
        """Inverse of :meth:`encrypt`; raise on malformed input."""

    @abstractmethod
    def is_encrypted(self, value) -> bool:
        """True iff ``value`` looks like this cipher's output."""


class FernetFieldCipher(FieldCipher):
    """Fernet (AES-128-CBC + HMAC-SHA256) field encryption.

    Requires the ``cryptography`` package (declared in requirements /
    Docker / CI).  Constructing it without that package raises a clear
    :class:`RuntimeError` instead of silently storing plain text.
    Ciphertexts are prefixed ``fernet:`` so stored values are recognisable.
    """

    PREFIX = "fernet:"

    def __init__(self, key):
        try:
            from cryptography.fernet import Fernet
        except ImportError as exc:
            raise RuntimeError(
                "FernetFieldCipher requires the 'cryptography' package "
                "(pip install cryptography); refusing to store fields "
                "unencrypted") from exc
        if isinstance(key, str):
            key = key.encode("ascii")
        try:
            self._fernet = Fernet(key)
        except (ValueError, TypeError) as exc:
            raise ValidationError(
                "invalid Fernet key: expected 32 random bytes, "
                "urlsafe-base64-encoded") from exc

    @classmethod
    def generate_key(cls) -> str:
        """Return a new Fernet key (urlsafe-b64 of 32 random bytes).

        Works even when ``cryptography`` is not installed -- a Fernet key
        is exactly that encoding -- so a key can be provisioned into the
        environment before the package is available.
        """
        try:
            from cryptography.fernet import Fernet
            return Fernet.generate_key().decode("ascii")
        except ImportError:
            return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")

    @classmethod
    def from_env(cls, env_var: str = "AEOLIAN_ENCRYPTION_KEY"):
        """Cipher from ``$env_var``, or ``None`` when the variable is unset."""
        key = os.environ.get(env_var, "").strip()
        if not key:
            return None
        return cls(key)

    def encrypt(self, plaintext: str) -> str:
        token = self._fernet.encrypt(plaintext.encode("utf-8"))
        return self.PREFIX + token.decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        if not self.is_encrypted(ciphertext):
            raise ValidationError("value is not Fernet-encrypted")
        token = ciphertext[len(self.PREFIX):].encode("ascii")
        # cryptography raises InvalidToken on tampering/wrong key; let it
        # propagate so callers notice corrupted stored data.
        return self._fernet.decrypt(token).decode("utf-8")

    def is_encrypted(self, value) -> bool:
        return isinstance(value, str) and value.startswith(self.PREFIX)


class PassthroughCipher(FieldCipher):
    """DEV/TEST ONLY marker cipher -- this is NOT encryption.

    Values are stored readable, merely prefixed ``plain:``.  It exists so
    the export/import plumbing can be exercised where ``cryptography`` is
    unavailable.  Never use it to protect real data at rest.
    """

    PREFIX = "plain:"

    def encrypt(self, plaintext: str) -> str:
        return self.PREFIX + plaintext

    def decrypt(self, ciphertext: str) -> str:
        if not self.is_encrypted(ciphertext):
            raise ValidationError("value is not PassthroughCipher-marked")
        return ciphertext[len(self.PREFIX):]

    def is_encrypted(self, value) -> bool:
        # "Marked by this cipher" -- deliberately not a security claim.
        return isinstance(value, str) and value.startswith(self.PREFIX)


# --------------------------------------------------------------------------- #
# Account service
# --------------------------------------------------------------------------- #
_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
_MIN_PASSWORD_LENGTH = 8
_ENCRYPTED_PREFIX = "enc:v1:"

#: (username, demo password, role, display name) -- classroom demo only.
DEMO_ACCOUNTS = (
    ("admin", "admin-demo-pass", "admin", "Demo Administrator"),
    ("planner", "planner-demo-pass", "planner", "Demo Planner"),
    ("operator", "operator-demo-pass", "operator", "Demo Operator"),
    ("shelter", "shelter-demo-pass", "shelter_manager",
     "Demo Shelter Manager"),
    ("citizen", "citizen-demo-pass", "citizen", "Demo Citizen"),
)

#: Precomputed PBKDF2 hashes of the (public, documented) demo passwords,
#: so seeding five demo accounts does not pay five hashing rounds on every
#: process start.  Real accounts always get fresh random salts.
_DEMO_PASSWORD_HASHES = {
    "admin": "pbkdf2_sha256$260000$TTeeRWX4Aq2KZ3zv4EJfuw==$BZhnxre0us09NW0cfA0leVgzwghWtvHRFGXScar297w=",
    "planner": "pbkdf2_sha256$260000$hB+Jehl7GmIrLgU+5jBeuA==$P9VUC+PeSMDTZHlIcB7QUHFUlcfawuKZ5L+nHp6Mf0A=",
    "operator": "pbkdf2_sha256$260000$nog9Fl0OCGB64E20PMR1oQ==$NDOoMEQ1MF3b0XKY4zIh7t3SSt18x++jSxth6UWftUE=",
    "shelter": "pbkdf2_sha256$260000$xCDGCUiRIITE3FQjMZXgVQ==$B+jVtb3xHje4m3JgGq4KS8toq2DAGWjzE4pxkgZAnZM=",
    "citizen": "pbkdf2_sha256$260000$8x18GneZC4HVA0HRQzunNQ==$kIa8kqEvDfyJ0uk5UC9OoqFP3gUFmGOI5OABIDDWme4=",
}
#: Timing-equalisation dummy hash (of a random throwaway password).
_DUMMY_HASH = _DEMO_PASSWORD_HASHES["citizen"]


class AuthService:
    """In-memory account store with login, RBAC and encrypted export.

    ``token_service`` signs login tokens; if omitted, one is created with
    ``secret`` or, failing that, an ephemeral random secret (tokens then
    stop verifying after a restart -- fine for a demo, documented here).
    ``cipher`` (a :class:`FieldCipher`) encrypts the ``password_hash``
    field in :meth:`export_state` output.  ``iterations`` is the PBKDF2
    work factor for new hashes (tests pass a small value for speed).
    """

    def __init__(self, token_service: TokenService | None = None,
                 cipher: FieldCipher | None = None,
                 iterations: int = DEFAULT_ITERATIONS,
                 secret=None):
        if token_service is not None and secret is not None:
            raise ValidationError(
                "pass either token_service or secret, not both")
        self.token_service = token_service or TokenService(
            secret if secret is not None else os.urandom(32))
        self.cipher = cipher
        self.iterations = iterations
        self._by_id: dict[str, Account] = {}
        self._by_username: dict[str, Account] = {}
        # Verified against for unknown usernames so login timing does not
        # reveal whether an account exists.
        self._dummy_hash = _DUMMY_HASH

    # -- validation helpers ------------------------------------------------ #
    @staticmethod
    def _validate_username(username) -> str:
        if not isinstance(username, str) \
                or not _USERNAME_RE.match(username.strip()):
            raise ValidationError(
                "username must be 3-64 chars: letters, digits, '.', '_' "
                "or '-', starting with a letter or digit")
        return username.strip()

    @staticmethod
    def _validate_password(password) -> None:
        if not isinstance(password, str) \
                or len(password) < _MIN_PASSWORD_LENGTH:
            raise ValidationError(
                f"password must be at least {_MIN_PASSWORD_LENGTH} "
                "characters")

    @staticmethod
    def _validate_role(role) -> str:
        normalised = _normalise_role(role)
        if normalised not in ROLE_PERMISSIONS:
            raise ValidationError(
                f"unknown role: {role!r} (expected one of "
                f"{sorted(ROLE_PERMISSIONS)})")
        return normalised

    # -- CRUD -------------------------------------------------------------- #
    def create_account(self, username, password, role,
                       display_name: str = "") -> Account:
        username = self._validate_username(username)
        self._validate_password(password)
        role = self._validate_role(role)
        if username.lower() in self._by_username:
            raise ValidationError(f"username already exists: {username}")
        account_id = f"user-{uuid.uuid4().hex[:8]}"
        while account_id in self._by_id:
            account_id = f"user-{uuid.uuid4().hex[:8]}"
        account = Account(
            id=account_id, username=username, role=role,
            password_hash=hash_password(password, self.iterations),
            display_name=(display_name or "").strip() or username)
        self._by_id[account.id] = account
        self._by_username[username.lower()] = account
        return account

    def get_account(self, identifier: str) -> Account:
        """Look up by account id or by username (case-insensitive)."""
        if isinstance(identifier, str):
            account = self._by_id.get(identifier) or \
                self._by_username.get(identifier.strip().lower())
            if account is not None:
                return account
        raise NotFoundError(f"unknown account: {identifier}")

    def list_accounts(self) -> list[Account]:
        return sorted(self._by_id.values(),
                      key=lambda a: a.username.lower())

    def update_account(self, account_id, role=None, display_name=None,
                       active=None, password=None) -> Account:
        account = self.get_account(account_id)
        changed = False
        if role is not None:
            account.role = self._validate_role(role)
            changed = True
        if display_name is not None:
            account.display_name = str(display_name).strip() \
                or account.username
            changed = True
        if active is not None:
            account.active = bool(active)
            changed = True
        if password is not None:
            self._validate_password(password)
            account.password_hash = hash_password(password, self.iterations)
            changed = True
        if changed:
            account.version += 1
        return account

    def delete_account(self, account_id) -> Account:
        account = self.get_account(account_id)
        del self._by_id[account.id]
        del self._by_username[account.username.lower()]
        return account

    # -- authentication ---------------------------------------------------- #
    def authenticate(self, username, password) -> Account:
        """Return the account, or raise a generic AuthenticationError.

        Unknown username, wrong password and deactivated account all fail
        identically so the response does not enumerate accounts.
        """
        account = self._by_username.get(username.strip().lower()) \
            if isinstance(username, str) else None
        stored = account.password_hash if account else self._dummy_hash
        password_ok = verify_password(password, stored)
        if account is None or not password_ok or not account.active:
            raise AuthenticationError("invalid username or password")
        return account

    def login(self, username, password) -> dict:
        """Authenticate and return ``{token, account, expires_at}``.

        ``account`` is the public dict (no password hash); ``expires_at``
        is an ISO-8601 UTC timestamp matching the token's ``exp`` claim.
        """
        account = self.authenticate(username, password)
        token = self.token_service.issue(account)
        claims = self.token_service.verify(token)
        expires_at = datetime.fromtimestamp(
            claims["exp"], tz=timezone.utc).isoformat()
        return {"token": token, "account": account.to_dict(),
                "expires_at": expires_at}

    def seed_demo_accounts(self) -> list[Account]:
        """Create the documented demo users (idempotent).

        Existing usernames are left untouched (passwords are not reset);
        the five demo accounts are returned either way.  Demo passwords
        are listed in ``DEMO_ACCOUNTS`` -- change them outside the demo.
        """
        accounts = []
        for username, password, role, display_name in DEMO_ACCOUNTS:
            existing = self._by_username.get(username)
            if existing is not None:
                accounts.append(existing)
                continue
            account = Account(
                id=f"user-{uuid.uuid4().hex[:8]}", username=username,
                role=role,
                password_hash=_DEMO_PASSWORD_HASHES[username],
                display_name=display_name)
            self._by_id[account.id] = account
            self._by_username[username] = account
            accounts.append(account)
        return accounts

    # -- persistence ------------------------------------------------------- #
    def export_state(self) -> dict:
        """Serialise accounts for persistence.

        With a cipher configured, each ``password_hash`` is stored as
        ``enc:v1:<cipher output>``; without one, the PBKDF2 hash itself is
        stored (still never the plain-text password).
        """
        accounts = []
        for account in self.list_accounts():
            data = account.to_dict(include_hash=True)
            data.pop("permissions", None)  # derived from role, not stored
            if self.cipher is not None:
                data["password_hash"] = _ENCRYPTED_PREFIX + \
                    self.cipher.encrypt(account.password_hash)
            accounts.append(data)
        return {"version": 1, "encrypted": self.cipher is not None,
                "accounts": accounts}

    def import_state(self, data: dict) -> int:
        """Replace the account store from :meth:`export_state` output.

        The new store is built and validated first, so a bad payload
        leaves the current accounts untouched.  Returns the number of
        accounts imported.  Encrypted hashes require the same cipher.
        """
        if not isinstance(data, dict) \
                or not isinstance(data.get("accounts"), list):
            raise ValidationError("state must be a dict with an "
                                  "'accounts' list")
        by_id: dict[str, Account] = {}
        by_username: dict[str, Account] = {}
        for entry in data["accounts"]:
            if not isinstance(entry, dict):
                raise ValidationError("each account entry must be a dict")
            entry = dict(entry)
            stored_hash = entry.get("password_hash", "")
            entry["password_hash"] = self._decrypt_stored_hash(stored_hash)
            try:
                account = Account.from_dict(entry)
            except (KeyError, TypeError, ValueError) as exc:
                raise ValidationError(
                    f"malformed account entry in state: {exc}") from exc
            self._validate_username(account.username)
            self._validate_role(account.role)
            if not account.password_hash:
                raise ValidationError(
                    f"account {account.username} has no password hash")
            if account.id in by_id \
                    or account.username.lower() in by_username:
                raise ValidationError(
                    f"duplicate account in state: {account.username}")
            by_id[account.id] = account
            by_username[account.username.lower()] = account
        self._by_id, self._by_username = by_id, by_username
        return len(by_id)

    def _decrypt_stored_hash(self, stored) -> str:
        if not isinstance(stored, str):
            raise ValidationError("password_hash must be a string")
        if stored.startswith(_ENCRYPTED_PREFIX):
            if self.cipher is None:
                raise ValidationError(
                    "state contains encrypted password hashes but no "
                    "cipher is configured")
            return self.cipher.decrypt(stored[len(_ENCRYPTED_PREFIX):])
        if self.cipher is not None and self.cipher.is_encrypted(stored):
            return self.cipher.decrypt(stored)
        if stored.startswith((FernetFieldCipher.PREFIX,
                               PassthroughCipher.PREFIX)):
            raise ValidationError(
                "state contains cipher-marked password hashes but no "
                "matching cipher is configured")
        return stored
