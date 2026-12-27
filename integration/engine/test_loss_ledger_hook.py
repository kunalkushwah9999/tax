"""Tests for WP A12 multi-year carry-forward loss ledger hook."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import loss_ledger_hook as llh  # noqa: E402


class TestLossLedgerHook(unittest.TestCase):
    def test_three_year_chain_and_8yr_expiry(self) -> None:
        # Year 1 (FY2025-26 / AY2026-27): AY2018-19 STCL of 50000 (year 8 final) + AY2024-25 LTCL of 40000
        y1 = llh.roll_forward_losses(
            [
                {"id": "L18", "loss_ay": "AY2018-19", "loss_type": "STCL", "amount": "50000.00", "filing_timeliness": "ON_TIME"},
                {"id": "L24", "loss_ay": "AY2024-25", "loss_type": "LTCL", "amount": "40000.00", "filing_timeliness": "ON_TIME"},
            ],
            current_fy="FY2025-26",
            current_year_gains={"STCG_111A": "20000.00", "LTCG_112A": "10000.00"},
        )
        self.assertEqual(y1["status"], "CALCULATED_UNAPPROVED", y1)
        self.assertTrue(y1["chain_valid"])
        self.assertEqual(len(y1["chain"]), 1)
        # STCL 50k covers 20k STCG_111A + 10k LTCG_112A -> 20k remaining in AY2018-19 expires after year 8!
        self.assertEqual(y1["after_set_off"]["STCG_111A"], "0.00")
        self.assertEqual(y1["after_set_off"]["LTCG_112A"], "0.00")
        self.assertTrue(all(v is False for v in y1["claims"].values()))

        # Year 2 re-check with expired AY2017-18 loss -> must NOT offset current-year gains
        y2 = llh.roll_forward_losses(
            [
                {"id": "L17_EXP", "loss_ay": "AY2017-18", "loss_type": "STCL", "amount": "90000.00", "filing_timeliness": "ON_TIME"},
            ],
            current_fy="FY2025-26",
            current_year_gains={"STCG_111A": "25000.00"},
            prior_chain=y1["chain"],
        )
        self.assertEqual(y2["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(y2["after_set_off"]["STCG_111A"], "25000.00")
        self.assertEqual(len(y2["chain"]), 2)
        self.assertTrue(y2["chain_valid"])

        # Year 3 belated loss (s.80) produces ORDER_DEPENDENT warning (ADR-011)
        y3 = llh.roll_forward_losses(
            [
                {"id": "L25_BEL", "loss_ay": "AY2025-26", "loss_type": "LTCL", "amount": "30000.00", "filing_timeliness": "BELATED"},
            ],
            current_fy="FY2025-26",
            current_year_gains={"LTCG_112A": "30000.00"},
            prior_chain=y2["chain"],
        )
        self.assertEqual(y3["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(len(y3["chain"]), 3)
        self.assertTrue(any(w.get("code") == "ORDER_DEPENDENT" for w in y3["warnings"]))

    def test_tampered_chain_fails_closed(self) -> None:
        y1 = llh.roll_forward_losses([], current_fy="FY2025-26", current_year_gains={})
        bad_chain = [dict(y1["chain"][0], event={"period": "FY2025-26", "tampered": True})]
        y2 = llh.roll_forward_losses([], current_fy="FY2025-26", current_year_gains={}, prior_chain=bad_chain)
        self.assertEqual(y2["status"], "SCOPE_BLOCKED")
        self.assertEqual(y2["blocking_reasons"][0]["code"], "LEDGER_CHAIN_TAMPERED")

    def test_verify_chain_rejects_broken_link(self) -> None:
        y1 = llh.roll_forward_losses([], current_fy="FY2025-26", current_year_gains={})
        y2 = llh.roll_forward_losses([], current_fy="FY2025-26", current_year_gains={}, prior_chain=y1["chain"])
        broken = [y1["chain"][0], dict(y2["chain"][1], prev_hash="f" * 64)]
        self.assertFalse(llh.verify_ledger_chain(broken))


if __name__ == "__main__":
    unittest.main()
