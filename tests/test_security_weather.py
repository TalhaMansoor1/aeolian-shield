"""Unit tests: security (hashing, tokens, RBAC, ciphers) and weather.

No live network: the Open-Meteo fetch callable and the clock are faked.
PBKDF2 iterations are lowered via parameters so the suite stays fast.
"""
import base64
import os
import unittest
from unittest import mock

from aeolian_shield.errors import NotFoundError, ValidationError
from aeolian_shield.security import (
    ALL_ACTIONS, Account, AuthService, AuthenticationError,
    AuthorizationError, FernetFieldCipher, PassthroughCipher,
    ROLE_PERMISSIONS, TokenService, hash_password, has_permission,
    require_permission, verify_password)
from aeolian_shield.weather import (
    STROMBOLI, VULCANO, OpenMeteoAdapter, WeatherSnapshot,
    angular_difference, compass_for_bearing, plume_sector_hint)

FAST = 1_000  # PBKDF2 iterations for tests


def make_auth(**kwargs):
    kwargs.setdefault("iterations", FAST)
    kwargs.setdefault("secret", b"test-secret")
    return AuthService(**kwargs)


class FakeCipher:
    """Reversible test cipher (prefix + reversed text), not secure."""

    PREFIX = "fake:"

    def encrypt(self, plaintext):
        return self.PREFIX + plaintext[::-1]

    def decrypt(self, ciphertext):
        if not self.is_encrypted(ciphertext):
            raise ValueError("not fake-encrypted")
        return ciphertext[len(self.PREFIX):][::-1]

    def is_encrypted(self, value):
        return isinstance(value, str) and value.startswith(self.PREFIX)


class TestPasswordHashing(unittest.TestCase):
    def test_hash_format_and_verify(self):
        encoded = hash_password("correct horse", iterations=FAST)
        algorithm, iterations, salt_b64, hash_b64 = encoded.split("$")
        self.assertEqual(algorithm, "pbkdf2_sha256")
        self.assertEqual(int(iterations), FAST)
        self.assertGreaterEqual(len(base64.b64decode(salt_b64)), 16)
        self.assertTrue(base64.b64decode(hash_b64))
        self.assertTrue(verify_password("correct horse", encoded))
        self.assertFalse(verify_password("wrong horse", encoded))

    def test_default_iterations_at_least_200k(self):
        encoded = hash_password("correct horse")
        self.assertGreaterEqual(int(encoded.split("$")[1]), 200_000)

    def test_salt_uniqueness(self):
        first = hash_password("same-password", iterations=FAST)
        second = hash_password("same-password", iterations=FAST)
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("same-password", first))
        self.assertTrue(verify_password("same-password", second))

    def test_malformed_encoded_returns_false(self):
        for bad in ("", "garbage", "pbkdf2_sha256$abc$x$y",
                    "bcrypt$1000$c2FsdA==$aGFzaA==",
                    "pbkdf2_sha256$0$c2FsdA==$aGFzaA==",
                    "pbkdf2_sha256$1000$!!not-b64!!$aGFzaA==",
                    None, 42):
            self.assertFalse(verify_password("whatever", bad), bad)
        self.assertFalse(verify_password(None, "pbkdf2_sha256$1$QQ==$QQ=="))

    def test_hash_password_validation(self):
        with self.assertRaises(ValidationError):
            hash_password("", iterations=FAST)
        with self.assertRaises(ValidationError):
            hash_password("long-enough", iterations=0)


