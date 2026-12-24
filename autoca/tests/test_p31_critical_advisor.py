"""Phase 31 tests: deterministic Critical-Thinking Advisor (10-IEA 3-yr, harvesting, s.56(2)(x), s.64, 15G/H/197, 12-rule red-flag audit)."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.advanced_tax_ai import (  # noqa: E402
    check_clubbing_64_traps,
    classify_gifts_56_2_x,
    optimize_tax_loss_and_112a_harvesting,
)
from autoca.backend.server import create_server  # noqa: E402


class Phase31CriticalAdvisorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        hdrs = {}
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs = {"Content-Type": "application/json", "Content-Length": str(len(raw))}
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, (json.loads(data.decode("utf-8")) if data else {})

    def test_01_gift_56_2_x_cliff_trap(self) -> None:
        g_ok = classify_gifts_56_2_x([{"occasion": "MARRIAGE", "amount": "500000.00"}, {"occasion": "OTHER", "amount": "50000.00"}])
        self.assertFalse(g_ok["cliff_50k_breached"])
        self.assertEqual(g_ok["taxable_gift_income"], "0.00")

        g_hit = classify_gifts_56_2_x([{"occasion": "OTHER", "amount": "50000.00"}, {"occasion": "OTHER", "amount": "1.00"}])
        self.assertTrue(g_hit["cliff_50k_breached"])
        self.assertEqual(g_hit["taxable_gift_income"], "50001.00")  # ENTIRE amount, not just Rs 1!

    def test_02_harvesting_blocks_vda_and_hits_111a_first(self) -> None:
        hv = optimize_tax_loss_and_112a_harvesting(
            [
                {"symbol": "NIFTY", "asset_type": "EQUITY_MF", "buy_date": "2024-01-01", "quantity": "100", "cost_per_share": "200.00", "current_price": "1100.00"},
                {"symbol": "LOSS_ST", "asset_type": "EQUITY", "buy_date": "2025-10-01", "quantity": "100", "cost_per_share": "1000.00", "current_price": "400.00"},
                {"symbol": "BTC", "asset_type": "CRYPTO", "buy_date": "2024-01-01", "quantity": "1", "cost_per_share": "500000.00", "current_price": "200000.00"},
            ],
            realized_stcg_111a="100000.00",
            realized_ltcg_112a="35000.00",
            as_of_date="2026-03-20",
        )
        self.assertEqual(hv["tax_free_112a_gain_harvested"], "90000.00")
        self.assertEqual(hv["blocked_vda_no_harvest_115bbh"], ["BTC"])
        self.assertEqual(hv["loss_harvest_actions"][0]["type"], "STCL_VS_111A_STCG")
        self.assertEqual(hv["estimated_tax_saved_loss_harvest"], "12480.00")  # 60k * 20.8%

    def test_03_clubbing_64_regime_rules(self) -> None:
        c_old = check_clubbing_64_traps({"minor_children_with_income": 2, "minor_total_passive_income": "10000.00", "gift_to_huf_without_consideration": True}, "OLD")
        c_new = check_clubbing_64_traps({"minor_children_with_income": 2, "minor_total_passive_income": "10000.00"}, "NEW")
        self.assertEqual(c_old["clubbed_income_estimate"], "7000.00")  # 2 * 1500 exempt in OLD
        self.assertEqual(c_new["clubbed_income_estimate"], "10000.00")  # zero in NEW
        self.assertTrue(any(f["code"] == "S64_2_HUF_CLUBBING" for f in c_old["flags"]))

    def test_04_live_advisor_endpoint_and_honesty(self) -> None:
        st, dm = self._req("GET", "/api/v2/advisor/demo")
        self.assertEqual(st, 200)
        st, res = self._req("POST", "/api/v2/advisor/critical-check", dm["demo"])
        self.assertEqual(st, 200)
        self.assertTrue(res["regime_3yr_plan"]["form_10iea_trap_active"])
        self.assertEqual(res["gifts_56_2_x"]["taxable_gift_income"], "55000.00")
        self.assertGreaterEqual(res["red_flag_audit"]["flag_count"], 4)
        self.assertIn(res["red_flag_audit"]["risk_band"], ("HIGH", "CRITICAL"))
        self.assertFalse(res["claims"]["ai_llm_used"])
        self.assertFalse(res["claims"]["independent_ca_approved"])
        self.assertFalse(res["claims"]["approved"])


if __name__ == "__main__":
    unittest.main()
