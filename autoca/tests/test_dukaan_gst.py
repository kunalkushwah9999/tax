"""Tests for POST /api/v2/gst/dukaan-monthly (Dukaan-daar Simple GST & ITC Cash-Saver)."""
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

from autoca.backend.server import create_server  # noqa: E402


class TestDukaanMonthlyGst(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.store.close()
        cls.srv.registry.close()

    def _post(self, body: dict) -> tuple[int, dict]:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v2/gst/dukaan-monthly", body=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
        r = c.getresponse()
        raw = r.read().decode("utf-8")
        c.close()
        return r.status, json.loads(raw)

    def test_intra_state_itc_cash_at_risk_and_rule_88a(self) -> None:
        st, d = self._post({
            "month_label": "Dec 2026",
            "sales_taxable": "500000.00",
            "gst_rate_pct": "18",
            "itc_books_total": "60000.00",
            "itc_in_2b": "45000.00",
            "inter_state": False,
            "is_qrmp": False,
        })
        self.assertEqual(st, 200)
        self.assertEqual(d["output_gst"]["total"], "90000.00")
        self.assertEqual(d["output_gst"]["cgst"], "45000.00")
        self.assertEqual(d["output_gst"]["sgst"], "45000.00")
        self.assertEqual(d["itc_cash_at_risk"], "15000.00")
        self.assertEqual(d["rule_88a_setoff"]["cash_payable"]["total"], "45000.00")
        self.assertFalse(d["filed_with_gstn"])
        self.assertTrue(all(v is False for v in d["claims"].values()))
        self.assertIn("GSTR-2B", d["summary_hi"])

    def test_inter_state_qrmp_and_rejects_bad_inputs(self) -> None:
        st, d = self._post({
            "sales_taxable": "100000.00",
            "gst_rate_pct": "12",
            "itc_books_total": "5000.00",
            "itc_in_2b": "8000.00",
            "inter_state": True,
            "is_qrmp": True,
        })
        self.assertEqual(st, 200)
        self.assertEqual(d["output_gst"]["igst"], "12000.00")
        self.assertEqual(d["itc_cash_at_risk"], "0.00")
        self.assertEqual(d["rule_88a_setoff"]["cash_payable"]["total"], "4000.00")
        self.assertIn("QRMP", d["due_date_note"])

        # Bad rate, non-numeric rate, null/bool/float rate, negative amounts, unknown key rejected
        for bad in (
            {"gst_rate_pct": "17"},
            {"gst_rate_pct": "abc"},
            {"gst_rate_pct": None},
            {"gst_rate_pct": True},
            {"gst_rate_pct": 18.0},  # not money
            {"sales_taxable": "-100.00"},
            {"itc_books_total": "-1.00"},
            {"itc_in_2b": "-1.00"},
            {"gstin": "29AAAAA0000A1ZY"},
        ):
            self.assertIn(self._post({"sales_taxable": "100.00", **bad})[0], (400, 422), f"Should reject {bad}")


if __name__ == "__main__":
    unittest.main()
