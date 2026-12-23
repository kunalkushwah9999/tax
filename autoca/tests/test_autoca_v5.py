"""AutoCA v5 verification: multi-employer job switcher, BFLA s.80 guard, Notice draft reply / CA brief, and AIS import."""
from __future__ import annotations

from decimal import Decimal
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

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402


class AutoCAv5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=1)
        cls.reg.warm()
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
        cls.reg.close()

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw = json.dumps(body).encode("utf-8")
        conn.request("POST", path, body=raw, headers={"Content-Type": "application/json", "Content-Length": str(len(raw))})
        r = conn.getresponse()
        data = json.loads(r.read().decode("utf-8"))
        conn.close()
        return r.status, data

    def test_multi_employer_single_standard_deduction_enforced(self) -> None:
        out = self.reg.get("FY2025-26").compute({
            "regime": "BOTH",
            "employers": [
                {"gross_salary": "1000000.00", "basic_plus_da": "500000.00"},
                {"gross_salary": "1200000.00", "basic_plus_da": "600000.00"},
            ],
        })
        self.assertTrue(out["ok"])
        self.assertEqual(out["by_regime"]["NEW"]["gross_salary"], "2200000.00")
        self.assertEqual(out["by_regime"]["NEW"]["standard_deduction"], "75000.00")
        self.assertEqual(out["by_regime"]["OLD"]["standard_deduction"], "50000.00")

    def test_bfla_losses_and_s80_timely_filing_guard(self) -> None:
        base_req = {
            "regime": "NEW",
            "employers": [{"gross_salary": "1500000.00"}],
            "capital_gains": {"stcg_111a": "100000.00"},
            "brought_forward_losses": {"hp_loss": "0.00", "business_loss": "0.00", "speculative_loss": "0.00", "stcl": "60000.00", "ltcl": "0.00", "filed_within_due_date": True},
        }
        on_time = self.reg.get("FY2025-26").compute(base_req)["by_regime"]["NEW"]
        self.assertFalse(on_time["bfla_blocked_belated"])
        self.assertEqual(on_time["cg_stcg_111a"], "40000.00")

        late_req = dict(base_req)
        late_req["brought_forward_losses"] = dict(base_req["brought_forward_losses"], filed_within_due_date=False)
        late = self.reg.get("FY2025-26").compute(late_req)["by_regime"]["NEW"]
        self.assertTrue(late["bfla_blocked_belated"])
        self.assertEqual(late["cg_stcg_111a"], "100000.00")
        self.assertGreater(Decimal(late["total_tax"]), Decimal(on_time["total_tax"]))

    def test_notice_draft_reply_and_ca_handoff_brief(self) -> None:
        st, d1 = self._post("/api/v2/notice/draft-reply", {
            "notice_type": "143(1)",
            "demand_amount": "14500.00",
            "din": "ITBA/TEST/2026/01",
            "taxpayer_label": "Synthetic User",
            "period": "FY2025-26",
        })
        self.assertEqual(st, 200)
        self.assertEqual(d1["draft"]["draft_status"], "DRAFT_NOT_LEGAL_ADVICE")
        self.assertEqual(d1["draft"]["mode"], "SELF_RESOLVABLE_DRAFT_REPLY")
        self.assertFalse(d1["draft"]["ca_required"])
        self.assertIn("ITBA/TEST/2026/01", d1["draft"]["content_text"])

        # Litigation notice 148 MUST refuse auto-reply and produce CA handoff brief
        st, d2 = self._post("/api/v2/notice/draft-reply", {"notice_type": "148", "demand_amount": "10000.00"})
        self.assertEqual(st, 200)
        self.assertEqual(d2["draft"]["mode"], "CA_HANDOFF_BRIEF")
        self.assertTrue(d2["draft"]["ca_required"])
        self.assertIn("strictly refuses", d2["draft"]["content_text"])

        # Routine 143(1) with high demand >= Rs 2L MUST also escalate to CA handoff brief
        st, d3 = self._post("/api/v2/notice/draft-reply", {"notice_type": "143(1)", "demand_amount": "250000.00"})
        self.assertEqual(st, 200)
        self.assertEqual(d3["draft"]["mode"], "CA_HANDOFF_BRIEF")
        self.assertTrue(d3["draft"]["ca_required"])

    def test_ais_import_endpoint_csv(self) -> None:
        st, res = self._post("/api/v2/import/ais", {"raw_text": "code,amount,tds\nTDS-192,1800000.00,145000.00\nSFT-016,48200.00,4820.00\n"})
        self.assertEqual(st, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(res["ais"]["salary"], "1800000.00")
        self.assertEqual(res["ais"]["interest_deposits"], "48200.00")
        self.assertEqual(res["ais"]["tds"], "149820.00")


if __name__ == "__main__":
    unittest.main()
