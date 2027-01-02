"""Phase 4 P1 security regression tests (Bugs 9, 10, 11, 12).

Covers:
- Bug 9:  AUTOCA_TRUST_PROXY_IP=true in prod templates; env_check.py fails when off/missing.
- Bug 10: PBKDF2-SHA256 raised to 600,000 iterations + transparent rehash on login.
- Bug 11: AES-256-GCM (GCM1:) via cryptography library replaces HMAC-keystream (ETM1:),
          while still decrypting legacy ETM1: data; Dockerfile installs cryptography.
- Bug 12: Password reset & email verification (single-use, expiring, SHA-256 hashed tokens,
          zero account enumeration, session revocation on password reset).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import importlib.util
import json
from pathlib import Path
import secrets
import sys
import threading
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import (  # noqa: E402
    AutoCAStoreV3,
    _etm_decrypt,
    _etm_encrypt,
    hash_password,
    verify_password,
)

_EC_SPEC = importlib.util.spec_from_file_location("env_check_p4", REPO_ROOT / "autoca" / "deploy" / "env_check.py")
assert _EC_SPEC is not None and _EC_SPEC.loader is not None
_EC = importlib.util.module_from_spec(_EC_SPEC)
_EC_SPEC.loader.exec_module(_EC)


def _legacy_etm1_encrypt(key: bytes, plaintext: bytes, aad: bytes) -> str:
    """Produce a legacy ETM1: blob solely to verify backward-compatibility decrypt."""
    enc_key = hmac.new(key, b"autoca-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(key, b"autoca-mac-v1", hashlib.sha256).digest()
    nonce = secrets.token_bytes(16)
    ct = bytearray(len(plaintext))
    counter = 0
    pos = 0
    while pos < len(plaintext):
        ks = hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        take = min(32, len(plaintext) - pos)
        for i in range(take):
            ct[pos + i] = plaintext[pos + i] ^ ks[i]
        pos += take
        counter += 1
    ct_b = bytes(ct)
    tag = hmac.new(mac_key, b"ETM1" + nonce + aad + ct_b, hashlib.sha256).digest()
    return "ETM1:" + base64.b64encode(nonce + tag + ct_b).decode("ascii")


def _http_json(port: int, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        hdrs = {"Accept": "application/json", "X-Requested-With": "AutoCA"}
        if headers:
            hdrs.update(headers)
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json; charset=utf-8"
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        return resp.status, data, {k.lower(): v for k, v in resp.getheaders()}
    finally:
        conn.close()


class TestPhase4Security(unittest.TestCase):
    # --- Bug 9: AUTOCA_TRUST_PROXY_IP enabled in prod templates + env_check ---
    def test_bug9_trust_proxy_ip_in_prod_templates_and_env_check(self) -> None:
        env_ex = (REPO_ROOT / "autoca" / "deploy" / ".env.example").read_text(encoding="utf-8")
        svc_ex = (REPO_ROOT / "autoca" / "deploy" / "autoca.service.example").read_text(encoding="utf-8")
        parsed = _EC.parse_env_text(env_ex)
        self.assertEqual(parsed.get("AUTOCA_TRUST_PROXY_IP"), "true")
        self.assertIn("AUTOCA_TRUST_PROXY_IP=true", svc_ex)

        base = {
            "AUTOCA_HOST": "127.0.0.1",
            "AUTOCA_PORT": "8795",
            "AUTOCA_WORKERS": "4",
            "AUTOCA_ALLOWED_HOSTS": "app.example.org",
            "AUTOCA_KEK_HEX": "0123456789abcdef" * 4,
            "AUTOCA_TRUST_PROXY_IP": "false",
        }
        issues_off = _EC.validate_env(base)
        self.assertTrue(any("AUTOCA_TRUST_PROXY_IP" in x for x in issues_off), issues_off)
        del base["AUTOCA_TRUST_PROXY_IP"]
        issues_missing = _EC.validate_env(base)
        self.assertTrue(any("AUTOCA_TRUST_PROXY_IP" in x for x in issues_missing), issues_missing)

    # --- Bug 10: PBKDF2 600,000 + rehash on login ---
    def test_bug10_pbkdf2_600k_default_and_rehash_on_login(self) -> None:
        from autoca.backend import store_v3
        self.assertEqual(getattr(store_v3, "DEFAULT_PBKDF2_ITERATIONS", None), 600_000)

        pw_h = hash_password("SyntheticPhase4#Pass1")
        self.assertTrue(pw_h.startswith("pbkdf2_sha256$600000$"), pw_h[:40])
        self.assertTrue(verify_password("SyntheticPhase4#Pass1", pw_h))

        # Test transparent rehash from legacy 210,000 -> 600,000 on login (and NOT on wrong password)
        st = AutoCAStoreV3(":memory:", pbkdf2_iterations=600_000)
        try:
            reg = st.register("rehash@example.invalid", "SyntheticOld#Pass99", "Rehash User")
            uid = reg["user"]["id"]
            old_210k = hash_password("SyntheticOld#Pass99", iterations=210_000)
            with st._lock:
                st._conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (old_210k, uid))

            # Wrong password must NOT rehash
            with self.assertRaises(Exception):
                st.login("rehash@example.invalid", "WrongPassphrase#0000")
            with st._lock:
                h_after_fail = str(st._conn.execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()[0])
            self.assertTrue(h_after_fail.startswith("pbkdf2_sha256$210000$"))

            # Successful login MUST transparently rehash to 600,000
            st.login("rehash@example.invalid", "SyntheticOld#Pass99")
            with st._lock:
                h_after_ok = str(st._conn.execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()[0])
            self.assertTrue(h_after_ok.startswith("pbkdf2_sha256$600000$"), h_after_ok[:40])
            self.assertTrue(verify_password("SyntheticOld#Pass99", h_after_ok))
        finally:
            st.close()

    # --- Bug 11: AES-256-GCM (GCM1:) with backward-compat ETM1: decrypt ---
    def test_bug11_aes_256_gcm_and_legacy_etm1_compat(self) -> None:
        key = secrets.token_bytes(32)
        pt = b'{"salary":"1800000.00","note":"synthetic"}'
        aad = b"ten_alpha:ac_1"

        tok = _etm_encrypt(key, pt, aad)
        self.assertTrue(tok.startswith("GCM1:"), tok[:16])
        self.assertEqual(_etm_decrypt(key, tok, aad), pt)

        # Wrong AAD or tampered byte MUST fail closed
        with self.assertRaises(ValueError):
            _etm_decrypt(key, tok, b"ten_beta:ac_1")
        raw = bytearray(base64.b64decode(tok[5:].encode("ascii")))
        raw[-1] ^= 0x01
        with self.assertRaises(ValueError):
            _etm_decrypt(key, "GCM1:" + base64.b64encode(bytes(raw)).decode("ascii"), aad)

        # Legacy ETM1: ciphertext MUST still decrypt cleanly
        legacy = _legacy_etm1_encrypt(key, pt, aad)
        self.assertTrue(legacy.startswith("ETM1:"))
        self.assertEqual(_etm_decrypt(key, legacy, aad), pt)

        # Dockerfile installs cryptography dependency
        df = (REPO_ROOT / "autoca" / "deploy" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("cryptography", df)

    # --- Bug 12: Password reset & email verification (single-use, expiring, hashed, anti-enum) ---
    def test_bug12_password_reset_and_email_verify_flows(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=1000, secure_cookies=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            email = "phase4user@example.invalid"
            pwd1 = "SyntheticInit#1234"
            pwd2 = "SyntheticNew#56789"
            st_code, _reg, reg_hdr = _http_json(port, "POST", "/api/v2/auth/register", {"email": email, "password": pwd1, "display_name": "P4 User"})
            self.assertEqual(st_code, 201)
            cookie = reg_hdr["set-cookie"].split(";", 1)[0]
            with srv.store._lock:
                uid = str(srv.store._conn.execute("SELECT id FROM users WHERE email_lc = ?", (email,)).fetchone()[0])

            # Anti-enumeration: existing vs non-existing email return IDENTICAL 200 JSON (and NO token!)
            s1, r1, _ = _http_json(port, "POST", "/api/v2/auth/password-reset/request", {"email": email})
            s2, r2, _ = _http_json(port, "POST", "/api/v2/auth/password-reset/request", {"email": "nobody@example.invalid"})
            self.assertEqual((s1, s2), (200, 200))
            self.assertEqual(r1, r2)
            self.assertNotIn("token", json.dumps(r1).lower())

            # Issue reset token via store hook (delivery adapter simulation), verify ONLY hash stored in DB
            reset_tok = srv.store.issue_action_token(email, "PASSWORD_RESET")
            self.assertIsNotNone(reset_tok)
            assert reset_tok is not None
            with srv.store._lock:
                rows = srv.store._conn.execute("SELECT token_hash FROM auth_action_tokens").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][0], hashlib.sha256(reset_tok.encode("utf-8")).digest())
            self.assertNotIn(reset_tok.encode("utf-8"), rows[0][0])

            # Confirm reset succeeds, revokes existing sessions, and rejects replay (single-use)
            sc, _, _ = _http_json(port, "POST", "/api/v2/auth/password-reset/confirm", {"token": reset_tok, "new_password": pwd2})
            self.assertEqual(sc, 200)
            sc_replay, _, _ = _http_json(port, "POST", "/api/v2/auth/password-reset/confirm", {"token": reset_tok, "new_password": "AnotherPassword#99"})
            self.assertEqual(sc_replay, 400)

            # Old session cookie is revoked
            st_me, _, _ = _http_json(port, "GET", "/api/v2/auth/me", headers={"Cookie": cookie})
            self.assertEqual(st_me, 401)
            # Old password fails, new password works
            st_old, _, _ = _http_json(port, "POST", "/api/v2/auth/login", {"email": email, "password": pwd1})
            self.assertEqual(st_old, 401)
            st_new, _, _ = _http_json(port, "POST", "/api/v2/auth/login", {"email": email, "password": pwd2})
            self.assertEqual(st_new, 200)

            # Expired reset token MUST be rejected
            exp_tok = srv.store.issue_action_token(email, "PASSWORD_RESET")
            assert exp_tok is not None
            with srv.store._lock:
                srv.store._conn.execute(
                    "UPDATE auth_action_tokens SET expires_ms = ? WHERE token_hash = ?",
                    (int(time.time() * 1000) - 1000, hashlib.sha256(exp_tok.encode("utf-8")).digest()),
                )
            st_exp, _, _ = _http_json(port, "POST", "/api/v2/auth/password-reset/confirm", {"token": exp_tok, "new_password": "ExpiredTry#99999"})
            self.assertEqual(st_exp, 400)

            # Email verification: anti-enumeration + hashed single-use expiring token
            ev1, evr1, _ = _http_json(port, "POST", "/api/v2/auth/email-verify/request", {"email": email})
            ev2, evr2, _ = _http_json(port, "POST", "/api/v2/auth/email-verify/request", {"email": "missing@example.invalid"})
            self.assertEqual((ev1, ev2), (200, 200))
            self.assertEqual(evr1, evr2)
            self.assertNotIn("token", json.dumps(evr1).lower())

            ev_tok = srv.store.issue_action_token(email, "EMAIL_VERIFY")
            assert ev_tok is not None
            sev_ok, _, _ = _http_json(port, "POST", "/api/v2/auth/email-verify/confirm", {"token": ev_tok})
            self.assertEqual(sev_ok, 200)
            with srv.store._lock:
                ver_flag = srv.store._conn.execute("SELECT email_verified FROM users WHERE id = ?", (uid,)).fetchone()[0]
            self.assertEqual(ver_flag, 1)
            sev_re, _, _ = _http_json(port, "POST", "/api/v2/auth/email-verify/confirm", {"token": ev_tok})
            self.assertEqual(sev_re, 400)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.registry.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
