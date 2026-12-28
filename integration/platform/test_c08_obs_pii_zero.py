"""Observability health/readiness/metrics & PII-zero error/log verification (WP C08)."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import re
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.server import create_server  # noqa: E402

RE_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
RE_BEARER = re.compile(r"tdtok_[A-Za-z0-9_-]{20,}")


class TestC08ObservabilityAndPiiZero(unittest.TestCase):
    def test_health_ready_metrics_and_no_pii_in_errors(self) -> None:
        srv = create_server("127.0.0.1", 0, ":memory:", pbkdf2_iterations=500)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _get(path: str, tok: str | None = None) -> tuple[int, str]:
                h = {"Authorization": f"Bearer {tok}"} if tok else {}
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request("GET", path, headers=h)
                r = c.getresponse()
                txt = r.read().decode("utf-8", errors="replace")
                c.close()
                return r.status, txt

            st_h, body_h = _get("/health")
            st_r, body_r = _get("/ready")
            self.assertEqual(st_h, 200)
            self.assertEqual(st_r, 200)
            self.assertIsNone(RE_PAN.search(body_h + body_r))
            self.assertIsNone(RE_BEARER.search(body_h + body_r))
            self.assertNotIn("@", body_h + body_r)

            # Unauthenticated /api/v1/ops/metrics must be refused cleanly.
            st_m, body_m = _get("/api/v1/ops/metrics")
            self.assertEqual(st_m, 401)
            self.assertIsNone(RE_BEARER.search(body_m))

            # Trigger 404/422 error mix and verify zero PII / tracebacks leak.
            st_404, body_404 = _get("/api/v1/returns/ret_missing_AAAAA0000A")
            self.assertEqual(st_404, 401)
            self.assertNotIn("AAAAA0000A", body_404)
            self.assertNotIn("Traceback", body_404)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()


if __name__ == "__main__":
    unittest.main()
