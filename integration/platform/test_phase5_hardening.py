"""Phase 5 hardening tests (DR-008): ASCII-only digits, bounded rate-limit/IP dicts, expired row pruning."""
from __future__ import annotations

import json
from pathlib import Path
import secrets
import socket
import sys
import threading
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.ids import generate_totp_secret, totp_code_at, verify_totp_code  # noqa: E402
from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.server import TaxDeskHTTPServer  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402


class Phase5HardeningTests(unittest.TestCase):
    """Verify strict ASCII digit parsing, bounded abuse-tracking memory, and expired auth/idempotency cleanup."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pool = EngineWorkerPool(REPO_ROOT, size=1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pool.close()

    def test_unicode_digits_rejected_everywhere(self) -> None:
        # 1. TOTP verifier rejects Devanagari digits
        sec = generate_totp_secret()
        ascii_code = totp_code_at(sec, 1000)
        dev_map = str.maketrans("0123456789", "\u0966\u0967\u0968\u0969\u096a\u096b\u096c\u096d\u096e\u096f")
        self.assertTrue(verify_totp_code(sec, ascii_code, now_s=1000 * 30))
        self.assertFalse(verify_totp_code(sec, ascii_code.translate(dev_map), now_s=1000 * 30))

        # 2. Router limit query param rejects Devanagari digits
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        app = TaxDeskApp(st, self.pool, web_dir=None)
        srv = TaxDeskHTTPServer(("127.0.0.1", 0), app)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            pw = "UniDig#" + "987654321"
            reg = app.handle(
                "POST",
                "/api/v1/auth/register",
                {"Content-Type": "application/json; charset=utf-8"},
                json.dumps({"email": "ud@example.invalid", "password": pw, "accepts_notice_version": "2026-12-v1"}).encode("utf-8"),
            )
            tok = json.loads(reg.body.decode("utf-8"))["access_token"]
            r_lim = app.handle("GET", "/api/v1/returns?limit=\u0967\u0966", {"Authorization": f"Bearer {tok}"}, b"")
            self.assertEqual(r_lim.status, 400)

            # 3. Raw TCP Host port and Content-Length reject Devanagari digits
            def raw_send(payload: bytes) -> str:
                with socket.create_connection(("127.0.0.1", port), timeout=5.0) as sock:  # not money
                    sock.sendall(payload)
                    chunks: list[bytes] = []
                    while True:
                        d = sock.recv(4096)
                        if not d:
                            break
                        chunks.append(d)
                    return b"".join(chunks).decode("utf-8")

            r_cl = raw_send(
                "POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: \u0968\r\nConnection: close\r\n\r\n{}".encode("utf-8")
            )
            self.assertTrue(r_cl.startswith("HTTP/1.1 400 "), msg=f"Devanagari Content-Length accepted: {r_cl[:120]}")

            r_hp = raw_send(
                "GET /health HTTP/1.1\r\nHost: 127.0.0.1:\u096e\u096d\u096f\u0966\r\nConnection: close\r\n\r\n".encode("utf-8")
            )
            self.assertTrue(r_hp.startswith("HTTP/1.1 421 "), msg=f"Devanagari Host port accepted: {r_hp[:120]}")
        finally:
            srv.shutdown()
            srv.server_close()
            st.close()

    def test_rate_limit_and_ip_failure_maps_are_bounded_and_prune_expired(self) -> None:
        clk = [1767225600000]
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100, clock_fn=lambda: clk[0])
        try:
            # Spray 5000 unique rate-limit keys -> dict must stay capped at <= 4096!
            for i in range(5000):
                st.check_rate_limit(f"anon_comp:198.51.100.{i}", 30, 60000)
            self.assertLessEqual(len(st._rate_buckets), 4096)

            # Spray 4500 unique IP failure buckets -> dict must stay capped at <= 4096!
            for i in range(4500):
                st._record_ip_failure(f"ip_tag_{i}", clk[0], 900000)
            self.assertLessEqual(len(st._ip_failures), 4096)

            # Seed expired + live sessions and idempotency keys, verify prune_expired_records()
            live_pw = "LiveU#" + secrets.token_hex(6)
            exp_pw = "ExpU#" + secrets.token_hex(6)
            reg1 = st.register(email="live@example.invalid", password=live_pw, display_name="Live", accepts_notice_version="v1", request_id="req_p5_live_0001", ip="127.0.0.1")
            reg2 = st.register(email="exp@example.invalid", password=exp_pw, display_name="Exp", accepts_notice_version="v1", request_id="req_p5_exp_00001", ip="127.0.0.1")
            ctx2 = st.authenticate(reg2["access_token"])
            st.logout(ctx=ctx2, request_id="req_p5_lo_000001", ip="127.0.0.1")
            st.idempotency_begin(tenant_id=reg1["tenant"]["id"], user_id=ctx2["user_id"], route_template="/t/exp", idem_key="idem_p5_expired_01", fingerprint="a" * 64)

            # Advance 25 hours in 30-min idle-keeping steps for reg1? Just touch reg1 at 24h30m or check 1h then 25h
            for _ in range(50):
                clk[0] += 30 * 60 * 1000
                st.authenticate(reg1["access_token"])
            # Now 25h elapsed: idem_p5_expired_01 expired, reg2 revoked, reg1 still live & active!
            res = st.prune_expired_records()
            self.assertGreaterEqual(res["sessions_deleted"], 1)
            self.assertEqual(res["idempotency_deleted"], 1)
            self.assertEqual(st.authenticate(reg1["access_token"])["email"], "live@example.invalid")
        finally:
            st.close()

    def test_verify_cursor_rejects_noncanonical_base64url(self) -> None:
        from integration.platform.ids import sign_cursor, verify_cursor

        key = b"k" * 32
        cur = sign_cursor(key, {"t": "ten_1", "r": "/api/v1/clients", "f": {"q": ""}})
        self.assertIsNotNone(verify_cursor(key, cur, "ten_1", "/api/v1/clients", {"q": ""}))
        self.assertIsNone(verify_cursor(key, cur + "!!!", "ten_1", "/api/v1/clients", {"q": ""}))
        b_raw, b_sig = cur.split(".", 1)
        self.assertIsNone(verify_cursor(key, f"{b_raw}!.{b_sig}", "ten_1", "/api/v1/clients", {"q": ""}))
        self.assertIsNone(verify_cursor(key, f"{b_raw}.{b_sig}=", "ten_1", "/api/v1/clients", {"q": ""}))

        # Also ensure scan_repo Verhoeff rejects Devanagari digits (starts with 1, non-Aadhaar range)
        from integration.scan_repo import verhoeff_ok

        ascii_ver = "100000000004"
        dev_num = ascii_ver.translate(str.maketrans("0123456789", "\u0966\u0967\u0968\u0969\u096a\u096b\u096c\u096d\u096e\u096f"))
        self.assertTrue(verhoeff_ok(ascii_ver))
        self.assertFalse(verhoeff_ok(dev_num))


if __name__ == "__main__":
    unittest.main()
