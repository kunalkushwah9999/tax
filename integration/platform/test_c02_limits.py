"""Tests for WP C02 quotas, audit DENY flood cap, last-owner rule, and RT-25/26 non-oracle check."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.quota_guard import QuotaTracker, can_remove_owner  # noqa: E402
from integration.platform.server import create_server  # noqa: E402


class TestC02LimitsAndNonOracle(unittest.TestCase):
    def test_quota_and_deny_cap_and_last_owner_guard(self) -> None:
        qt = QuotaTracker(limits={"returns_per_month": 2, "audit_deny_per_source_min": 2})
        self.assertTrue(qt.check_and_consume("t1", "returns_per_month", "2026-12")["allowed"])
        self.assertTrue(qt.check_and_consume("t1", "returns_per_month", "2026-12")["allowed"])
        blk = qt.check_and_consume("t1", "returns_per_month", "2026-12")
        self.assertFalse(blk["allowed"])
        self.assertEqual(blk["code"], "QUOTA_EXCEEDED_RETURNS_PER_MONTH")
        # Separate tenant unaffected.
        self.assertTrue(qt.check_and_consume("t2", "returns_per_month", "2026-12")["allowed"])

        self.assertTrue(qt.should_record_audit_deny("ip1", "m1"))
        self.assertTrue(qt.should_record_audit_deny("ip1", "m1"))
        self.assertFalse(qt.should_record_audit_deny("ip1", "m1"))

        ok_rm, reason = can_remove_owner(["u_owner1"], "u_owner1")
        self.assertFalse(ok_rm)
        self.assertEqual(reason, "LAST_OWNER_PROTECTED")
        self.assertTrue(can_remove_owner(["u_owner1", "u_owner2"], "u_owner1")[0])

    def test_rt25_rt26_individual_gets_uniform_403_zero_existence_oracle(self) -> None:
        srv = create_server("127.0.0.1", 0, ":memory:", pbkdf2_iterations=500)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _req(meth: str, path: str, body: dict | None = None, tok: str | None = None) -> tuple[int, dict]:
                h = {}
                b = None
                if body is not None:
                    h["Content-Type"] = "application/json"
                    b = json.dumps(body).encode("utf-8")
                if tok:
                    h["Authorization"] = f"Bearer {tok}"
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request(meth, path, body=b, headers=h)
                r = c.getresponse()
                raw = r.read().decode("utf-8", errors="replace")
                c.close()
                return r.status, json.loads(raw) if raw else {}

            st, ind = _req("POST", "/api/v1/auth/register", {"email": "ind@example.invalid", "password": "SyntheticPass#12345", "accepts_notice_version": "1.0"})
            self.assertEqual(st, 201)
            tok = ind["access_token"]
            # Both nonexistent AND arbitrary client ID must return identical HTTP 403 (zero existence oracle).
            c1, _ = _req("GET", "/api/v1/clients/cli_01MAWBEP26RSA8KH11A1E5V24V", tok=tok)
            c2, _ = _req("GET", "/api/v1/clients/cli_00000000000000000000000000", tok=tok)
            self.assertEqual((c1, c2), (403, 403))
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()


if __name__ == "__main__":
    unittest.main()
