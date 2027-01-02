"""Phase 1 P0 tax-math regression tests (derived from Indian Income-tax Act, 1961).

Covers:
- Bug 1a: s.87A threshold checks TOTAL income (including CG / special-rate), not normal income.
- Bug 1b: surcharge marginal relief reb_at_k checks total income at K (crossed_thr), not ti_norm_at_k.
- Bug 1c: NEW regime s.87A marginal relief excess uses total income - 12L (cross-checked vs reference_impl).
- Bug 2:  OLD regime s.87A excludes ONLY s.112A tax (s.112A(6)); STCG 111A and LTCG 112 remain eligible.
- Bug 3:  s.80G(5D) disallows cash donations > Rs 2,000 per donation (both per-donation list and legacy scalar).
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "autoca" / "backend"
CPP_DIR = REPO_ROOT / "autoca" / "cpp_engine"
RULEPACK_DIR = REPO_ROOT / "rulepacks" / "LIABILITY_FY2526"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from py_verifier_v2 import compute_independent_py_v2  # noqa: E402

CPP_BIN = CPP_DIR / "tax_engine"
PARAMS_FY2526 = CPP_DIR / "params_fy2526.json"


def _run_cpp(payload: dict, params_path: Path = PARAMS_FY2526, *, allow_error: bool = False) -> dict:
    proc = subprocess.run(
        [str(CPP_BIN), "--params", str(params_path)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=False,
    )
    if not allow_error and proc.returncode != 0:
        raise AssertionError(f"C++ engine exited {proc.returncode}: stdout={proc.stdout!r} stderr={proc.stderr!r}")
    return json.loads(proc.stdout)


def _run_ref_impl_fy2526(
    *,
    regime: str,
    normal_salary_net: str,
    stcg_111a: str = "0.00",
    ltcg_112a_taxable: str = "0.00",
    ltcg_112_no_idx: str = "0.00",
    age_category: str = "BELOW_60",
    dob: str = "1990-01-01",
) -> dict:
    if str(RULEPACK_DIR) not in sys.path:
        sys.path.insert(0, str(RULEPACK_DIR))
    import reference_impl  # type: ignore  # noqa: E402

    special_cg = []
    if stcg_111a != "0.00":
        special_cg.append({"bucket": "STCG_111A", "amount": stcg_111a})
    if ltcg_112a_taxable != "0.00":
        special_cg.append({"bucket": "LTCG_112A", "amount": ltcg_112a_taxable})
    if ltcg_112_no_idx != "0.00":
        special_cg.append({"bucket": "LTCG_112_NO_INDEX", "amount": ltcg_112_no_idx})
    ici = {
        "ici_version": "0.1",
        "period": {
            "act": "ITA_1961",
            "assessment_year": "2026-27",
            "income_fy": "2025-26",
            "tax_year": None,
        },
        "regime": regime,
        "taxpayer": {
            "type": "INDIVIDUAL",
            "residency": "ROR",
            "dob": dob,
            "age_category": age_category,
        },
        "heads": {
            "salary": {"net": normal_salary_net},
            "house_property": {"net": "0.00"},
            "business_profession": {"net": "0.00", "speculative_net": "0.00"},
            "capital_gains": {"normal_rate": "0.00", "special": special_cg},
            "other_sources": {"normal_rate": "0.00", "special": []},
        },
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": {"by_section": {}, "chapter_via_allowed": "0.00"},
        "credits": {
            "tds": "0.00",
            "tcs": "0.00",
            "advance_tax": "0.00",
            "self_assessment_tax": "0.00",
        },
    }
    res = reference_impl.compute(ici)
    if res.get("status") != "CALCULATED_UNAPPROVED":
        raise AssertionError(f"reference_impl blocked/failed: {res}")
    return res["results"][regime]


class TestPhase1P0TaxMath(unittest.TestCase):
    def _assert_claims_false(self, out: dict) -> None:
        claims = out.get("claims") or {}
        for k, v in claims.items():
            self.assertIs(v, False, f"claims.{k} must remain False")

    def _run_both(self, payload: dict, regime: str, period: str = "FY2025-26") -> tuple[dict, dict]:
        cpp_out = _run_cpp(payload)
        py_out = compute_independent_py_v2(payload, period=period)
        self._assert_claims_false(cpp_out)
        self._assert_claims_false(py_out)
        self.assertTrue(cpp_out.get("ok"), f"C++ failed: {cpp_out}")
        return cpp_out["by_regime"][regime], py_out["by_regime"][regime]

    # --- Bug 1a: s.87A threshold uses total income, not normal income ---
    def test_bug1a_new_regime_87a_denied_when_total_income_exceeds_12l(self) -> None:
        # FY2025-26, NEW: gross salary 11,75,000 - 75,000 std ded = 11,00,000 normal
        # + STCG 111A 5,00,000 -> total income 16,00,000 (> 12,00,000 => NO rebate)
        # Normal slab tax (FA2025): 0-4L 0, 4-8L 5%=20,000, 8-11L 10%=30,000 => 50,000
        # STCG 111A @ 20% = 1,00,000; pre-cess = 1,50,000; cess 4% = 6,000; total = 1,56,000
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "1175000.00"}],
            "capital_gains": {"stcg_111a": "500000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "NEW")
        r_ref = _run_ref_impl_fy2526(regime="NEW", normal_salary_net="1100000.00", stcg_111a="500000.00")
        self.assertEqual(r_ref["rebate_87a"], "0.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "156000.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["total_income_rounded"], "1600000.00", name)
            self.assertEqual(r["rebate_87a"], "0.00", name)
            self.assertEqual(r["marginal_relief_87a"], "0.00", name)
            self.assertEqual(r["slab_tax"], "50000.00", name)
            self.assertEqual(r["special_rate_tax"], "100000.00", name)
            self.assertEqual(r["cess"], "6000.00", name)
            self.assertEqual(r["total_tax"], "156000.00", name)

    def test_bug1a_old_regime_87a_denied_when_total_income_exceeds_5l(self) -> None:
        # FY2025-26, OLD: gross salary 4,50,000 - 50,000 std ded = 4,00,000 normal (slab 7,500)
        # + STCG 111A 2,00,000 (tax 40,000) -> total income 6,00,000 (> 5,00,000 => NO rebate)
        # Pre-cess = 47,500; cess 4% = 1,900; total = 49,400
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "450000.00"}],
            "capital_gains": {"stcg_111a": "200000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "OLD")
        r_ref = _run_ref_impl_fy2526(regime="OLD", normal_salary_net="400000.00", stcg_111a="200000.00")
        self.assertEqual(r_ref["rebate_87a"], "0.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "49400.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["total_income_rounded"], "600000.00", name)
            self.assertEqual(r["rebate_87a"], "0.00", name)
            self.assertEqual(r["total_tax"], "49400.00", name)

    # --- Bug 1b: surcharge marginal relief reb_at_k checks total income at K ---
    def test_bug1b_surcharge_mr_reb_at_k_new_regime(self) -> None:
        # FY2025-26, NEW: gross salary 8,75,000 -> normal 8,00,000 (slab 20,000)
        # + STCG 111A 43,00,000 (tax 8,60,000) -> total income 51,00,000 (> 50L)
        # Raw surcharge 10% = 88,000; total_with_sc = 9,68,000
        # At K=50L (excess 1L cut from normal): ti_norm_k=7L (slab 15,000), reb_at_k=0 (50L > 12L!)
        # cap_allowed = 15,000 + 8,60,000 + 1,00,000 = 9,75,000 >= 9,68,000 => MR = 0, SC = 88,000
        # Cess 4% of 9,68,000 = 38,720; total = 10,06,720
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "875000.00"}],
            "capital_gains": {"stcg_111a": "4300000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "NEW")
        r_ref = _run_ref_impl_fy2526(regime="NEW", normal_salary_net="800000.00", stcg_111a="4300000.00")
        self.assertEqual(r_ref["surcharge"], "88000.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "1006720.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["surcharge"], "88000.00", name)
            self.assertEqual(r["cess"], "38720.00", name)
            self.assertEqual(r["total_tax"], "1006720.00", name)

    def test_bug1b_surcharge_mr_reb_at_k_old_regime(self) -> None:
        # FY2025-26, OLD: gross salary 4,50,000 -> normal 4,00,000 (slab 7,500)
        # + STCG 111A 46,10,000 (tax 9,22,000) -> total income 50,10,000 (> 50L)
        # Raw surcharge 10% = 92,950; total_with_sc = 10,22,450
        # At K=50L (excess 10k cut from normal): ti_norm_k=3,90,000 (slab 7,000), reb_at_k=0 (50L > 5L!)
        # cap_allowed = 7,000 + 9,22,000 + 10,000 = 9,39,000 => MR = 83,450, SC = 9,500
        # Cess 4% of 9,39,000 = 37,560; total = 9,76,560
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "450000.00"}],
            "capital_gains": {"stcg_111a": "4610000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "OLD")
        r_ref = _run_ref_impl_fy2526(regime="OLD", normal_salary_net="400000.00", stcg_111a="4610000.00")
        self.assertEqual(r_ref["surcharge"], "9500.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "976560.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["surcharge"], "9500.00", name)
            self.assertEqual(r["cess"], "37560.00", name)
            self.assertEqual(r["total_tax"], "976560.00", name)

    def test_bug1b_surcharge_mr_reb_at_k_isolated_ti_norm_12l(self) -> None:
        # Isolates reb_at_k even AFTER Bug 1a is fixed:
        # FY2025-26, NEW: gross salary 12,85,000 -> normal 12,10,000 (>12L, slab 61,500)
        # + STCG 111A 38,00,000 (tax 7,60,000) -> TI 50,10,000 (>50L)
        # Raw surcharge 10% = 82,150; total_with_sc = 9,03,650
        # At K=50L (excess 10k cut from normal): ti_norm_k=12,00,000 (<=12L!, slab 60,000)
        # Buggy reb_at_k gives 60,000 rebate at K=50L; correct reb_at_k=0 (50L > 12L!)
        # cap_allowed = 60,000 + 7,60,000 + 10,000 = 8,30,000 => MR = 73,650, SC = 8,500
        # Cess 4% of 8,30,000 = 33,200; total = 8,63,200
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "1285000.00"}],
            "capital_gains": {"stcg_111a": "3800000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "NEW")
        r_ref = _run_ref_impl_fy2526(regime="NEW", normal_salary_net="1210000.00", stcg_111a="3800000.00")
        self.assertEqual(r_ref["surcharge"], "8500.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "863200.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["surcharge"], "8500.00", name)
            self.assertEqual(r["cess"], "33200.00", name)
            self.assertEqual(r["total_tax"], "863200.00", name)

    # --- Bug 1c: NEW regime 87A MR with special-rate income (cross-checked vs reference_impl) ---
    def test_bug1c_new_regime_87a_mr_excess_uses_total_income(self) -> None:
        # Normal 11,50,000 (slab 55,000) + STCG 111A 60,000 (tax 12,000) -> TI 12,10,000 (excess 10,000)
        # Matches reference_impl: MR = 55,000 - 10,000 = 45,000; tax after MR = 10,000 + 12,000 = 22,000
        # Cess 4% = 880; total = 22,880 (note: NEEDS_VERIFICATION against official ITD calculator)
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "1225000.00"}],
            "capital_gains": {"stcg_111a": "60000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "NEW")
        r_ref = _run_ref_impl_fy2526(regime="NEW", normal_salary_net="1150000.00", stcg_111a="60000.00")
        self.assertEqual(r_ref["marginal_relief"], "45000.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "22880.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["rebate_87a"], "0.00", name)
            self.assertEqual(r["marginal_relief_87a"], "45000.00", name)
            self.assertEqual(r["total_tax"], "22880.00", name)

    def test_bug1c_new_regime_87a_mr_normal_above_12l_plus_stcg(self) -> None:
        # Normal 12,10,000 (slab 61,500) + STCG 111A 40,000 (tax 8,000) -> TI 12,50,000 (excess 50,000)
        # MR = 61,500 - 50,000 = 11,500; tax after MR = 50,000 + 8,000 = 58,000; cess 2,320; total = 60,320
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "1285000.00"}],
            "capital_gains": {"stcg_111a": "40000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "NEW")
        r_ref = _run_ref_impl_fy2526(regime="NEW", normal_salary_net="1210000.00", stcg_111a="40000.00")
        self.assertEqual(r_ref["marginal_relief"], "11500.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "60320.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["marginal_relief_87a"], "11500.00", name)
            self.assertEqual(r["total_tax"], "60320.00", name)

    # --- Bug 2: OLD regime 87A excludes ONLY s.112A tax ---
    def test_bug2_old_regime_87a_applies_to_stcg_111a(self) -> None:
        # FY2025-26, OLD: gross salary 3,50,000 - 50,000 = 3,00,000 (slab 2,500)
        # + STCG 111A 1,50,000 @ 20% = 30,000 -> total income 4,50,000 (<= 5L)
        # Rebate = min(2,500 + 30,000, 12,500) = 12,500; tax = 20,000; cess = 800; total = 20,800
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "350000.00"}],
            "capital_gains": {"stcg_111a": "150000.00"},
        }
        r_cpp, r_py = self._run_both(payload, "OLD")
        r_ref = _run_ref_impl_fy2526(regime="OLD", normal_salary_net="300000.00", stcg_111a="150000.00")
        self.assertEqual(r_ref["rebate_87a"], "12500.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "20800.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["slab_tax"], "2500.00", name)
            self.assertEqual(r["special_rate_tax"], "30000.00", name)
            self.assertEqual(r["rebate_87a"], "12500.00", name)
            self.assertEqual(r["cess"], "800.00", name)
            self.assertEqual(r["total_tax"], "20800.00", name)

    def test_bug2_old_regime_87a_applies_to_ltcg_112_but_excludes_112a(self) -> None:
        # Case A: LTCG 112 (no index) eligible in OLD regime
        # gross salary 3,50,000 -> normal 3,00,000 (slab 2,500) + LTCG 112 1,50,000 (@12.5% = 18,750)
        # TI = 4,50,000 <= 5L -> rebate = min(21,250, 12,500) = 12,500; pre-cess 8,750; cess 350; total = 9,100
        payload_112 = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "350000.00"}],
            "capital_gains": {"ltcg_112_no_index": "150000.00"},
        }
        r_cpp, r_py = self._run_both(payload_112, "OLD")
        r_ref = _run_ref_impl_fy2526(regime="OLD", normal_salary_net="300000.00", ltcg_112_no_idx="150000.00")
        self.assertEqual(r_ref["rebate_87a"], "12500.00")
        self.assertEqual(r_ref["tax_liability_rounded"], "9100.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["rebate_87a"], "12500.00", name)
            self.assertEqual(r["total_tax"], "9100.00", name)

        # Case B: LTCG 112A EXCLUDED per s.112A(6) in OLD regime
        # gross salary 3,00,000 -> normal 2,50,000 (slab 0) + LTCG 112A 2,25,000 (taxable 1,00,000 @12.5% = 12,500)
        # TI = 3,50,000 <= 5L -> rebate base excl. 112A = 0 => rebate 0; cess 500; total = 13,000
        payload_112a = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "300000.00"}],
            "capital_gains": {"ltcg_112a": "225000.00"},
        }
        r_cpp2, r_py2 = self._run_both(payload_112a, "OLD")
        r_ref2 = _run_ref_impl_fy2526(regime="OLD", normal_salary_net="250000.00", ltcg_112a_taxable="100000.00")
        self.assertEqual(r_ref2["rebate_87a"], "0.00")
        self.assertEqual(r_ref2["tax_liability_rounded"], "13000.00")
        for name, r in (("cpp", r_cpp2), ("py", r_py2)):
            self.assertEqual(r["rebate_87a"], "0.00", name)
            self.assertEqual(r["total_tax"], "13000.00", name)

    # --- Bug 3: s.80G(5D) disallows cash donations above Rs 2,000 per donation ---
    def test_bug3_legacy_cash_portion_disallowed(self) -> None:
        # FY2025-26, OLD: gross salary 15,50,000 - 50,000 = 15,00,000
        # 80G_100_unlimited 2,00,000, all cash -> disallowed u/s 80G(5D)
        # Slab tax on 15L (OLD below 60): 12,500 + 1,00,000 + 1,50,000 = 2,62,500; cess 10,500; total = 2,73,000
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "1550000.00"}],
            "deductions": {
                "80G_100_unlimited": "200000.00",
                "80G_cash_portion": "200000.00",
            },
        }
        r_cpp, r_py = self._run_both(payload, "OLD")
        self.assertEqual(r_cpp["deductions_breakdown"]["80G"], "0.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["chapter_via_deductions"], "0.00", name)
            self.assertEqual(r["total_income_rounded"], "1500000.00", name)
            self.assertEqual(r["slab_tax"], "262500.00", name)
            self.assertEqual(r["cess"], "10500.00", name)
            self.assertEqual(r["total_tax"], "273000.00", name)

    def test_bug3_per_donation_list_enforces_2000_cash_limit_per_entry(self) -> None:
        # FY2025-26, OLD: gross salary 15,50,000 -> GTI 15,00,000
        # Donations:
        #  - CASH 2,000.00 -> ALLOWED (<= 2,000)
        #  - CASH 2,001.00 -> DISALLOWED (> 2,000, ENTIRE entry rejected)
        #  - UPI  50,000.00 -> ALLOWED
        # Total 80G = 52,000.00 -> TI = 14,48,000.00
        # Slab tax on 14,48,000 = 12,500 + 1,00,000 + 30% * 4,48,000 (1,34,400) = 2,46,900
        # Cess 4% = 9,876; total_tax = 2,56,776 -> s.288B rounds to 2,56,780.00
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "1550000.00"}],
            "deductions": {
                "80G_donations": [
                    {"bucket": "80G_100_unlimited", "amount": "2000.00", "payment_mode": "CASH"},
                    {"bucket": "80G_100_unlimited", "amount": "2001.00", "payment_mode": "CASH"},
                    {"bucket": "80G_100_unlimited", "amount": "50000.00", "payment_mode": "UPI"},
                ],
            },
        }
        r_cpp, r_py = self._run_both(payload, "OLD")
        self.assertEqual(r_cpp["deductions_breakdown"]["80G"], "52000.00")
        for name, r in (("cpp", r_cpp), ("py", r_py)):
            self.assertEqual(r["chapter_via_deductions"], "52000.00", name)
            self.assertEqual(r["total_income_rounded"], "1448000.00", name)
            self.assertEqual(r["slab_tax"], "246900.00", name)
            self.assertEqual(r["cess"], "9876.00", name)
            self.assertEqual(r["total_tax"], "256780.00", name)

    def test_bug3_per_donation_rejects_bad_mode_or_mixed_legacy(self) -> None:
        bad_mode_payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "1000000.00"}],
            "deductions": {
                "80G_donations": [
                    {"bucket": "80G_100_unlimited", "amount": "5000.00", "payment_mode": "BARTER"},
                ],
            },
        }
        cpp_bad = _run_cpp(bad_mode_payload, allow_error=True)
        self.assertFalse(cpp_bad.get("ok"))
        self.assertIn("payment_mode", cpp_bad.get("error_message", ""))
        with self.assertRaises(ValueError):
            compute_independent_py_v2(bad_mode_payload, period="FY2025-26")

        mixed_payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "1000000.00"}],
            "deductions": {
                "80G_100_unlimited": "10000.00",
                "80G_donations": [
                    {"bucket": "80G_100_unlimited", "amount": "5000.00", "payment_mode": "UPI"},
                ],
            },
        }
        cpp_mix = _run_cpp(mixed_payload, allow_error=True)
        self.assertFalse(cpp_mix.get("ok"))
        self.assertIn("not both", cpp_mix.get("error_message", ""))
        with self.assertRaises(ValueError):
            compute_independent_py_v2(mixed_payload, period="FY2025-26")


if __name__ == "__main__":
    unittest.main(verbosity=2)
