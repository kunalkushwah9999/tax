"""Tests for WP A09 capital-gains family orchestrator hook."""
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

import capital_gains_pipeline as cgp  # noqa: E402


def _fixture(pack_id: str, name: str) -> dict:
    p = REPO_ROOT / "rulepacks" / pack_id / "examples" / "valid" / name
    return json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal)


def _base_ri(**screening_overrides: bool) -> dict:
    scr = {
        "capital_gains": False,
        "vda_income": False,
        "brought_forward_losses": False,
        "deferred_esop_tax": False,
    }
    scr.update(screening_overrides)
    return {
        "period": {"income_fy": "2025-26", "act": "ITA_1961"},
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR"},
        "screening": scr,
    }


class TestCapitalGainsPipeline(unittest.TestCase):
    def test_empty_no_cg_returns_zero_draft(self) -> None:
        out = cgp.run_capital_gains_family(_base_ri(), {})
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["ici_capital_gains"], {"normal_rate": "0.00", "special": []})
        self.assertEqual(out["carry_forward_out"], {"STCL": "0.00", "LTCL": "0.00"})
        self.assertTrue(out["draft_only"])
        self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_fail_closed_missing_details_never_guess_zero(self) -> None:
        r_cg = cgp.run_capital_gains_family(_base_ri(capital_gains=True), {})
        self.assertEqual(r_cg["status"], "SCOPE_BLOCKED")
        self.assertEqual(r_cg["blocking_reasons"][0]["code"], "CAPITAL_GAINS_DETAILS_MISSING")

        r_vda = cgp.run_capital_gains_family(_base_ri(vda_income=True), {})
        self.assertEqual(r_vda["status"], "SCOPE_BLOCKED")
        self.assertEqual(r_vda["blocking_reasons"][0]["code"], "VDA_LEDGER_MISSING")

        r_bf = cgp.run_capital_gains_family(_base_ri(brought_forward_losses=True), {})
        self.assertEqual(r_bf["status"], "SCOPE_BLOCKED")
        self.assertEqual(r_bf["blocking_reasons"][0]["code"], "BFCL_SCHEDULE_MISSING")

    def test_fail_closed_startup_esop_deferral_s192_1c(self) -> None:
        out = cgp.run_capital_gains_family(
            _base_ri(capital_gains=True, deferred_esop_tax=True),
            {"esop_rsu": _fixture("ESOP_RSU_FY2526", "V02_exercise_only_salary_perquisite.json")},
        )
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertEqual(out["blocking_reasons"][0]["code"], "STARTUP_DEFERRAL_NOT_MODELLED")

    def test_chained_lotmatch_to_cg(self) -> None:
        lm = _fixture("LOTMATCH_FY2526", "V02_partial_fifo_expenses.json")
        out = cgp.run_capital_gains_family(_base_ri(capital_gains=True), {"lotmatch": lm})
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertIn("LOTMATCH_FY2526", out["stages"])
        self.assertIn("CG_FY2526", out["stages"])
        self.assertEqual(
            out["ici_capital_gains"],
            out["stages"]["CG_FY2526"]["results"]["ici_capital_gains"],
        )

    def test_each_pack_fixture_family_35_scenarios(self) -> None:
        matrix = [
            ("lotmatch", "LOTMATCH_FY2526", [
                "V01_empty_schedule.json",
                "V02_partial_fifo_expenses.json",
                "V03_many_lots_one_sale_one_lot_many_sales.json",
                "V04_exact_12m_short.json",
                "V05_12m_plus_1d_long.json",
            ]),
            ("cg_rows", "CG_FY2526", [
                "V01_all_zero.json",
                "V02_stcg_111a_basic.json",
                "V03_ltcg_112a_exact_threshold_125k.json",
                "V04_ltcg_112a_threshold_plus_one_paisa.json",
                "V05_ltcg_112_indexed_option.json",
            ]),
            ("properties", "CG_PROPERTY_FY2526", [
                "V01_empty.json",
                "V02_short_term_property.json",
                "V03_50c_exact_110_percent.json",
                "V04_50c_exceeds_110_percent.json",
                "V05_pre_2001_fmv_capped_sdv.json",
            ]),
            ("brought_forward_losses", "BFCL_FY2526", [
                "V01_empty.json",
                "V02_stcl_offsets_stcg_and_ltcg.json",
                "V03_ltcl_only_ltcg.json",
                "V04_fifo_oldest_ay_first.json",
                "V05_year8_partial_expires.json",
            ]),
            ("exemptions", "CG_EXEMPT_FY2526", [
                "V01_empty.json",
                "V02_s54_partial_purchase.json",
                "V03_s54_10cr_cap.json",
                "V04_s54_timely_cgas.json",
                "V06_s54_two_houses_within_2cr.json",
            ]),
            ("vda", "VDA_FY2526", [
                "V01_empty.json",
                "V02_single_profitable_btc.json",
                "V03_loss_transfer_does_not_offset_gain.json",
                "V04_same_coin_same_day_non_netting.json",
                "V05_disallowed_expenses_audited.json",
            ]),
            ("esop_rsu", "ESOP_RSU_FY2526", [
                "V01_empty.json",
                "V02_exercise_only_salary_perquisite.json",
                "V03_same_fy_exercise_and_short_sale.json",
                "V04_prior_exercise_long_112a.json",
                "V05_foreign_rsu_18m_short.json",
            ]),
        ]
        for ctx_key, pack_id, files in matrix:
            for fname in files:
                with self.subTest(pack=pack_id, fixture=fname):
                    data = _fixture(pack_id, fname)
                    out = cgp.run_capital_gains_family(_base_ri(), {ctx_key: data})
                    self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", f"{pack_id}/{fname}: {out}")
                    self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_vda_strict_isolation_with_bfcl_and_cg_exempt_and_esop(self) -> None:
        ri = _base_ri(capital_gains=True, vda_income=True, brought_forward_losses=True)
        out = cgp.run_capital_gains_family(
            ri,
            {
                "properties": _fixture("CG_PROPERTY_FY2526", "V02_short_term_property.json"),
                "esop_rsu": _fixture("ESOP_RSU_FY2526", "V02_exercise_only_salary_perquisite.json"),
                "exemptions": _fixture("CG_EXEMPT_FY2526", "V02_s54_partial_purchase.json"),
                "brought_forward_losses": _fixture("BFCL_FY2526", "V02_stcl_offsets_stcg_and_ltcg.json"),
                "vda": _fixture("VDA_FY2526", "V02_single_profitable_btc.json"),
            },
        )
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["salary_perquisite_add"], "60000.00")
        self.assertEqual(out["tds_194s_credit"], "1500.00")
        special_map = {x["bucket"]: x["amount"] for x in out["ici_capital_gains"]["special"]}
        # VDA_115BBH MUST remain 50000.00 untouched by BFCL STCL loss (s.115BBH).
        self.assertEqual(special_map.get("VDA_115BBH"), "50000.00")
        self.assertEqual(special_map.get("LTCG_112A"), "40000.00")

    def test_cg_exempt_applies_to_computed_property_bucket_when_omitted(self) -> None:
        ex_doc = _fixture("CG_EXEMPT_FY2526", "V02_s54_partial_purchase.json")
        # Pass property STCG + explicit exemption doc; check remaining bucket updated
        out = cgp.run_capital_gains_family(
            _base_ri(capital_gains=True),
            {
                "cg_rows": _fixture("CG_FY2526", "V02_stcg_111a_basic.json"),
                "exemptions": ex_doc,
            },
        )
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        special_map = {x["bucket"]: x["amount"] for x in out["ici_capital_gains"]["special"]}
        self.assertEqual(special_map.get("STCG_111A"), "9800.00")
        self.assertEqual(special_map.get("LTCG_112_INDEXED_OPTION"), "500000.00")

    def test_ltcg_112a_exact_threshold_yields_zero_taxable(self) -> None:
        out = cgp.run_capital_gains_family(
            _base_ri(capital_gains=True),
            {"cg_rows": _fixture("CG_FY2526", "V03_ltcg_112a_exact_threshold_125k.json")},
        )
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["ici_capital_gains"], {"normal_rate": "0.00", "special": []})


if __name__ == "__main__":
    unittest.main()