class TestRbac(unittest.TestCase):
    def test_admin_has_everything_including_manage_users(self):
        self.assertEqual(ROLE_PERMISSIONS["admin"], set(ALL_ACTIONS))
        for action in ALL_ACTIONS:
            self.assertTrue(has_permission("admin", action), action)

    def test_planner_matrix(self):
        for action in ("view", "create_scenario", "update_scenario",
                       "delete_scenario", "validate", "run", "compare",
                       "allocate", "issue_alert", "export", "archive",
                       "create_policy", "update_policy", "delete_policy",
                       "view_weather"):
            self.assertTrue(has_permission("planner", action), action)
        self.assertFalse(has_permission("planner", "manage_users"))

    def test_operator_matrix(self):
        for action in ("view", "create_scenario", "update_scenario",
                       "validate", "run", "compare", "issue_alert",
                       "export", "view_weather"):
            self.assertTrue(has_permission("operator", action), action)
        for action in ("delete_scenario", "allocate", "archive",
                       "create_policy", "update_policy", "delete_policy",
                       "manage_users"):
            self.assertFalse(has_permission("operator", action), action)

    def test_shelter_manager_and_citizen_matrix(self):
        self.assertTrue(has_permission("shelter_manager", "allocate"))
        self.assertTrue(has_permission("shelter_manager", "export"))
        self.assertFalse(has_permission("shelter_manager", "run"))
        self.assertFalse(has_permission("shelter_manager", "issue_alert"))
        self.assertTrue(has_permission("citizen", "view"))
        self.assertTrue(has_permission("citizen", "view_weather"))
        for action in ("create_scenario", "run", "allocate", "export",
                       "issue_alert", "manage_users"):
            self.assertFalse(has_permission("citizen", action), action)

    def test_domain_permissions_preserved(self):
        # Every action domain.py granted a role is still granted here.
        from aeolian_shield.domain import USER_TYPES
        for role, klass in USER_TYPES.items():
            for action in klass().permissions:
                self.assertTrue(has_permission(role, action),
                                f"{role}/{action}")

    def test_unknown_role_and_require_permission(self):
        self.assertFalse(has_permission("superuser", "view"))
        self.assertFalse(has_permission(None, "view"))
        require_permission("planner", "run")  # does not raise
        with self.assertRaises(AuthorizationError):
            require_permission("citizen", "run")
        with self.assertRaises(AuthorizationError):
            require_permission("nobody", "view")


class TestAccountDict(unittest.TestCase):
    def test_to_dict_never_leaks_hash_by_default(self):
        account = Account("user-1", "talha", "planner", "pbkdf2_sha256$...")
        public = account.to_dict()
        self.assertNotIn("password_hash", public)
        self.assertIn("run", public["permissions"])
        self.assertEqual(account.to_dict(include_hash=True)
                         ["password_hash"], "pbkdf2_sha256$...")

    def test_from_dict_round_trip(self):
        account = Account("user-1", "talha", "Planner", "hash",
                          display_name="Talha", active=False,
                          created_at="2026-12-28T00:00:00+00:00", version=3)
        restored = Account.from_dict(account.to_dict(include_hash=True))
        self.assertEqual(restored, account)
        self.assertEqual(restored.role, "planner")


class TestTokenService(unittest.TestCase):
    def setUp(self):
        self.tokens = TokenService("unit-test-secret", ttl_seconds=3600)
        self.account = Account("user-9", "planner1", "planner", "hash")

    def test_issue_and_verify_claims(self):
        token = self.tokens.issue(self.account, now=1_000_000)
        self.assertEqual(len(token.split(".")), 3)
        claims = self.tokens.verify(token, now=1_000_100)
        self.assertEqual(claims["sub"], "user-9")
        self.assertEqual(claims["username"], "planner1")
        self.assertEqual(claims["role"], "planner")
        self.assertEqual(claims["iat"], 1_000_000)
        self.assertEqual(claims["exp"], 1_000_000 + 3600)
        self.assertTrue(claims["jti"])

    def test_unique_jti_per_token(self):
        first = self.tokens.verify(self.tokens.issue(self.account, now=0),
                                   now=0)
        second = self.tokens.verify(self.tokens.issue(self.account, now=0),
                                    now=0)
        self.assertNotEqual(first["jti"], second["jti"])

    def test_tampered_payload_rejected(self):
        header, payload, signature = \
            self.tokens.issue(self.account, now=0).split(".")
        forged_payload = ("A" if payload[0] != "A" else "B") + payload[1:]
        with self.assertRaises(AuthenticationError):
            self.tokens.verify(f"{header}.{forged_payload}.{signature}",
                               now=0)

    def test_tampered_signature_and_wrong_secret_rejected(self):
        token = self.tokens.issue(self.account, now=0)
        header, payload, signature = token.split(".")
        bad_sig = ("A" if signature[0] != "A" else "B") + signature[1:]
        with self.assertRaises(AuthenticationError):
            self.tokens.verify(f"{header}.{payload}.{bad_sig}", now=0)
        with self.assertRaises(AuthenticationError):
            TokenService("other-secret").verify(token, now=0)

    def test_expired_and_malformed_rejected(self):
        token = self.tokens.issue(self.account, now=0)
        with self.assertRaises(AuthenticationError):
            self.tokens.verify(token, now=3600)  # exp reached
        for bad in ("", "onlyonepart", "a.b", "a.b.c.d", "..", None):
            with self.assertRaises(AuthenticationError, msg=repr(bad)):
                self.tokens.verify(bad, now=0)

    def test_empty_secret_rejected(self):
        with self.assertRaises(ValidationError):
            TokenService("")


