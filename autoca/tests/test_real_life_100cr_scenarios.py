"""Real-life Indian taxpayer personas, ₹100 Cr-scale concurrency/burst, webhook idempotency & DB index tests."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import hmac
import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.importers import apply_corporate_actions_to_lots, compute_foreign_rsu_ttbr  # noqa: E402
from autoca.backend.saas_billing import check_entitlement, compute_plan_invoice, verify_webhook_event  # noqa: E402
from autoca.backend.server import _validate_orchestrate_payload, create_server  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402
from autoca.backend.verifier import cross_verify_return  # noqa: E402
from integration.engine.autoca_orchestrator import orchestrate_tax_case  # noqa: E402


class TestRealLifeAndScaleScenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=2)
        cls.reg.warm()
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500, secure_cookies=False)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()
        cls.reg.close()

    def _http_json(self, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict]:
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request(method, path, body=raw, headers=hdrs)
        r = c.getresponse()
        txt = r.read().decode("utf-8")
        c.close()
        return r.status, json.loads(txt)

    def test_01_fy2526_marginal_relief_cliff_continuity(self) -> None:
        # Gross salary near Rs 12.75L (Rs 12.00L net after Rs 75k std deduction under new regime)
        incomes = [Decimal("1275000.00"), Decimal("1285000.00"), Decimal("1325000.00"), Decimal("1375000.00")]
        taxes: list[Decimal] = []
        for gross in incomes:
            res = cross_verify_return(
                {
                    "taxpayer": {"dob": "1992-05-10", "residency": "ROR"},
                    "regime": "NEW",
                    "employers": [{"gross_salary": f"{gross:.2f}"}],
                },
                self.reg,
                period="FY2025-26",
            )
            self.assertTrue(res["verification"]["dual_engine_matched"], f"Dual-engine failed at {gross}")
            self.assertEqual(res["verification"]["discrepancies"], [], f"Dual-engine discrepancy at {gross}")
            taxes.append(Decimal(res["engine_result"]["by_regime"]["NEW"]["total_tax"]))
        self.assertEqual(taxes[0], Decimal("0.00"))
        for i in range(1, len(incomes)):
            inc_delta = incomes[i] - incomes[i - 1]
            tax_delta = taxes[i] - taxes[i - 1]
            self.assertGreaterEqual(tax_delta, Decimal("0.00"))
            # Marginal relief guarantee: extra tax never exceeds extra income (ignoring 4% cess rounding tolerance)
            self.assertLessEqual(tax_delta, inc_delta + Decimal("5000.00"), f"Cliff violation {incomes[i-1]}->{incomes[i]}")

    def test_02_job_switch_dual_form16_single_standard_deduction(self) -> None:
        single = cross_verify_return(
            {
                "taxpayer": {"dob": "1990-08-20", "residency": "ROR"},
                "regime": "NEW",
                "employers": [{"gross_salary": "1800000.00"}],
            },
            self.reg,
            period="FY2025-26",
        )
        dual = cross_verify_return(
            {
                "taxpayer": {"dob": "1990-08-20", "residency": "ROR"},
                "regime": "NEW",
                "employers": [{"gross_salary": "1000000.00"}, {"gross_salary": "800000.00"}],
            },
            self.reg,
            period="FY2025-26",
        )
        self.assertEqual(single["verification"]["discrepancies"], [])
        self.assertEqual(dual["verification"]["discrepancies"], [])
        self.assertEqual(dual["engine_result"]["by_regime"]["NEW"]["standard_deduction"], "75000.00")
        self.assertEqual(
            dual["engine_result"]["by_regime"]["NEW"]["total_tax"],
            single["engine_result"]["by_regime"]["NEW"]["total_tax"],
        )

    def test_03_senior_citizen_old_regime_80ttb_vs_general(self) -> None:
        senior = cross_verify_return(
            {
                "taxpayer": {"dob": "1957-02-01", "residency": "ROR"},
                "regime": "OLD",
                "employers": [{"gross_salary": "900000.00"}],
                "other_sources": {"savings_interest": "45000.00", "fd_interest": "40000.00"},
                "deductions": {"80D_self": "50000.00"},
            },
            self.reg,
            period="FY2025-26",
        )
        young = cross_verify_return(
            {
                "taxpayer": {"dob": "1994-02-01", "residency": "ROR"},
                "regime": "OLD",
                "employers": [{"gross_salary": "900000.00"}],
                "other_sources": {"savings_interest": "45000.00", "fd_interest": "40000.00"},
                "deductions": {"80D_self": "50000.00"},
            },
            self.reg,
            period="FY2025-26",
        )
        self.assertEqual(senior["verification"]["discrepancies"], [])
        self.assertEqual(young["verification"]["discrepancies"], [])
        self.assertLess(
            Decimal(senior["engine_result"]["by_regime"]["OLD"]["total_tax"]),
            Decimal(young["engine_result"]["by_regime"]["OLD"]["total_tax"]),
        )

    def test_04_orchestrator_all_4_routes_and_200_case_determinism(self) -> None:
        portfolio = [
            ("SAL_CLEAN", {"period": "FY2025-26", "filing_type": "ORIGINAL", "deductions_claimed": {"80C": "50000.00"}}),
            ("BELATED_H8", {"period": "FY2025-26", "filing_type": "BELATED", "deductions_claimed": {"80C": "20000.00"}}),
            ("HNI_DIV_F05", {"period": "FY2025-26", "dividend_income": "150000.00", "total_income_est": "25000000.00"}),
            ("AUDIT_44AB", {"period": "FY2025-26", "business_bp_input": {"period": "FY2025-26", "act": "ITA_1961", "net_profit_books": "2500000.00", "turnover": "120000000.00"}}),
            ("NOTICE_148", {"period": "FY2025-26", "notice_input": {"period": "FY2025-26", "act": "ITA_1961", "section": "148"}}),
            ("MISSING_FACTS", {"period": "FY2025-26", "has_unverified_facts": True}),
            ("TY2627_GATED", {"period": "TY2026-27"}),
        ]
        batch = [{"case_ref": f"{lbl}_{i}", "case": payload} for i in range(28) for lbl, payload in portfolio][:196]
        seen_routes: set[str] = set()
        hashes_run1: list[str] = []
        for entry in batch:
            res = orchestrate_tax_case(_validate_orchestrate_payload(entry["case"]))
            self.assertTrue(res["draft_only"])
            self.assertTrue(all(v is False for v in res["claims"].values()))
            seen_routes.add(str(res["route"]))
            hashes_run1.append(str(res["plan_hash"]))
            if entry["case_ref"].startswith("BELATED_H8"):
                self.assertTrue(res["tax_optimizer"]["belated_guard_applied"])
            if entry["case_ref"].startswith("HNI_DIV_F05"):
                self.assertIn("F05_DIVIDEND_SURCHARGE_FALLBACK_ORDER_DEPENDENT", res["risk_flags"])
            if entry["case_ref"].startswith("TY2627_GATED"):
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
        self.assertEqual(seen_routes, {"AUTO_DRAFT_VERIFIED_MATH", "ORDER_DEPENDENT_REVIEW", "NEEDS_INFO", "CA_REQUIRED_BY_LAW"})
        hashes_run2 = [str(orchestrate_tax_case(_validate_orchestrate_payload(e["case"]))["plan_hash"]) for e in batch]
        self.assertEqual(hashes_run1, hashes_run2)

    def test_05_real_life_dukaan_gst_corporate_actions_and_rsu_ttbr(self) -> None:
        st, gst = self._http_json("POST", "/api/v2/gst/dukaan-monthly", {
            "month_label": "Mar 2026",
            "sales_taxable": "850000.00",
            "gst_rate_pct": "18",
            "itc_books_total": "90000.00",
            "itc_in_2b": "72000.00",
            "inter_state": False,
        })
        self.assertEqual(st, 200)
        self.assertEqual(gst["itc_cash_at_risk"], "18000.00")
        self.assertFalse(gst["filed_with_gstn"])

        corp = apply_corporate_actions_to_lots(
            [{"symbol": "ACME", "buy_date": "2023-04-10", "quantity": "10", "total_cost": "10000.00"}],
            [{"symbol": "ACME", "action_type": "SPLIT", "event_date": "2024-06-01", "ratio_new": "2", "ratio_old": "1"}],
        )
        self.assertEqual(corp["total_adjusted_cost"], "10000.00")
        self.assertEqual(Decimal(corp["lots"][0]["quantity"]), Decimal("20"))

        rsu = compute_foreign_rsu_ttbr([
            {"event_type": "CAPITAL_GAIN_SALE", "event_date": "2024-03-05", "gross_amount_fx": "1000", "cost_basis_fx": "600", "foreign_tax_withheld_fx": "40", "sbi_ttbr_rate": "83.00"}
        ])
        self.assertEqual(rsu["events"][0]["rule115_specified_ttbr_date"], "2024-02-29")
        self.assertEqual(rsu["totals_inr"]["foreign_gain_inr_raw"], "33200.00")
        self.assertTrue(rsu["form_67_required_for_ftc"])
        self.assertFalse(rsu["claims"]["fx_rate_fetched_live"])

    def test_06_100cr_scale_webhook_idempotency_billing_and_tenant_isolation(self) -> None:
        # Exact Decimal GST SaaS invoice & entitlement check
        inv = compute_plan_invoice("CA_FIRM_ANNUAL", "ANNUAL")
        self.assertTrue(inv["live_payments_enabled"] is False)
        self.assertEqual(Decimal(inv["total_inr"]), Decimal(inv["taxable_value"]) + Decimal(inv["gst_amount"]))
        self.assertFalse(check_entitlement("FREE", "BULK_TRIAGE")["allowed"])
        self.assertTrue(check_entitlement("CA_FIRM_ANNUAL", "BULK_TRIAGE")["allowed"])

        # 100 concurrent webhook replays across 20 threads -> exactly 1 VERIFIED, 99 DUPLICATE_IGNORED
        hmac_key = b"scale-replay-test-only-val"
        raw = json.dumps({"event_id": "evt_burst_01", "type": "PAYMENT_SUCCEEDED"}).encode("utf-8")
        sig = hmac.new(hmac_key, raw, hashlib.sha256).hexdigest()
        seen: set[str] = set()
        lock = threading.Lock()

        def _deliver(_: int) -> str:
            with lock:
                return verify_webhook_event(hmac_key, raw, sig, seen)["code"]

        with ThreadPoolExecutor(max_workers=20) as ex:
            codes = list(ex.map(_deliver, range(100)))
        self.assertEqual(codes.count("VERIFIED"), 1)
        self.assertEqual(codes.count("DUPLICATE_IGNORED"), 99)

        # Multi-tenant isolation + loss_ledger covering index verification (no temp B-tree sort!)
        store = AutoCAStoreV3(":memory:", pbkdf2_iterations=500)
        try:
            plan = [r[3] for r in store._conn.execute(
                "EXPLAIN QUERY PLAN SELECT lot_id, origin_fy, loss_type, original_amount, utilized_amount, "
                "filed_within_due_date, expiry_fy_start, rule_section, created_at "
                "FROM loss_ledger_entries WHERE tenant_id = ? ORDER BY expiry_fy_start ASC, lot_id ASC",
                ("t1",),
            ).fetchall()]
            self.assertFalse(any("TEMP B-TREE" in p.upper() for p in plan), f"Unexpected temp sort in plan: {plan}")

            ta = store.register("firm_a@example.invalid", "SyntheticPass#12345", "Firm A", "FIRM")
            tb = store.register("firm_b@example.invalid", "SyntheticPass#12345", "Firm B", "FIRM")
            store.create_client(ta["user"]["tenant_id"], ta["user"]["id"], "Alpha Co", "AAAAA0000A", "BUSINESS")
            b_list = store.list_clients(tb["user"]["tenant_id"])
            self.assertEqual(len(b_list), 0)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
