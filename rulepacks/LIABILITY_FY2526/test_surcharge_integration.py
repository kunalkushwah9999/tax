"""Cross-pack read-only integration test between SURCHARGE_FY2526 and LIABILITY_FY2526.

Loads sibling rulepacks/SURCHARGE_FY2526/reference_model.py by explicit file path ONLY
(skips cleanly with visible message when unzipped in an isolated pack directory without siblings).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
SURCHARGE_PATH = PACK_DIR.parent / "SURCHARGE_FY2526" / "reference_model.py"
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as liab_rm  # noqa: E402


def _make_ici(regime: str, salary: str, special_cg: list | None = None, special_os: list | None = None) -> dict:
    return {
        "ici_version": "0.1",
        "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1990-01-31", "age_category": "BELOW_60"},
        "regime": regime,
        "heads": {
            "salary": {"net": salary},
            "house_property": {"net": "0.00"},
            "business_profession": {"net": "0.00", "speculative_net": "0.00"},
            "capital_gains": {"normal_rate": "0.00", "special": special_cg or []},
            "other_sources": {"normal_rate": "0.00", "special": special_os or []},
        },
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": {"chapter_via_allowed": "0.00", "by_section": {}},
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
    }


@unittest.skipUnless(SURCHARGE_PATH.is_file(), "Sibling SURCHARGE_FY2526 absent (isolated zip run); skipping cross-pack test")
class TestLiabilitySurchargeCrossPack(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        spec = importlib.util.spec_from_file_location("sibling_surcharge_ref", SURCHARGE_PATH)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cls.surcharge_mod = mod

    def test_real_surcharge_pack_output_agrees_with_liability_m3_and_passes_through(self) -> None:
        cases = [
            ("50L+1000 NEW", "NEW", "5001000.00", [], [], "0.00"),
            ("1Cr+1000 OLD", "OLD", "10001000.00", [], [], "0.00"),
            ("2Cr+1000 NEW", "NEW", "20001000.00", [], [], "0.00"),
            ("5Cr+1000 OLD", "OLD", "50001000.00", [], [], "0.00"),
            ("5Cr+1000 NEW cap", "NEW", "50001000.00", [], [], "0.00"),
            ("3Cr OLD proviso", "OLD", "15000000.00", [{"bucket": "STCG_111A", "amount": "15000000.00"}], [], "15000000.00"),
            ("6Cr OLD normal+112A", "OLD", "30000000.00", [{"bucket": "LTCG_112A", "amount": "30000000.00"}], [], "30000000.00"),
            ("6Cr OLD VDA uncapped", "OLD", "40000000.00", [{"bucket": "VDA_115BBH", "amount": "20000000.00"}], [], "0.00"),
            ("2Cr+1000 proviso MR", "NEW", "20001000.00", [{"bucket": "LTCG_112A", "amount": "5000000.00"}], [], "5000000.00"),
        ]
        for label, reg, sal, cg, os_sp, cap_inc in cases:
            with self.subTest(case=label):
                ici = _make_ici(reg, sal, cg, os_sp)
                liab_internal = liab_rm.run(ici)
                self.assertEqual(liab_internal["status"], "CALCULATED_UNAPPROVED")
                r = liab_internal["results"][reg]

                spec_tax_by_bucket = {item["bucket"]: item["tax"] for item in r["tax_on_special_rate"]}
                sur_in = {
                    "period": "FY2025-26",
                    "act": "ITA_1961",
                    "regime": reg,
                    "total_income": r["total_income_rounded"],
                    "normal_rate_tax": r["tax_on_normal_income"],
                    "special_rate_tax_by_bucket": spec_tax_by_bucket,
                    "capped_15_income": cap_inc,
                }
                sur_out = self.surcharge_mod.run(sur_in)
                self.assertEqual(sur_out["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(sur_out["results"]["surcharge_amount"], r["surcharge"], f"Mismatch on {label}")

                # Pass the real SURCHARGE_FY2526 output directly through LIABILITY_FY2526
                liab_injected = liab_rm.run(ici, surcharge_result=sur_out)
                self.assertEqual(liab_injected["results"][reg]["tax_liability_rounded"], r["tax_liability_rounded"])
                self.assertEqual(liab_injected["results"][reg]["cess"], r["cess"])
