"""AutoCA v6 verification: Finance Act 2025 ITR-U s.140B slabs, encrypted saved return_data round-trip & /health v6."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.presets import PRESETS  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402


class AutoCAv6Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=1000)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        hdrs = {"Content-Type": "application/json", "Content-Length": str(len(raw))} if body is not None else {}
        conn.request(method, path, body=raw if body is not None else None, headers=hdrs)
        r = conn.getresponse()
        data = json.loads(r.read().decode("utf-8"))
        conn.close()
        return r.status, data

    def test_health_v6_and_itru_140b_slabs(self) -> None:
        st, h = self._req("GET", "/health")
        self.assertEqual(st, 200)
        self.assertTrue(h["service"].startswith("autoca-"))

        for months, exp_pct, exp_total in (
            (10, 25, "72500.00"),   # (50k + 8k) * 1.25 = 72,500
            (18, 50, "87000.00"),   # 58k * 1.50 = 87,000
            (30, 60, "92800.00"),   # 58k * 1.60 = 92,800 (Finance Act 2025)
            (42, 70, "98600.00"),   # 58k * 1.70 = 98,600 (Finance Act 2025)
        ):
            st, r = self._req("POST", "/api/v2/plan/itru", {
                "additional_tax_payable": "50000.00",
                "additional_interest": "8000.00",
                "months_after_ay_end": months,
            })
            self.assertEqual(st, 200)
            self.assertTrue(r["eligible"])
            self.assertEqual(r["additional_tax_pct"], exp_pct)
            self.assertEqual(r["total_payable"], exp_total)

        # >48 months ineligible
        st, late = self._req("POST", "/api/v2/plan/itru", {"additional_tax_payable": "50000.00", "additional_interest": "0.00", "months_after_ay_end": 49})
        self.assertEqual(st, 200)
        self.assertFalse(late["eligible"])

        # Refund/reduction blocked u/s 139(8A)
        st, red = self._req("POST", "/api/v2/plan/itru", {"additional_tax_payable": "10000.00", "months_after_ay_end": 6, "is_reducing_liability_or_refund": True})
        self.assertEqual(st, 200)
        self.assertFalse(red["eligible"])

    def test_saved_return_round_trip_preserves_return_data(self) -> None:
        payload = PRESETS["salaried_tech_18l"]["payload"]
        st, saved = self._req("POST", "/api/v2/returns", {"label": "Reload Test", "period": "FY2025-26", "return_data": payload})
        self.assertEqual(st, 201)
        rid = saved["saved"]["id"]
        st_g, doc = self._req("GET", f"/api/v2/returns/{rid}")
        self.assertEqual(st_g, 200)
        self.assertEqual(doc["return_data"]["employers"][0]["gross_salary"], "1800000.00")


if __name__ == "__main__":
    unittest.main()