class TestAuthService(unittest.TestCase):
    def setUp(self):
        self.auth = make_auth()

    def test_create_and_get_account(self):
        account = self.auth.create_account("planner1", "planner-pass",
                                           "planner", "Planner One")
        self.assertTrue(account.id.startswith("user-"))
        self.assertTrue(verify_password("planner-pass",
                                        account.password_hash))
        self.assertIs(self.auth.get_account(account.id), account)
        self.assertIs(self.auth.get_account("PLANNER1"), account)
        self.assertEqual(self.auth.list_accounts(), [account])
        with self.assertRaises(NotFoundError):
            self.auth.get_account("ghost")

    def test_create_validation(self):
        with self.assertRaises(ValidationError):  # weak password
            self.auth.create_account("user1", "short", "citizen")
        with self.assertRaises(ValidationError):  # unknown role
            self.auth.create_account("user1", "long-enough", "superuser")
        with self.assertRaises(ValidationError):  # bad username
            self.auth.create_account("x", "long-enough", "citizen")
        with self.assertRaises(ValidationError):  # spaces in username
            self.auth.create_account("bad name", "long-enough", "citizen")

    def test_duplicate_username_rejected_case_insensitive(self):
        self.auth.create_account("operator1", "operator-pass", "operator")
        with self.assertRaises(ValidationError):
            self.auth.create_account("OPERATOR1", "operator-pass",
                                     "operator")

    def test_update_and_delete_account(self):
        account = self.auth.create_account("shelter1", "shelter-pass",
                                           "shelter_manager")
        updated = self.auth.update_account(
            account.id, role="operator", display_name="Now Operator",
            password="new-password")
        self.assertEqual(updated.role, "operator")
        self.assertEqual(updated.display_name, "Now Operator")
        self.assertEqual(updated.version, account.version)
        self.assertGreater(updated.version, 1)
        self.auth.authenticate("shelter1", "new-password")
        with self.assertRaises(ValidationError):
            self.auth.update_account(account.id, password="short")
        with self.assertRaises(ValidationError):
            self.auth.update_account(account.id, role="superuser")
        removed = self.auth.delete_account(account.id)
        self.assertEqual(removed.username, "shelter1")
        with self.assertRaises(NotFoundError):
            self.auth.get_account(account.id)

    def test_login_success(self):
        self.auth.create_account("planner1", "planner-pass", "planner")
        result = self.auth.login("planner1", "planner-pass")
        self.assertIn("token", result)
        self.assertEqual(result["account"]["username"], "planner1")
        self.assertNotIn("password_hash", result["account"])
        self.assertIn("T", result["expires_at"])  # ISO timestamp
        claims = self.auth.token_service.verify(result["token"])
        self.assertEqual(claims["role"], "planner")

    def test_login_failures_are_generic(self):
        self.auth.create_account("planner1", "planner-pass", "planner")
        for username, password in (("planner1", "wrong-pass"),
                                   ("ghost", "planner-pass")):
            with self.assertRaises(AuthenticationError) as ctx:
                self.auth.login(username, password)
            self.assertEqual(str(ctx.exception),
                             "invalid username or password")

    def test_inactive_account_cannot_login(self):
        account = self.auth.create_account("citizen1", "citizen-pass",
                                           "citizen")
        self.auth.update_account(account.id, active=False)
        with self.assertRaises(AuthenticationError):
            self.auth.login("citizen1", "citizen-pass")

    def test_seed_demo_accounts_idempotent(self):
        seeded = self.auth.seed_demo_accounts()
        self.assertEqual([a.username for a in seeded],
                         ["admin", "planner", "operator", "shelter",
                          "citizen"])
        self.assertEqual([a.role for a in seeded],
                         ["admin", "planner", "operator", "shelter_manager",
                          "citizen"])
        for username in ("admin", "planner", "operator", "shelter",
                         "citizen"):
            result = self.auth.login(username, f"{username}-demo-pass")
            self.assertEqual(result["account"]["username"], username)
        again = self.auth.seed_demo_accounts()  # no duplicates, no reset
        self.assertEqual([a.id for a in again], [a.id for a in seeded])
        self.assertEqual(len(self.auth.list_accounts()), 5)


