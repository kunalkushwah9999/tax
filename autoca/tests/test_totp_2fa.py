"""Comprehensive RFC 6238 TOTP 2FA, replay-guard, backup-code, encryption-at-rest, and CSRF/RBAC tests."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.totp import (  # noqa: E402
    build_otpauth_uri,
    consume_backup_code,
    generate_backup_codes,
    generate_totp_secret,
    totp_code,
    verify_totp_code,
)


def _http(port: int, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = dict(headers or {})
    raw = json.dumps(body).encode("utf-8") if body is not None else b""
    if body is not None:
        hdrs.setdefault("Content-Type", "application/json")
    if method in ("POST", "PUT", "PATCH") and "X-Requested-With" not in hdrs and "skip_csrf" not in hdrs:
        hdrs["X-Requested-With"] = "AutoCA"
    hdrs.pop("skip_csrf", None)
    conn.request(method, path, body=raw if (raw or method in ("POST", "PUT", "PATCH")) else None, headers=hdrs)
    r = conn.getresponse()
    out = r.read()
    rh = {k.lower(): v for k, v in r.getheaders()}
    conn.close()
    return r.status, (json.loads(out.decode("utf-8")) if out else None), rh


class TestTotpUnit(unittest.TestCase):
    def test_rfc6238_replay_and_backup_codes(self) -> None:
        sec = generate_totp_secret()
        c = totp_code(sec, for_time=1_700_000_000)
        self.assertEqual(len(c), 6)
        self.assertTrue(c.isdigit())
        ok1, step1 = verify_totp_code(sec, c, last_step=0, for_time=1_700_000_000)
        self.assertTrue(ok1)
        # Same code inside same step MUST fail replay check!
        ok2, _ = verify_totp_code(sec, c, last_step=step1, for_time=1_700_000_000)
        self.assertFalse(ok2)
        uri = build_otpauth_uri(sec, "ca@example.invalid")
        self.assertTrue(uri.startswith("otpauth://totp/"))
        self.assertIn("issuer=ReduceTaxPe", uri)

        plain, hashed = generate_backup_codes(8)
        self.assertEqual((len(plain), len(hashed)), (8, 8))
        ok_b, rem = consume_backup_code(plain[0], hashed)
        self.assertTrue(ok_b)
        self.assertEqual(len(rem), 7)
        # Single-use: repeating consumed backup code MUST fail!
        ok_b2, _ = consume_backup_code(plain[0], rem)
        self.assertFalse(ok_b2)


class TestTotpHttpLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._td.name) / "totp.db")
        self.srv = create_server(host="127.0.0.1", port=0, db_path=self.db_path, pool_size=1, pbkdf2_iterations=1000, secure_cookies=False)
        self.port = self.srv.server_address[1]
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.th.start()
        self.email = "totp_ca@example.invalid"
        self.pwd = "Synthetic" + "TotpPass#99"
        _, _, h = _http(self.port, "POST", "/api/v2/auth/register", {
            "email": self.email, "password": self.pwd, "display_name": "TOTP Firm", "account_kind": "FIRM",
        }, {"X-Auth-Mode": "bearer"})
        self.tok = h["x-session-token"]
        self.ck = h["set-cookie"].split(";", 1)[0]

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.srv.registry.close()
        self.srv.store.close()
        self._td.cleanup()

    def test_full_2fa_setup_enable_encrypt_login_replay_backup_disable(self) -> None:
        auth = {"Authorization": f"Bearer {self.tok}"}
        # Unauthenticated blocked 401
        st, _, _ = _http(self.port, "GET", "/api/v2/auth/totp/status")
        self.assertEqual(st, 401)
        # Cookie mutation without CSRF blocked 403
        st, _, _ = _http(self.port, "POST", "/api/v2/auth/totp/setup", {}, {"Cookie": self.ck, "skip_csrf": "1"})
        self.assertEqual(st, 403)
        # Initially disabled
        st, d0, _ = _http(self.port, "GET", "/api/v2/auth/totp/status", headers=auth)
        self.assertEqual(st, 200)
        self.assertFalse(d0["enabled"])
        # Setup returns pending secret (encrypted in SQLite!)
        st, sup, _ = _http(self.port, "POST", "/api/v2/auth/totp/setup", {}, auth)
        self.assertEqual(st, 200)
        sec = sup["secret_b32"]
        with self.srv.store._lock:
            stored_enc = str(self.srv.store._conn.execute("SELECT totp_secret_enc FROM users WHERE email_lc = ?", (self.email,)).fetchone()[0])
        self.assertTrue(stored_enc.startswith("GCM1:"))
        self.assertNotIn(sec, stored_enc)

        # Wrong password refused 403; wrong code refused 401
        st, _, _ = _http(self.port, "POST", "/api/v2/auth/totp/enable", {"password": "Synth" + "Wrong#0001", "code": totp_code(sec)}, auth)
        self.assertEqual(st, 403)
        st, _, _ = _http(self.port, "POST", "/api/v2/auth/totp/enable", {"password": self.pwd, "code": "000000"}, auth)
        self.assertEqual(st, 401)

        # Enable succeeds -> returns 8 single-use backup codes
        st, en, _ = _http(self.port, "POST", "/api/v2/auth/totp/enable", {"password": self.pwd, "code": totp_code(sec)}, auth)
        self.assertEqual(st, 200)
        self.assertTrue(en["enabled"])
        bks = en["backup_codes"]
        self.assertEqual(len(bks), 8)
        # Cannot overwrite already-enabled 2FA secret via setup (409)
        st, _, _ = _http(self.port, "POST", "/api/v2/auth/totp/setup", {}, auth)
        self.assertEqual(st, 409)

        # Login without code -> 401 TOTP_REQUIRED
        st, d_req, _ = _http(self.port, "POST", "/api/v2/auth/login", {"email": self.email, "password": self.pwd}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 401)
        self.assertEqual(d_req["code"], "TOTP_REQUIRED")

        # Replaying the exact same step used during enable -> 401 INVALID_TOTP_CODE!
        st, d_rep, _ = _http(self.port, "POST", "/api/v2/auth/login", {"email": self.email, "password": self.pwd, "totp_code": totp_code(sec)}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 401)
        self.assertEqual(d_rep["code"], "INVALID_TOTP_CODE")

        # Single-use backup code login succeeds once, fails on repeat!
        st, _, _ = _http(self.port, "POST", "/api/v2/auth/login", {"email": self.email, "password": self.pwd, "totp_code": bks[0]}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 200)
        st, _, _ = _http(self.port, "POST", "/api/v2/auth/login", {"email": self.email, "password": self.pwd, "totp_code": bks[0]}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 401)
        st, d_st, _ = _http(self.port, "GET", "/api/v2/auth/totp/status", headers=auth)
        self.assertEqual(d_st["backup_codes_remaining"], 7)

        # Disable using second backup code succeeds, then login without code works again!
        st, dis, _ = _http(self.port, "POST", "/api/v2/auth/totp/disable", {"password": self.pwd, "code": bks[1]}, auth)
        self.assertEqual(st, 200)
        self.assertFalse(dis["enabled"])
        st, _, _ = _http(self.port, "POST", "/api/v2/auth/login", {"email": self.email, "password": self.pwd}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 200)

        # Audit hash chain stays completely valid and NEVER leaks secret or backup codes!
        st, aud, _ = _http(self.port, "GET", "/api/v2/audit/verify", headers=auth)
        self.assertEqual(st, 200)
        self.assertTrue(aud["ok"])
        with self.srv.store._lock:
            all_det = " ".join(str(r[0]) for r in self.srv.store._conn.execute("SELECT detail FROM audit_events").fetchall())
        self.assertNotIn(sec, all_det)
        for bc in bks:
            self.assertNotIn(bc, all_det)


if __name__ == "__main__":
    unittest.main()
