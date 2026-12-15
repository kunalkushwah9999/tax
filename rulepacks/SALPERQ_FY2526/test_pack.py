"""Test suite for SALPERQ_FY2526 (Fraction oracle, hostile, 220+ properties, adapters, params)."""

from __future__ import annotations

import copy
import importlib.util
import json
import random
import sys
import unittest
from fractions import Fraction
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as pq


def _fmt_frac(f: Fraction) -> str:
    cents = f * 100
    num, den = cents.numerator, cents.denominator
    q, r = divmod(num, den)
    if r * 2 >= den:
        q += 1
    return f"{q // 100}.{q % 100:02d}"


def _oracle_perq(doc: dict) -> dict[str, str]:
    emps = doc["perquisites_by_employer"]
    fund_sum = Fraction(0)
    for e in emps:
        fc = e.get("employer_fund_contributions")
        if fc:
            fund_sum += Fraction(fc["rpf"]) + Fraction(fc["nps"]) + Fraction(fc["superannuation"])
    fund_tax = max(Fraction(0), fund_sum - Fraction(750000))

    gift_nc_sum = Fraction(0)
    gift_c_sum = Fraction(0)
    for e in emps:
        gv = e.get("gift_vouchers")
        if gv:
            gift_nc_sum += Fraction(gv["non_cash_gift_value"])
            gift_c_sum += Fraction(gv["cash_gift_value"])
    gift_nc_tax = gift_nc_sum if gift_nc_sum > Fraction(5000) else Fraction(0)

    meal_old = Fraction(0)
    meal_new = Fraction(0)
    for e in emps:
        fm = e.get("free_meals")
        if fm and not fm["is_tea_snacks_or_remote"]:
            cost = Fraction(fm["employer_cost_total"])
            rec = Fraction(fm["employee_recovered"])
            if cost > 0:
                meal_old += max(Fraction(0), cost - Fraction(fm["meal_count"]) * Fraction(50) - rec)
                meal_new += max(Fraction(0), cost - rec)

    regs = ("NEW", "OLD") if doc["regime"] == "DUAL" else (doc["regime"],)
    return {
        reg: _fmt_frac(fund_tax + gift_nc_tax + gift_c_sum + (meal_new if reg == "NEW" else meal_old))
        for reg in regs
    }