class TestExportImport(unittest.TestCase):
    def test_round_trip_without_cipher(self):
        auth = make_auth()
        auth.create_account("planner1", "planner-pass", "planner")
        state = auth.export_state()
        self.assertFalse(state["encrypted"])
        self.assertNotIn("planner-pass", str(state))  # hash, not password
        restored = make_auth()
        self.assertEqual(restored.import_state(state), 1)
        restored.login("planner1", "planner-pass")

    def test_round_trip_with_passthrough_cipher(self):
        auth = make_auth(cipher=PassthroughCipher())
        account = auth.create_account("planner1", "planner-pass", "planner")
        state = auth.export_state()
        self.assertTrue(state["encrypted"])
        stored = state["accounts"][0]["password_hash"]
        self.assertTrue(stored.startswith("enc:v1:plain:"))
        self.assertNotIn("planner-pass", str(state))
        # Passthrough is NOT encryption: the hash remains readable, which
        # is exactly why it is dev/test only.
        self.assertIn(account.password_hash, stored)
        restored = make_auth(cipher=PassthroughCipher())
        restored.import_state(state)
        restored.login("planner1", "planner-pass")

    def test_fake_cipher_hides_hash_in_exported_state(self):
        auth = make_auth(cipher=FakeCipher())
        account = auth.create_account("planner1", "planner-pass", "planner")
        state = auth.export_state()
        stored = state["accounts"][0]["password_hash"]
        self.assertTrue(stored.startswith("enc:v1:fake:"))
        self.assertNotIn(account.password_hash, str(state))
        self.assertNotIn("planner-pass", str(state))
        restored = make_auth(cipher=FakeCipher())
        restored.import_state(state)
        restored.login("planner1", "planner-pass")

    def test_encrypted_state_requires_cipher_on_import(self):
        auth = make_auth(cipher=FakeCipher())
        auth.create_account("planner1", "planner-pass", "planner")
        with self.assertRaises(ValidationError):
            make_auth().import_state(auth.export_state())

    def test_import_replaces_atomically_and_validates(self):
        auth = make_auth()
        auth.create_account("keeper", "keeper-pass", "citizen")
        with self.assertRaises(ValidationError):
            auth.import_state({"accounts": [{"id": "x"}]})
        auth.login("keeper", "keeper-pass")  # untouched by failed import
        with self.assertRaises(ValidationError):
            auth.import_state({"nope": []})


