"""Tests for WP A10 presumptive (PRES) and trader (TRADER) engine hooks."""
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

import business_hooks as bh  # noqa: E402


def _fixture(pack_id: str, name: str) -> dict:
    return json.loads((REPO_ROOT / "rulepacks" / pack_id / "examples" / "valid" / name).read_text(encoding="utf-8"), parse_float=Decimal)


def _ri(business_income: bool = True, regime: str = "BOTH") -> dict:
    return {
        "period": {"income_fy": "2025-26", "act": "ITA_1961"},
        "regime": regime,
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR"},
        "screening": {"business_income": business_income},
    }


class TestBusinessHooks(unittest.TestCase):
    def test_missing_context_fails_closed(self) -> None:
        out = bh.run_business_hooks(_ri(business_income=True))
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertEqual(out["blocking_reasons"][0]["code"], "BUSINESS_DETAILS_MISSING")

    def test_pres_valid_fixtures(self) -> None:
        for fname in (
            "V01_44ad_zero.input.json",
            "V02_44ad_all_digital.input.json",
            "V03_44ad_mixed_old.input.json",
            "V04_44ad_exact_2cr_cash.input.json",
            "V05_44ad_exact_3cr_5pct_cash.input.json",
            "V06_44ad_higher_declared_dual.input.json",
        ):
            with self.subTest(fixture=fname):
                ctx = _fixture("PRES_FY2526", fname)
                out = bh.run_business_hooks(_ri(True, ctx.get("regime", "NEW")), pres_context=ctx)
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
                self.assertIn("PRESUMPTIVE_44AD", out["flags"])
                self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_trader_valid_fixtures_and_audit_trigger(self) -> None:
        for fname in (
            "V01_zero_trades.input.json",
            "V02_futures_profit_expenses.input.json",
            "V03_futures_net_loss.input.json",
            "V04_mixed_fno_gain_intra_loss.input.json",
            "V05_mixed_fno_loss_intra_gain.input.json",
        ):
            with self.subTest(fixture=fname):
                ctx = _fixture("TRADER_FY2526", fname)
                out = bh.run_business_hooks(_ri(True, ctx.get("regime", "NEW")), trader_context=ctx)
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
                self.assertTrue(all(v is False for v in out["claims"].values()))

        # Trigger s.44AB tax audit -> CA_REQUIRED_BY_LAW feed
        audit_ctx = {
            "fno_trades": [{"id": "BIG1", "instrument": "FUTURES", "pnl": "12000000.00"}],
            "cash_receipts_exceed_5pct": True,
        }
        a_out = bh.run_business_hooks(_ri(True, "NEW"), trader_context=audit_ctx)
        self.assertEqual(a_out["status"], "CALCULATED_UNAPPROVED")
        self.assertIn("TAX_AUDIT_44AB_REQUIRED", a_out["ca_required_by_law_reasons"])

    def test_combined_pres_and_trader_sums_business_net(self) -> None:
        p_ctx = _fixture("PRES_FY2526", "V02_44ad_all_digital.input.json")
        t_ctx = _fixture("TRADER_FY2526", "V02_futures_profit_expenses.input.json")
        out = bh.run_business_hooks(_ri(True, "BOTH"), pres_context=p_ctx, trader_context=t_ctx)
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        # 60000.00 + 140000.00 = 200000.00
        self.assertEqual(out["business_net"], "200000.00")


if __name__ == "__main__":
    unittest.main()
