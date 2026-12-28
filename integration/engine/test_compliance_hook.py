"""Tests for WP A11 post-LIABILITY compliance hook (234A/B/C/F, 140A, 244A)."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import compliance_hook as ch  # noqa: E402


class TestComplianceHook(unittest.TestCase):
    def test_missing_tax_summary_fails_closed(self) -> None:
        ri = {
            "period": {"income_fy": "2025-26", "act": "ITA_1961"},
            "filing": {"due_date": "2026-07-31", "filing_date": "2026-08-05"},
            "credits": {"tds": "0.00", "tcs": "0.00"},
        }
        out = ch.run_compliance_stage(ri, None)
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertEqual(out["blocking_reasons"][0]["code"], "MISSING_TAX_SUMMARY")
        self.assertTrue(out["suppress_regime_savings_hint"])

    def test_all_12_valid_compliance_fixtures_match_expected(self) -> None:
        valid_dir = REPO_ROOT / "rulepacks" / "COMPLIANCE_FY2526" / "examples" / "valid"
        inputs = sorted(valid_dir.glob("*.input.json"))
        self.assertEqual(len(inputs), 12)
        for inp_path in inputs:
            exp_path = inp_path.with_name(inp_path.name.replace(".input.json", ".output.json"))
            doc = json.loads(inp_path.read_text(encoding="utf-8"), parse_float=Decimal)
            exp = json.loads(exp_path.read_text(encoding="utf-8"), parse_float=Decimal)
            ri = {
                "period": {"income_fy": "2025-26", "act": "ITA_1961"},
                "regime": doc.get("regime", "NEW"),
                "taxpayer": doc.get("taxpayer", {"type": "INDIVIDUAL", "residency": "ROR"}),
                "filing": {"due_date": doc["due_date"], "filing_date": doc["filing_date"]},
                "credits": {"tds": doc.get("tds", "0.00"), "tcs": doc.get("tcs", "0.00")},
            }
            tax_sum = {
                "age_category": (doc.get("taxpayer") or {}).get("age_category", "BELOW_60"),
                "has_business_profession": (doc.get("taxpayer") or {}).get("has_business_profession", False),
                "total_income": doc["total_income"],
                "assessed_tax": doc["assessed_tax"],
                "payments": doc.get("payments", []),
            }
            for opt_key in ("is_presumptive_44ad_or_44ada", "capital_gains_events", "refund_issue_date"):
                if opt_key in doc:
                    tax_sum[opt_key] = doc[opt_key]
            with self.subTest(fixture=inp_path.name):
                out = ch.run_compliance_stage(ri, tax_sum)
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
                c = out["compliance_234"]
                for k in ("interest_234a", "interest_234b", "interest_234c", "fee_234f", "interest_244a", "total_interest_and_fee", "net_refund_with_interest"):
                    if k in exp:
                        self.assertEqual(c[k], exp[k], f"{inp_path.name} key={k}")
                self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_h8_belated_guard_exact_boundary(self) -> None:
        base_sum = {"total_income": "800000.00", "assessed_tax": "20000.00", "payments": []}
        timely = ch.run_compliance_stage(
            {"period": {"income_fy": "2025-26", "act": "ITA_1961"}, "filing": {"due_date": "2026-07-31", "filing_date": "2026-07-31"}, "credits": {"tds": "0.00", "tcs": "0.00"}},
            base_sum,
        )
        belated = ch.run_compliance_stage(
            {"period": {"income_fy": "2025-26", "act": "ITA_1961"}, "filing": {"due_date": "2026-07-31", "filing_date": "2026-08-01"}, "credits": {"tds": "0.00", "tcs": "0.00"}},
            base_sum,
        )
        self.assertFalse(timely["suppress_regime_savings_hint"])
        self.assertTrue(belated["suppress_regime_savings_hint"])
        self.assertTrue(belated["belated_return"])


if __name__ == "__main__":
    unittest.main()