class TestCiphers(unittest.TestCase):
    def test_passthrough_marks_and_round_trips(self):
        cipher = PassthroughCipher()
        marked = cipher.encrypt("secret-hash")
        self.assertEqual(marked, "plain:secret-hash")
        self.assertTrue(cipher.is_encrypted(marked))
        self.assertFalse(cipher.is_encrypted("secret-hash"))
        self.assertEqual(cipher.decrypt(marked), "secret-hash")
        with self.assertRaises(ValidationError):
            cipher.decrypt("unmarked")

    def test_fernet_generate_key_format(self):
        key = FernetFieldCipher.generate_key()
        self.assertEqual(len(base64.urlsafe_b64decode(key)), 32)

    def test_fernet_from_env_unset_returns_none(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(FernetFieldCipher.from_env())

    def test_fernet_behaviour_depends_on_cryptography(self):
        try:
            import cryptography  # noqa: F401
        except ImportError:
            with self.assertRaises(RuntimeError):
                FernetFieldCipher(FernetFieldCipher.generate_key())
            with mock.patch.dict(
                    os.environ,
                    {"AEOLIAN_ENCRYPTION_KEY":
                     FernetFieldCipher.generate_key()}):
                with self.assertRaises(RuntimeError):
                    FernetFieldCipher.from_env()
        else:
            cipher = FernetFieldCipher(FernetFieldCipher.generate_key())
            encrypted = cipher.encrypt("secret-hash")
            self.assertTrue(encrypted.startswith("fernet:"))
            self.assertNotIn("secret-hash", encrypted)
            self.assertTrue(cipher.is_encrypted(encrypted))
            self.assertEqual(cipher.decrypt(encrypted), "secret-hash")
            with mock.patch.dict(
                    os.environ,
                    {"AEOLIAN_ENCRYPTION_KEY":
                     FernetFieldCipher.generate_key()}):
                self.assertIsInstance(FernetFieldCipher.from_env(),
                                      FernetFieldCipher)


# --------------------------------------------------------------------------- #
# Weather
# --------------------------------------------------------------------------- #
GOOD_PAYLOAD = {
    "latitude": 38.789, "longitude": 15.213,
    "current": {"time": "2026-12-28T12:00", "temperature_2m": 14.5,
                "weather_code": 2, "wind_speed_10m": 22.0,
                "wind_direction_10m": 270},
}


class FakeClock:
    def __init__(self, now=1_700_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class TestWeatherAdapter(unittest.TestCase):
    def test_success_parse_and_url(self):
        calls = []

        def fetch(url, timeout):
            calls.append((url, timeout))
            return GOOD_PAYLOAD

        adapter = OpenMeteoAdapter(fetch=fetch, clock=FakeClock())
        snapshot = adapter.get_weather(*STROMBOLI)
        self.assertEqual(snapshot.source, "open-meteo")
        self.assertEqual(snapshot.wind_speed_kmh, 22.0)
        self.assertEqual(snapshot.wind_direction_deg, 270.0)
        self.assertEqual(snapshot.temperature_c, 14.5)
        self.assertEqual(snapshot.weather_code, 2)
        self.assertEqual(snapshot.observed_at, "2026-12-28T12:00")
        url, timeout = calls[0]
        self.assertIn("https://api.open-meteo.com/v1/forecast?", url)
        self.assertIn("latitude=38.789", url)
        self.assertIn("longitude=15.213", url)
        self.assertIn("current=temperature_2m,weather_code,"
                      "wind_speed_10m,wind_direction_10m", url)
        self.assertEqual(timeout, 5.0)

    def test_cache_hit_within_ttl_then_refetch(self):
        clock = FakeClock()
        calls = []

        def fetch(url, timeout):
            calls.append(url)
            return GOOD_PAYLOAD

        adapter = OpenMeteoAdapter(fetch=fetch, cache_ttl_seconds=900,
                                   clock=clock)
        first = adapter.get_weather(*VULCANO)
        clock.now += 899
        cached = adapter.get_weather(*VULCANO)
        self.assertEqual(cached.source, "cache")
        self.assertEqual(cached.wind_speed_kmh, first.wind_speed_kmh)
        self.assertEqual(len(calls), 1)
        clock.now += 2  # now past the TTL
        refreshed = adapter.get_weather(*VULCANO)
        self.assertEqual(refreshed.source, "open-meteo")
        self.assertEqual(len(calls), 2)

    def test_fallback_on_fetch_exception(self):
        def fetch(url, timeout):
            raise OSError("network unreachable")

        snapshot = OpenMeteoAdapter(fetch=fetch, clock=FakeClock()) \
            .get_weather(*STROMBOLI)
        self.assertEqual(snapshot.source, "synthetic-fallback")
        self.assertGreater(snapshot.wind_speed_kmh, 0)

    def test_fallback_on_bad_payloads(self):
        bad_payloads = (
            None, [], {}, {"current": None}, {"current": {}},
            {"current": {"temperature_2m": "hot", "weather_code": 1,
                         "wind_speed_10m": 10, "wind_direction_10m": 90}},
            {"current": {"temperature_2m": 10, "weather_code": 1,
                         "wind_speed_10m": -3, "wind_direction_10m": 90}},
        )
        for payload in bad_payloads:
            adapter = OpenMeteoAdapter(fetch=lambda u, t, p=payload: p,
                                       clock=FakeClock())
            snapshot = adapter.get_weather(*STROMBOLI)
            self.assertEqual(snapshot.source, "synthetic-fallback", payload)

    def test_allow_network_false_skips_fetch(self):
        def fetch(url, timeout):
            raise AssertionError("fetch must not be called offline")

        snapshot = OpenMeteoAdapter(fetch=fetch, clock=FakeClock()) \
            .get_weather(*STROMBOLI, allow_network=False)
        self.assertEqual(snapshot.source, "synthetic-fallback")

    def test_fallback_is_deterministic_per_coordinates(self):
        def boom(url, timeout):
            raise OSError("down")

        first = OpenMeteoAdapter(fetch=boom, clock=FakeClock()) \
            .get_weather(*STROMBOLI)
        second = OpenMeteoAdapter(fetch=boom, clock=FakeClock()) \
            .get_weather(*STROMBOLI)
        self.assertEqual(
            (first.wind_speed_kmh, first.wind_direction_deg,
             first.temperature_c, first.weather_code),
            (second.wind_speed_kmh, second.wind_direction_deg,
             second.temperature_c, second.weather_code))
        self.assertTrue(5.0 <= first.wind_speed_kmh <= 35.0)
        self.assertTrue(0.0 <= first.wind_direction_deg < 360.0)

    def test_invalid_coordinates_raise(self):
        adapter = OpenMeteoAdapter(fetch=lambda u, t: GOOD_PAYLOAD)
        with self.assertRaises(ValidationError):
            adapter.get_weather(91.0, 15.0)
        with self.assertRaises(ValidationError):
            adapter.get_weather(38.0, 181.0)


class TestPlumeDrift(unittest.TestCase):
    def snapshot(self, wind_from, speed=20.0):
        return WeatherSnapshot(38.789, 15.213, speed, wind_from, 15.0, 1,
                               observed_at="2026-12-28T12:00",
                               source="open-meteo", fetched_at=0.0)

    def test_wind_from_west_drifts_east(self):
        drift = self.snapshot(270).plume_drift()
        self.assertEqual(drift["bearing_deg"], 90.0)
        self.assertEqual(drift["compass"], "E")
        self.assertEqual(drift["speed_kmh"], 20.0)
        self.assertIn("E", drift["description"])

    def test_wind_from_northwest_drifts_southeast(self):
        snapshot = self.snapshot(315)
        self.assertEqual(snapshot.wind_to_deg, 135.0)
        self.assertEqual(snapshot.plume_drift()["compass"], "SE")

    def test_wind_from_north_drifts_south_and_calm(self):
        self.assertEqual(self.snapshot(0).plume_drift()["compass"], "S")
        calm = self.snapshot(0, speed=0).plume_drift()
        self.assertIn("Calm", calm["description"])

    def test_compass_and_angular_difference(self):
        self.assertEqual(compass_for_bearing(0), "N")
        self.assertEqual(compass_for_bearing(44), "NE")
        self.assertEqual(compass_for_bearing(359), "N")
        self.assertEqual(compass_for_bearing(180), "S")
        self.assertEqual(angular_difference(350, 10), 20.0)
        self.assertEqual(angular_difference(0, 180), 180.0)

    def test_sector_hint_flags_downwind_zones(self):
        # Wind from west -> plume drifts east (90 deg).
        zones = {"east-town": 90, "northeast": 45, "southeast": 135,
                 "north": 0, "west-town": 270}
        self.assertEqual(plume_sector_hint(self.snapshot(270), zones),
                         ["east-town", "northeast", "southeast"])

    def test_sector_hint_wraps_across_north(self):
        # Wind from south (180) -> drift north (0/360).
        zones = {"north": 0, "northwest": 320, "northeast": 40,
                 "east": 90, "south": 180}
        flagged = OpenMeteoAdapter.plume_sector_hint(
            self.snapshot(180), zones)
        self.assertEqual(flagged, ["north", "northwest", "northeast"])

    def test_snapshot_to_dict(self):
        data = self.snapshot(270).to_dict()
        self.assertEqual(data["wind_to_deg"], 90.0)
        self.assertEqual(data["plume_drift"]["compass"], "E")
        self.assertEqual(data["source"], "open-meteo")
        restored = WeatherSnapshot.from_dict(data)
        self.assertEqual(restored.wind_direction_deg, 270.0)


if __name__ == "__main__":
    unittest.main()
