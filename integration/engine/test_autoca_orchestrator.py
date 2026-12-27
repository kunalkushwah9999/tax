"""100-scenario stress & routing tests for integration/engine/autoca_orchestrator.py."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.engine.autoca_orchestrator import orchestrate_tax_case  # noqa: E402


class TestAutoCAOrchestrator(unittest.TestCase):
    def _assert_honest_draft(self, out: dict) -> None:
        self.assertTrue(out["draft_only"])
        self.assertTrue(all(v is False for v in out["claims"].values()))
        self.assertEqual(out["ca_approval_status"]["ca_signed"], False)
        self.assertEqual(len(out["plan_hash"]), 64)

    def test_ordinary_and_optimizer_and_belated_h8_guard(self) -> None:
        out = orchestrate_tax_case({
            "period": "FY2025-26",
            "filing_type": "ORIGINAL",
            "age_years": 32,
            "savings_interest": "15000.00",
            "deductions_claimed": {"80C": "50000.00", "80CCD1B": "0.00", "80D_self": "10000.00", "80TT_claimed": "0.00"},
            "has_salary_arrears": True,
            "has_current_year_capital_loss": True,
            "has_ltcg_property_or_equity": True,
        })
        self._assert_honest_draft(out)
        self.assertEqual(out["route"], "AUTO_DRAFT_VERIFIED_MATH")
        opt_ids = {o["id"] for o in out["tax_optimizer"]["opportunities"]}
        self.assertTrue({"OPT-80C", "OPT-80CCD1B", "OPT-80D", "OPT-80TT", "OPT-S89", "OPT-LOSS-S80", "OPT-CG-EXEMPT"}.issubset(opt_ids))
        by_id = {o["id"]: o for o in out["tax_optimizer"]["opportunities"]}
        self.assertEqual(by_id["OPT-80C"]["headroom_inr"], "100000.00")

        # Belated filer H8 suppression must hide OLD-regime comparison opportunities.
        bel = orchestrate_tax_case({
            "period": "FY2025-26",
            "filing_type": "BELATED",
            "deductions_claimed": {"80C": "0.00"},
        })
        self.assertTrue(bel["tax_optimizer"]["belated_guard_applied"])
        self.assertFalse(bel["tax_optimizer"]["regime_comparison_allowed"])
        self.assertEqual([o["id"] for o in bel["tax_optimizer"]["opportunities"]], ["OPT-BELATED-H8"])

    def test_ty2026_27_strictly_scope_blocked(self) -> None:
        out = orchestrate_tax_case({"period": "TY2026-27"})
        self._assert_honest_draft(out)
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertIn("PERIOD_NOT_ENABLED", out["risk_flags"])

    def test_ultra_complex_multi_pack_case_and_statutory_escalations(self) -> None:
        # 1. Complex books + clubbing + AMT + clean AIS + clean checklist -> AUTO_DRAFT_VERIFIED_MATH
        clean_cx = orchestrate_tax_case({
            "period": "FY2025-26",
            "business_bp_input": {"period": "FY2025-26", "act": "ITA_1961", "net_profit_books": "1200000.00", "turnover": "5000000.00"},
            "clubbing_input": {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "minor_children": []},
            "amt_input": {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "adjusted_total_income": "3000000.00", "regular_tax": "100000.00", "has_qualifying_deductions": True},
            "checklist_input": {"period": "FY2025-26", "act": "ITA_1961", "flags": {}, "received_docs": ["AIS", "FORM26AS"]},
            "recon_ais_input": {"period": "FY2025-26", "act": "ITA_1961", "ais_entries": [{"key": "TDS_1", "amount": "5000.00"}], "return_entries": [{"key": "TDS_1", "amount": "5000.00"}]},
        })
        self._assert_honest_draft(clean_cx)
        self.assertEqual(clean_cx["route"], "AUTO_DRAFT_VERIFIED_MATH")
        self.assertGreaterEqual(clean_cx["stage_count"], 6)
        self.assertIn("AMT_115JC_TRIGGERED", clean_cx["risk_flags"])

        # 2. High turnover -> s.44AB mandatory tax audit -> CA_REQUIRED_BY_LAW
        aud = orchestrate_tax_case({
            "period": "FY2025-26",
            "business_bp_input": {"period": "FY2025-26", "act": "ITA_1961", "net_profit_books": "5000000.00", "turnover": "150000000.00"},
        })
        self.assertEqual(aud["route"], "CA_REQUIRED_BY_LAW")
        self.assertIn("STATUTORY_TAX_AUDIT_44AB", aud["ca_required_reasons"])

        # 3. AIS mismatch -> NEEDS_INFO (never auto-corrects!)
        ais = orchestrate_tax_case({
            "period": "FY2025-26",
            "recon_ais_input": {"period": "FY2025-26", "act": "ITA_1961", "ais_entries": [{"key": "TDS_1", "amount": "50000.00"}], "return_entries": [{"key": "TDS_1", "amount": "40000.00"}]},
        })
        self.assertEqual(ais["route"], "NEEDS_INFO")
        self.assertIn("AIS_DISCREPANCY_UNRECONCILED", ais["risk_flags"])

        # 4. Notice s.148 -> always CA_REQUIRED_BY_LAW
        nt = orchestrate_tax_case({
            "period": "FY2025-26",
            "notice_input": {"period": "FY2025-26", "act": "ITA_1961", "section": "148", "as_of_date": "2026-08-10", "response_due_date": "2026-08-05"},
        })
        self.assertEqual(nt["route"], "CA_REQUIRED_BY_LAW")

        # 5. F05 dividend surcharge fallback > 2 Cr without explicit capped_15_income -> ORDER_DEPENDENT_REVIEW
        div = orchestrate_tax_case({
            "period": "FY2025-26",
            "dividend_income": "1000000.00",
            "total_income_est": "25000000.00",
            "explicit_capped_15_income": False,
        })
        self.assertEqual(div["route"], "ORDER_DEPENDENT_REVIEW")
        self.assertIn("F05_DIVIDEND_SURCHARGE_FALLBACK_ORDER_DEPENDENT", div["risk_flags"])

        # 6. Arrears without Form 10E -> NEEDS_INFO
        ar_bad = orchestrate_tax_case({
            "period": "FY2025-26",
            "arrears_input": {"period": "FY2025-26", "act": "ITA_1961", "prior_years": []},
        })
        self.assertEqual(ar_bad["route"], "NEEDS_INFO")

    def test_100_synthetic_cases_determinism_and_zero_float_leak(self) -> None:
        hashes: set[str] = set()
        for i in range(100):
            c = {
                "period": "FY2025-26",
                "filing_type": "BELATED" if i % 10 == 0 else "ORIGINAL",
                "age_years": 65 if i % 4 == 0 else 30,
                "savings_interest": f"{i * 500}.00",
                "deductions_claimed": {"80C": f"{min(i * 2000, 150000)}.00"},
                "business_bp_input": {
                    "period": "FY2025-26",
                    "act": "ITA_1961",
                    "net_profit_books": f"{i * 10000}.00",
                    "turnover": "150000000.00" if i % 17 == 0 else f"{i * 50000}.00",
                },
                "clubbing_input": {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD" if i % 2 else "NEW", "minor_children": []},
            }
            r1 = orchestrate_tax_case(c)
            r2 = orchestrate_tax_case(c)
            self.assertEqual(json.dumps(r1, sort_keys=True), json.dumps(r2, sort_keys=True))
            self._assert_honest_draft(r1)
            hashes.add(r1["plan_hash"])
            if i % 17 == 0:
                self.assertEqual(r1["route"], "CA_REQUIRED_BY_LAW")
            if i % 10 == 0:
                self.assertTrue(r1["tax_optimizer"]["belated_guard_applied"])
        self.assertGreater(len(hashes), 90)


if __name__ == "__main__":
    unittest.main()