class TestSalPerqFy2526(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.vdir = PACK_DIR / "examples" / "valid"
        self.idir = PACK_DIR / "examples" / "invalid"

    def test_valid_examples_and_fraction_oracle(self) -> None:
        files = sorted(self.vdir.glob("*.json"))
        self.assertGreaterEqual(len(files), 14)
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                out = pq.run_json(raw)
                self.assertIn(out["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))
                if out["status"] == "CALCULATED_UNAPPROVED":
                    for k, v in out["results"]["claims"].items():
                        self.assertIs(v, False)
                    doc = json.loads(raw.decode("utf-8"))
                    want = _oracle_perq(doc)
                    for reg, val_str in want.items():
                        got = out["results"]["by_regime"][reg]
                        self.assertEqual(got["total_taxable_perquisites"], val_str)
                        emp_sum = sum((Fraction(r["taxable_perquisite"]) for r in got["salary_by_employer"]), Fraction(0))
                        self.assertEqual(_fmt_frac(emp_sum), val_str)
                else:
                    for k, v in out["scope_blocked"]["claims"].items():
                        self.assertIs(v, False)

    def test_invalid_examples_rejected(self) -> None:
        files = sorted(self.idir.glob("*.json"))
        self.assertGreaterEqual(len(files), 12)
        expected = {
            "I01_wrong_period.json": "PERIOD_NOT_SUPPORTED",
            "I02_wrong_act.json": "ACT_NOT_SUPPORTED",
            "I03_bad_regime.json": "BAD_REGIME",
            "I04_duplicate_employer_id.json": "DUPLICATE_EMPLOYER_ID",
            "I05_meal_recovery_exceeds_cost.json": "INCONSISTENT_MEAL_RECOVERY",
            "I06_negative_gift_money.json": "BAD_MONEY",
            "I07_unicode_digits_fund.json": "BAD_MONEY",
            "I08_unknown_top_field.json": "UNKNOWN_FIELD",
            "I09_missing_perquisites_list.json": "MISSING_FIELD",
            "I10_bool_meal_count.json": "BAD_INT",
            "I11_empty_employer_id.json": "BAD_EMPLOYER_ID",
            "I12_too_many_employers_21.json": "ARRAY_BOUNDS",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                out = pq.run_json(fp.read_bytes())
                self.assertEqual(out["status"], "INPUT_REJECTED", msg=fp.name)
                self.assertEqual(out["results"]["error"]["code"], expected[fp.name])
                for ck, cv in out["results"]["claims"].items():
                    self.assertIs(cv, False)

    def test_scenarios(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(scenarios), 16)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                out = pq.run_json((PACK_DIR / sc["file"]).read_bytes())
                self.assertEqual(out["status"], sc["expect_status"])
                if sc["expect_status"] == "CALCULATED_UNAPPROVED":
                    for reg, tot_val in sc["expected_total"].items():
                        rblock = out["results"]["by_regime"][reg]
                        self.assertEqual(rblock["total_taxable_perquisites"], tot_val)
                    for reg, alt_val in sc.get("expected_alt", {}).items():
                        rblock = out["results"]["by_regime"][reg]
                        self.assertTrue(rblock["order_dependent"])
                        self.assertEqual(rblock["alternative_total"], alt_val)
                elif sc["expect_status"] == "SCOPE_BLOCKED":
                    self.assertEqual(out["scope_blocked"]["code"], sc["expected_block_code"])
                elif sc["expect_status"] == "INPUT_REJECTED":
                    self.assertEqual(out["results"]["error"]["code"], sc["expected_error"])

    def test_scope_blocks_exact_codes_and_names(self) -> None:
        esop_via_list = pq.run({"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": [{"id": "E1", "other_perquisites": ["rsu_vest"]}]})
        self.assertEqual(esop_via_list["status"], "SCOPE_BLOCKED")
        self.assertEqual(esop_via_list["scope_blocked"]["code"], "ESOP_RSU_USE_ESOP_PACK")

        other = pq.run({"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "perquisites_by_employer": [{"id": "E1", "other_perquisites": ["club_membership"]}]})
        self.assertEqual(other["status"], "SCOPE_BLOCKED")
        self.assertEqual(other["scope_blocked"]["code"], "PERQUISITE_NOT_MODELLED")
        self.assertIn("club_membership", other["workings"][0]["text"])

    def test_hostile_inputs(self) -> None:
        vbytes = (self.vdir / "V11_mixed_three_perks_with_base_salary.json").read_bytes()
        for label, payload, code in (
            ("bom", b"\xef\xbb\xbf" + vbytes, "BAD_JSON"),
            ("str_bom", "\ufeff" + vbytes.decode("utf-8"), "BAD_JSON"),
            ("dup_key", b'{"period":"FY2025-26","period":"FY2025-26"}', "DUPLICATE_KEY"),
            ("float_json", vbytes.replace(b'"600000.00"', b"600000.5"), "BAD_NUMBER"),
            ("nan_json", b'{"a":NaN}', "BAD_NUMBER"),
            ("oversize", b" " * (pq.PARAMS["max_json_bytes"] + 1), "BODY_TOO_LARGE"),
            ("deep", '{"a":' * 18 + "1" + "}" * 18, "BAD_JSON"),
        ):
            with self.subTest(raw=label):
                out = pq.run_json(payload)
                self.assertEqual(out["status"], "INPUT_REJECTED")
                self.assertEqual(out["results"]["error"]["code"], code)

        cyc: dict = {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": []}
        cyc["self_ref"] = cyc
        huge = "9" * 10000 + ".00"
        for name, bad_doc in (
            ("non_dict", ["bad"]),
            ("cyclic", cyc),
            ("python_float", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": [{"id": "E1", "base_salary_before_perquisites": float("10.5")}]}),  # not money
            ("newline", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": [{"id": "E1", "gift_vouchers": {"non_cash_gift_value": "10.00\n", "cash_gift_value": "0.00"}}]}),
            ("leading_zero", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": [{"id": "E1", "gift_vouchers": {"non_cash_gift_value": "010.00", "cash_gift_value": "0.00"}}]}),
            ("huge", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": [{"id": "E1", "gift_vouchers": {"non_cash_gift_value": huge, "cash_gift_value": "0.00"}}]}),
            ("arabic_unicode", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": [{"id": "E1", "gift_vouchers": {"non_cash_gift_value": "\u0665\u0660\u0660.\u0660\u0660", "cash_gift_value": "0.00"}}]}),
            ("negative_zero", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "perquisites_by_employer": [{"id": "E1", "gift_vouchers": {"non_cash_gift_value": "-0.00", "cash_gift_value": "0.00"}}]}),
        ):
            with self.subTest(py=name):
                out = pq.run(bad_doc)
                self.assertEqual(out["status"], "INPUT_REJECTED")

    def test_missing_parameter_fails_closed(self) -> None:
        doc = json.loads((self.vdir / "V11_mixed_three_perks_with_base_salary.json").read_text(encoding="utf-8"))
        sample_ri = {
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1985-05-01"},
            "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        }
        res_ok = pq.run(doc)
        ici_keys = {"fy_end_month", "fy_end_day", "senior_age_threshold", "super_senior_age_threshold"}
        for key in sorted(pq.PARAMS):
            with self.subTest(missing=key):
                broken = dict(pq.PARAMS)
                del broken[key]
                if key == "max_json_bytes":
                    out = pq.run_json(json.dumps(doc), params=broken)
                    self.assertEqual(out["status"], "INPUT_REJECTED")
                    self.assertEqual(out["results"]["error"]["code"], "MISSING_PARAMETER")
                elif key in ici_keys:
                    with self.assertRaises(pq.PackInputError) as cm:
                        pq.to_ici_part(res_ok, return_input=sample_ri, params=broken)
                    self.assertEqual(cm.exception.code, "MISSING_PARAMETER")
                else:
                    out = pq.run(doc, params=broken)
                    self.assertEqual(out["status"], "INPUT_REJECTED")
                    self.assertEqual(out["results"]["error"]["code"], "MISSING_PARAMETER")

    def test_seeded_properties_and_oracle(self) -> None:
        rng = random.Random(12345)
        for trial in range(220):
            n_emp = rng.randint(0, 4)
            emps = []
            for i in range(n_emp):
                base_p = rng.randint(0, 200000000)
                rpf_p = rng.randint(0, 50000000)
                nps_p = rng.randint(0, 50000000)
                sup_p = rng.randint(0, 20000000)
                mcnt = rng.randint(0, 400)
                mcost = rng.randint(0, 5000000)
                mrec = rng.randint(0, mcost)
                g_nc = rng.randint(0, 1500000)
                g_c = rng.randint(0, 500000)
                emps.append(
                    {
                        "id": f"E_{i}",
                        "base_salary_before_perquisites": f"{base_p // 100}.{base_p % 100:02d}",
                        "employer_fund_contributions": {
                            "rpf": f"{rpf_p // 100}.{rpf_p % 100:02d}",
                            "nps": f"{nps_p // 100}.{nps_p % 100:02d}",
                            "superannuation": f"{sup_p // 100}.{sup_p % 100:02d}",
                        },
                        "free_meals": {
                            "meal_count": mcnt,
                            "employer_cost_total": f"{mcost // 100}.{mcost % 100:02d}",
                            "employee_recovered": f"{mrec // 100}.{mrec % 100:02d}",
                            "is_tea_snacks_or_remote": (trial % 5 == 0),
                        },
                        "gift_vouchers": {
                            "non_cash_gift_value": f"{g_nc // 100}.{g_nc % 100:02d}",
                            "cash_gift_value": f"{g_c // 100}.{g_c % 100:02d}",
                        },
                    }
                )
            doc = {"period": "FY2025-26", "act": "ITA_1961", "regime": "DUAL", "perquisites_by_employer": emps}
            out1 = pq.run(doc)
            out2 = pq.run_json(json.dumps(doc))
            self.assertEqual(out1, out2)
            self.assertEqual(out1["status"], "CALCULATED_UNAPPROVED")
            want = _oracle_perq(doc)
            for reg in ("NEW", "OLD"):
                rb = out1["results"]["by_regime"][reg]
                self.assertEqual(rb["total_taxable_perquisites"], want[reg])
                self.assertGreaterEqual(Fraction(rb["total_taxable_perquisites"]), Fraction(0))
                emp_sum = sum((Fraction(r["taxable_perquisite"]) for r in rb["salary_by_employer"]), Fraction(0))
                self.assertEqual(_fmt_frac(emp_sum), want[reg])
            # Total invariance under employer reversal & monotonicity on cash gift addition
            if emps:
                rev = copy.deepcopy(doc)
                rev["perquisites_by_employer"].reverse()
                out_rev = pq.run(rev)
                self.assertEqual(out_rev["results"]["by_regime"]["NEW"]["total_taxable_perquisites"], out1["results"]["by_regime"]["NEW"]["total_taxable_perquisites"])
                self.assertEqual(out_rev["results"]["by_regime"]["OLD"]["total_taxable_perquisites"], out1["results"]["by_regime"]["OLD"]["total_taxable_perquisites"])
                hi = copy.deepcopy(doc)
                c0 = Fraction(hi["perquisites_by_employer"][0]["gift_vouchers"]["cash_gift_value"]) + Fraction(1000)
                hi["perquisites_by_employer"][0]["gift_vouchers"]["cash_gift_value"] = _fmt_frac(c0)
                out_hi = pq.run(hi)
                self.assertGreater(Fraction(out_hi["results"]["by_regime"]["OLD"]["total_taxable_perquisites"]), Fraction(out1["results"]["by_regime"]["OLD"]["total_taxable_perquisites"]))

    def test_params_and_adapters(self) -> None:
        raw_params = json.loads((PACK_DIR / "params" / "FY2025-26.json").read_text(encoding="utf-8"))
        allowed_levels = {"PRIMARY_TEXT_READ", "EXCERPT", "SECONDARY_SOURCE", "OFFICIAL_SUMMARY_READ", "MEMORY_ONLY", "NEEDS_VERIFICATION"}
        for spec in raw_params["parameters"].values():
            self.assertIn(spec["reading_level"], allowed_levels)

        sample_ri = {
            "return_input_version": "1.0",
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1960-04-01"},
            "regime": "BOTH",
            "salary_by_employer": [
                {"id": "E1", "gross_salary_before_standard_deduction": "1200000.00", "employer_nps_80ccd2": "800000.00"}
            ],
            "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
            "screening": {"deferred_esop_tax": False},
        }
        adapted = pq.from_return_input(sample_ri)
        out = pq.run(adapted)
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["results"]["by_regime"]["NEW"]["total_taxable_perquisites"], "50000.00")
        ici_frag = pq.to_ici_part(out)
        self.assertEqual(ici_frag["by_regime"]["OLD"]["heads"]["salary"]["net"], "50000.00")

        # Validate full ICI output against frozen ICI_0_1 when present in repo
        repo_root = PACK_DIR.parent.parent
        ici_path = repo_root / "rulepacks" / "_contracts" / "ICI_0_1" / "reference_model.py"
        ri_dir = repo_root / "rulepacks" / "_contracts" / "RETURN_INPUT_V1" / "examples" / "valid"
        if ici_path.is_file() and ri_dir.is_dir():
            spec = importlib.util.spec_from_file_location("frozen_ici_perq", ici_path)
            assert spec is not None and spec.loader is not None
            ici_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(ici_mod)
            for fn in ("V01_zero_confirmed.json", "V02_new_salary_12l.json", "V03_multi_employer_salary_opts.json"):
                ri_doc = json.loads((ri_dir / fn).read_text(encoding="utf-8"))
                p_out = pq.run(pq.from_return_input(ri_doc))
                self.assertEqual(p_out["status"], "CALCULATED_UNAPPROVED")
                ici_doc = pq.to_ici_part(p_out, return_input=ri_doc)
                self.assertTrue(ici_mod.compute(ici_doc)["results"]["valid"], msg=fn)
            # Standalone ESOP screening routes safely to ESOP_RSU_USE_ESOP_PACK
            ri_esop = copy.deepcopy(sample_ri)
            ri_esop["screening"]["deferred_esop_tax"] = True
            esop_out = pq.run(pq.from_return_input(ri_esop))
            self.assertEqual(esop_out["status"], "SCOPE_BLOCKED")
            self.assertEqual(esop_out["scope_blocked"]["code"], "ESOP_RSU_USE_ESOP_PACK")


if __name__ == "__main__":
    unittest.main()
