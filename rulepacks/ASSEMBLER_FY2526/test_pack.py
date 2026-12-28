"""Comprehensive unittest suite for ASSEMBLER_FY2526 (offline, stdlib only)."""
from __future__ import annotations

import copy
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import random
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
ROOT = PACK_DIR.parent.parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as asm  # noqa: E402


def _fraction_tax_new_fy2526(gross_sal: int, age_cat: str = "BELOW_60") -> Decimal:
    """Independent Fraction oracle for FY2025-26 NEW regime salaried income (0..50L)."""
    del age_cat  # NEW regime slabs do not depend on age
    std_ded = min(gross_sal, 75000)
    ti_raw = max(0, gross_sal - std_ded)
    ti = ((ti_raw + 5) // 10) * 10  # s.288A nearest 10 (half-up for integers ending in 5)
    # Wait: let's use exact Fraction nearest-10 half-up
    ti = int((Fraction(ti_raw, 10) + Fraction(1, 2)).__floor__()) * 10
    slabs = (
        (0, 400000, Fraction(0, 100)),
        (400000, 800000, Fraction(5, 100)),
        (800000, 1200000, Fraction(10, 100)),
        (1200000, 1600000, Fraction(15, 100)),
        (1600000, 2000000, Fraction(20, 100)),
        (2000000, 2400000, Fraction(25, 100)),
        (2400000, 10000000, Fraction(30, 100)),
    )
    tax = Fraction(0)
    for lo, hi, rate in slabs:
        if ti > lo:
            tax += Fraction(min(ti, hi) - lo) * rate
    if ti <= 1200000:
        rebate = min(tax, Fraction(60000))
        after_reb = tax - rebate
    else:
        excess = Fraction(ti - 1200000)
        after_reb = min(tax, excess)
    total = after_reb * Fraction(104, 100)
    rounded = int((total / 10 + Fraction(1, 2)).__floor__()) * 10
    return Decimal(f"{rounded}.00")


import re as _re


class AssemblerPackTests(unittest.TestCase):
    """Tests for ASSEMBLER_FY2526 pipeline composition, contracts, golden corpus, and adversarial robustness."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.golden = json.loads((ROOT / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"), parse_float=Decimal)
        cls.itr_cases = json.loads((ROOT / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").read_text(encoding="utf-8"), parse_float=Decimal)
        cls.mods = asm._mods()

    def _assert_cr_valid(self, res: dict) -> None:
        ok, errs, _ = self.mods["compute_result"].validate(res)
        self.assertTrue(ok, msg=f"COMPUTE_RESULT_V1 invalid: {errs}")
        for k, v in res["claims"].items():
            self.assertIs(v, False, msg=f"Claim flag {k} must be False")
        oa = asm.to_openapi_envelope(res)
        self.assertEqual(oa["status"], res["status"])
        self.assertEqual(oa["claims"], {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False})

    def test_valid_examples_all_pass(self) -> None:
        valid_files = sorted((PACK_DIR / "examples" / "valid").glob("*.json"))
        self.assertGreaterEqual(len(valid_files), 12)
        for path in valid_files:
            raw = path.read_bytes()
            res = asm.run_json(raw)
            if "_scope_blocked" in path.name:
                self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=path.name)
            else:
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED", msg=f"{path.name} -> {res.get('scope_blocked')}")
            self._assert_cr_valid(res)

    def test_invalid_examples_all_rejected(self) -> None:
        invalid_files = sorted((PACK_DIR / "examples" / "invalid").glob("*.json"))
        self.assertGreaterEqual(len(invalid_files), 10)
        for path in invalid_files:
            res = asm.run_json(path.read_bytes())
            self.assertEqual(res["status"], "INPUT_REJECTED", msg=path.name)

    def test_all_16_hand_derived_scenarios(self) -> None:
        scen = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"), parse_float=Decimal)
        self.assertGreaterEqual(len(scen["vectors"]), 16)
        cases = {c["case_id"]: c for c in self.golden["cases"]}

        # G04, G09, G10, G12, G14, G17, G18, G19, G21, G23, G25, G26..G29, G30
        checks = {
            "V-ASM-01": ("G04", "NEW", {"total_tax": "0.00", "gross_total_income": "1200000.00"}),
            "V-ASM-02": ("G09", "NEW", {"total_tax": "73400.00", "marginal_relief": "7.00"}),
            "V-ASM-03": ("G10", "NEW", {"total_tax": "73410.00", "marginal_relief": "0.00"}),
            "V-ASM-04": ("G12", "OLD", {"total_tax": "13000.00", "total_income_rounded": "500010.00"}),
            "V-ASM-05": ("G14", "NEW", {"total_tax": "0.00", "gross_total_income": "500000.00"}),
            "V-ASM-06": ("G17", "OLD", {"total_tax": "34840.00", "chapter_via_deductions": "10000.00"}),
            "V-ASM-07": ("G18", "OLD", {"total_tax": "0.00", "chapter_via_deductions": "50000.00"}),
            "V-ASM-08": ("G19", "OLD", {"total_tax": "20800.00", "chapter_via_deductions": "50000.00"}),
            "V-ASM-09": ("G21", "OLD", {"total_tax": "10400.00", "chapter_via_deductions": "50000.00"}),
            "V-ASM-10": ("G23", "NEW", {"total_tax": "0.00", "gross_total_income": "565000.00"}),
        }
        for vec in scen["vectors"]:
            vid = vec["id"]
            if vid in checks:
                cid, reg, fields = checks[vid]
                r = asm.run_golden_case(cases[cid])
                self.assertEqual(r["status"], vec["expected_status"])
                for fk, fv in fields.items():
                    self.assertEqual(r["by_regime"][reg][fk], fv, msg=f"{vid} ({cid}) {fk}")
            elif vid == "V-ASM-11":
                r = asm.run_golden_case(cases["G25"])
                self.assertEqual(r["status"], vec["expected_status"])
                self.assertEqual(r["by_regime"]["NEW"]["total_tax"], vec["expected_total_tax"])
                self.assertEqual(r["by_regime"]["NEW"]["surcharge"], vec["expected_surcharge"])
            elif vid == "V-ASM-12":
                expected_sb = {
                    "G26": "RESIDENCY_NOT_SUPPORTED",
                    "G27": "PRODUCT_SCOPE_UNSUPPORTED",
                    "G28": "ITR1_INELIGIBLE",
                    "G29": "INFORMATION_REQUIRED",
                }
                for cid, scode in expected_sb.items():
                    r = asm.run_golden_case(cases[cid])
                    self.assertEqual(r["status"], "SCOPE_BLOCKED")
                    self.assertIn(scode, [x["code"] for x in r["scope_blocked"]])
            elif vid == "V-ASM-13":
                r = asm.run_golden_case(cases["G30"])
                self.assertEqual(r["status"], "CALCULATED_UNAPPROVED")
                self.assertFalse(r["inputs_complete"])
                self.assertEqual(r["by_regime"]["NEW"]["total_tax"], vec["expected_new_tax"])
                self.assertEqual(r["by_regime"]["OLD"]["total_tax"], vec["expected_old_tax"])
                self.assertTrue(r["comparison"]["recommendation_suppressed"])
            elif vid == "V-ASM-14":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V03_belated_r16_suppressed.json").read_bytes())
                self.assertEqual(r["filing_timeliness"], "BELATED")
                self.assertTrue(r["comparison"]["recommendation_suppressed"])
                self.assertEqual(r["comparison"]["suppression_reason"], "BELATED_REGIME_CHOICE_NEEDS_CA")
                self.assertIsNone(r["comparison"]["cheaper_regime"])
                self.assertIsNone(r["comparison"]["difference_rupees"])
            elif vid == "V-ASM-15":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V08_order_dependent_80g_80gg_adr011.json").read_bytes())
                self.assertEqual(r["by_regime"]["OLD"]["total_tax"], vec["expected_total_tax"])
                self.assertEqual(len(r["open_questions"]), 1)
                self.assertEqual(r["open_questions"][0]["amount_used"], vec["expected_total_tax"])
                self.assertEqual(r["open_questions"][0]["alternative_amount"], vec["expected_alternative_tax"])
            elif vid == "V-ASM-16":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V05_hp_let_out_loss_setoff_cf.json").read_bytes())
                self.assertEqual(r["by_regime"]["NEW"]["gross_total_income"], vec["expected_new_gti"])
                self.assertEqual(r["by_regime"]["OLD"]["gross_total_income"], vec["expected_old_gti"])
            elif vid == "V-ASM-17":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V13_salperq_nps_excess_17_2_vii.json").read_bytes())
                self.assertEqual(r["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(r["by_regime"]["NEW"]["total_tax"], vec["expected_new_tax"])
                self.assertEqual(r["by_regime"]["OLD"]["total_tax"], vec["expected_old_tax"])
                self.assertEqual(r["by_regime"]["NEW"]["gross_total_income"], "1275000.00")
            elif vid == "V-ASM-18":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V14_salperq_meals_gifts_adr011.json").read_bytes())
                self.assertEqual(r["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(r["by_regime"]["NEW"]["total_tax"], vec["expected_new_tax"])
                self.assertEqual(r["by_regime"]["OLD"]["total_tax"], vec["expected_old_tax"])
                oqs = {item["id"]: item for item in r["open_questions"]}
                self.assertIn("OQ-PERQ-NEW", oqs)
                self.assertIn("OQ-PERQ-OLD", oqs)
                self.assertEqual(oqs["OQ-PERQ-NEW"]["alternative_amount"], vec["expected_new_alt_tax"])
                self.assertEqual(oqs["OQ-PERQ-OLD"]["alternative_amount"], vec["expected_old_alt_tax"])
            elif vid == "V-ASM-19":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V15_scope_blocked_salperq_esop.json").read_bytes())
                self.assertEqual(r["status"], "SCOPE_BLOCKED")
                self.assertEqual(r["scope_blocked"][0]["code"], vec["expected_scope_code"])
            elif vid == "V-ASM-20":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V16_salexemp_m2_lta_gratuity_form16.json").read_bytes())
                self.assertEqual(r["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(r["by_regime"]["NEW"]["total_tax"], vec["expected_new_tax"])
                self.assertEqual(r["by_regime"]["OLD"]["total_tax"], vec["expected_old_tax"])
                self.assertIn("LTA_BLOCK_YEAR_CHECK_BY_USER", [w["code"] for w in r["warnings"]])
                sal_w = [w for w in r["workings"] if w["pack_id"] == "SALEXEMP_FY2526"]
                self.assertEqual(sal_w[0]["values"]["gratuity_exempt"], "660000.00")
            elif vid == "V-ASM-21":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V17_hpos_m3_two_sop_aggregate_200k.json").read_bytes())
                self.assertEqual(r["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(r["by_regime"]["NEW"]["total_tax"], vec["expected_new_tax"])
                self.assertEqual(r["by_regime"]["OLD"]["total_tax"], vec["expected_old_tax"])
                self.assertEqual(r["by_regime"]["OLD"]["gross_total_income"], vec["expected_old_gti"])
                hpos_pack = next(p for p in r["packs"] if p["pack_id"] == "HPOS_FY2526")
                self.assertEqual(hpos_pack["results"]["house_property"]["aggregation_amount"], "-200000.00")
                self.assertEqual(hpos_pack["results"]["house_property"]["loss_carry_forward_candidate"], "0.00")
            elif vid == "V-ASM-22":
                r = asm.run_json((PACK_DIR / "examples" / "valid" / "V18_scope_blocked_hpos_unmodelled_osrc.json").read_bytes())
                self.assertEqual(r["status"], "SCOPE_BLOCKED")
                self.assertEqual(r["scope_blocked"][0]["code"], vec["expected_scope_code"])
                self.assertIn("WINNINGS_115BBJ_ONLINE_GAMING", r["scope_blocked"][0]["reason"])

    def test_all_30_golden_cases_and_no_fake_approval(self) -> None:
        self.assertEqual(self.golden["approved_case_count"], 0)
        self.assertEqual(len(self.golden["cases"]), 30)
        expected_by_case = {
            "G01": ("CALCULATED_UNAPPROVED", "NEW", "0.00"),
            "G02": ("CALCULATED_UNAPPROVED", "NEW", "0.00"),
            "G03": ("CALCULATED_UNAPPROVED", "NEW", "0.00"),
            "G04": ("CALCULATED_UNAPPROVED", "NEW", "0.00"),
            "G05": ("CALCULATED_UNAPPROVED", "NEW", "0.00"),
            "G06": ("CALCULATED_UNAPPROVED", "NEW", "10.00"),
            "G07": ("CALCULATED_UNAPPROVED", "NEW", "10.00"),
            "G08": ("CALCULATED_UNAPPROVED", "NEW", "10400.00"),
            "G09": ("CALCULATED_UNAPPROVED", "NEW", "73400.00"),
            "G10": ("CALCULATED_UNAPPROVED", "NEW", "73410.00"),
            "G11": ("CALCULATED_UNAPPROVED", "OLD", "0.00"),
            "G12": ("CALCULATED_UNAPPROVED", "OLD", "13000.00"),
            "G13": ("CALCULATED_UNAPPROVED", "OLD", "13000.00"),
            "G14": ("CALCULATED_UNAPPROVED", "NEW", "0.00"),
            "G15": ("CALCULATED_UNAPPROVED", "OLD", "33800.00"),
            "G16": ("CALCULATED_UNAPPROVED", "OLD", "0.00"),
            "G17": ("CALCULATED_UNAPPROVED", "OLD", "34840.00"),
            "G18": ("CALCULATED_UNAPPROVED", "OLD", "0.00"),
            "G19": ("CALCULATED_UNAPPROVED", "OLD", "20800.00"),
            "G20": ("CALCULATED_UNAPPROVED", "OLD", "33800.00"),
            "G21": ("CALCULATED_UNAPPROVED", "OLD", "10400.00"),
            "G22": ("CALCULATED_UNAPPROVED", "OLD", "20800.00"),
            "G23": ("CALCULATED_UNAPPROVED", "NEW", "0.00"),
            "G24": ("CALCULATED_UNAPPROVED", "NEW", "1123200.00"),
            "G25": ("CALCULATED_UNAPPROVED", "NEW", "1123210.00"),
        }
        for case in self.golden["cases"]:
            cid = case["case_id"]
            res = asm.run_golden_case(case)
            self._assert_cr_valid(res)
            if cid in expected_by_case:
                st, reg, tot = expected_by_case[cid]
                self.assertEqual(res["status"], st, msg=cid)
                self.assertEqual(res["by_regime"][reg]["total_tax"], tot, msg=cid)
                # Golden cases omit credits -> taxes_paid must stay null
                self.assertIsNone(res["by_regime"][reg]["taxes_paid"], msg=cid)
            elif cid == "G30":
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
                self.assertTrue(res["comparison"]["recommendation_suppressed"])
                self.assertFalse(res["inputs_complete"])
            else:
                self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=cid)
                self.assertGreaterEqual(len(res["scope_blocked"]), 1, msg=cid)

    def test_12_itr_form_cases_unapproved_and_aligned(self) -> None:
        self.assertEqual(self.itr_cases["approved_case_count"], 0)
        self.assertEqual(len(self.itr_cases["cases"]), 12)
        for rc in self.itr_cases["cases"]:
            self.assertEqual(rc["review"]["decision"], "PENDING", msg=rc["case_id"])
            # Cross-check director & RNOR screening alignment in ASSEMBLER
            facts = rc.get("facts", {})
            if facts.get("director") == "YES":
                base = json.loads((PACK_DIR / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"))
                base["screening"]["company_director"] = True
                res = asm.run(base)
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
                self.assertIn("ITR1_INELIGIBLE", [x["code"] for x in res["scope_blocked"]])

    def test_fraction_oracle_seeded_properties(self) -> None:
        base = json.loads((PACK_DIR / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"))
        rng = random.Random(20261215)
        prev_sal = -1
        prev_tax = Decimal("-1.00")
        salaries = sorted([0, 400000, 475000, 875000, 1275000, 1275010, 1345580, 1345590, 5075000] + [rng.randint(100, 5075000) for _ in range(18)])
        for sal in salaries:
            doc = copy.deepcopy(base)
            doc["regime"] = "NEW"
            doc["salary_by_employer"] = [{"id": "EMP_1", "gross_salary_before_standard_deduction": f"{sal}.00"}]
            before = copy.deepcopy(doc)
            res = asm.run(doc)
            self.assertEqual(doc, before, msg="ASSEMBLER mutated caller input!")
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
            oracle_tax = _fraction_tax_new_fy2526(sal)
            got_tax = Decimal(res["by_regime"]["NEW"]["total_tax"])
            self.assertEqual(got_tax, oracle_tax, msg=f"Salary {sal}: got {got_tax} != oracle {oracle_tax}")
            if sal >= prev_sal:
                self.assertGreaterEqual(got_tax, prev_tax, msg=f"Non-monotonic tax at {sal}")
            prev_sal = sal
            prev_tax = got_tax

    def test_dual_matches_paired_single_runs_and_multi_employer(self) -> None:
        v02 = json.loads((PACK_DIR / "examples" / "valid" / "V02_on_time_dual_old_lower_hra_nps.json").read_text(encoding="utf-8"))
        res_dual = asm.run(v02)
        for reg in ("NEW", "OLD"):
            s_doc = copy.deepcopy(v02)
            s_doc["regime"] = reg
            res_s = asm.run(s_doc)
            self.assertEqual(res_dual["by_regime"][reg], res_s["by_regime"][reg], msg=f"DUAL vs SINGLE mismatch for {reg}")

        # Split salary across 3 random employers -> identical NEW total tax to single total employer
        rng = random.Random(99)
        for _ in range(5):
            a = rng.randint(50000, 400000)
            b = rng.randint(50000, 400000)
            c = rng.randint(50000, 400000)
            tot = a + b + c
            d1 = json.loads((PACK_DIR / "examples" / "valid" / "V04_multi_employer_single_std_ded.json").read_text(encoding="utf-8"))
            d1["salary_by_employer"] = [{"id": "E1", "gross_salary_before_standard_deduction": f"{tot}.00"}]
            d3 = copy.deepcopy(d1)
            d3["salary_by_employer"] = [
                {"id": "E1", "gross_salary_before_standard_deduction": f"{a}.00"},
                {"id": "E2", "gross_salary_before_standard_deduction": f"{b}.00"},
                {"id": "E3", "gross_salary_before_standard_deduction": f"{c}.00"},
            ]
            self.assertEqual(asm.run(d1)["by_regime"]["NEW"]["total_tax"], asm.run(d3)["by_regime"]["NEW"]["total_tax"])

    def test_hostile_json_and_boundary_attacks(self) -> None:
        base_str = (PACK_DIR / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8")
        # JSON float literal injected in memory
        hostile_float = base_str.replace('"1200000.00"', "1200000.0")
        self.assertEqual(asm.run_json(hostile_float)["status"], "INPUT_REJECTED")
        # Duplicate JSON key
        hostile_dup = base_str[:-2] + ', "regime": "NEW"}'
        self.assertEqual(asm.run_json(hostile_dup)["status"], "INPUT_REJECTED")
        # NaN / Infinity
        hostile_nan = base_str.replace('"1200000.00"', "NaN")
        self.assertEqual(asm.run_json(hostile_nan)["status"], "INPUT_REJECTED")
        # UTF-8 BOM
        hostile_bom = b"\xef\xbb\xbf" + base_str.encode("utf-8")
        self.assertEqual(asm.run_json(hostile_bom)["status"], "INPUT_REJECTED")
        # Deep nesting > 32
        deep = "{" + '"a":' * 40 + "1" + "}" * 40
        self.assertEqual(asm.run_json(deep)["status"], "INPUT_REJECTED")
        # Oversized payload > max_input_bytes
        big = '{"x":"' + ("a" * asm.PARAMS["max_input_bytes"]) + '"}'
        self.assertEqual(asm.run_json(big)["status"], "INPUT_REJECTED")
        # Hostile salary_perquisites type / unknown employer / conflicting with ici
        v01_obj = json.loads(base_str)
        self.assertEqual(asm.run({"return_input": v01_obj, "salary_perquisites": "not_a_list"})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"return_input": v01_obj, "salary_perquisites": [{"id": "NO_SUCH_EMP"}]})["status"], "INPUT_REJECTED")
        v11_obj = json.loads((PACK_DIR / "examples" / "valid" / "V11_openapi_direct_ici_dual.json").read_text(encoding="utf-8"))
        self.assertEqual(asm.run({"ici": v11_obj["ici"], "salary_perquisites": []})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"return_input": v01_obj, "salary_exemptions": "not_a_list"})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"return_input": v01_obj, "salary_exemptions": [{"id": "NO_SUCH_EMP"}]})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"return_input": v01_obj, "salary_exemptions": [{"id": "EMP_1", "bogus": 1}]})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"ici": v11_obj["ici"], "salary_exemptions": []})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"return_input": v01_obj, "other_sources_unmodelled_category": 123})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"return_input": v01_obj, "other_sources_unmodelled_category": "BAD_CAT"})["status"], "INPUT_REJECTED")
        self.assertEqual(asm.run({"ici": v11_obj["ici"], "other_sources_unmodelled_category": "OTHER"})["status"], "INPUT_REJECTED")

    def test_salperq_nps_excess_fraction_oracle_property(self) -> None:
        base = json.loads((PACK_DIR / "examples" / "valid" / "V13_salperq_nps_excess_17_2_vii.json").read_text(encoding="utf-8"))
        for nps_excess in (0, 1, 50000, 150000, 400000):
            doc = copy.deepcopy(base)
            doc["regime"] = "NEW"
            doc["salary_by_employer"][0]["employer_nps_80ccd2"] = f"{750000 + nps_excess}.00"
            res = asm.run(doc)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
            gross_eff = 1200000 + nps_excess
            ti_before_ded = max(0, gross_eff - 75000)
            # 14% of 1000000 basic_plus_da = 140000 80CCD(2), NEW regime
            expected_gti = ti_before_ded
            self.assertEqual(res["by_regime"]["NEW"]["gross_total_income"], f"{expected_gti}.00")
            # Subtract 140000 deduction before feeding Fraction slab oracle
            oracle_tax = _fraction_tax_new_fy2526((expected_gti - 140000) + 75000)
            self.assertEqual(Decimal(res["by_regime"]["NEW"]["total_tax"]), oracle_tax)

    def test_live_pack_manifest_hashes_verified(self) -> None:
        res = asm.run_json((PACK_DIR / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_bytes())
        pm_mod = self.mods["pack_manifest"]
        expected_ids = {"SALPERQ_FY2526", "SALEXEMP_FY2526", "HPOS_FY2526", "SETOFF_FY2526", "DEDVIA_FY2526", "LIABILITY_FY2526"}
        self.assertEqual({e["pack_id"] for e in res["pack_manifest"]}, expected_ids)
        for e in res["pack_manifest"]:
            disk_entry = pm_mod.build_entry_from_dir(ROOT, f"rulepacks/{e['pack_id']}")
            self.assertEqual(e["manifest_sha256"], disk_entry["manifest_sha256"], msg=f"Stale manifest digest for {e['pack_id']}")

    def test_ici_upstream_rejection_normalized_to_scope_blocked(self) -> None:
        ici_dir = ROOT / "rulepacks" / "_contracts" / "ICI_0_1" / "examples" / "valid"
        for fname, exp_code in (
            ("V07_single_new_all_special_buckets.json", "CG_NORMAL_RATE_UNSUPPORTED"),
            ("V15_single_ita2025_shape.json", "ACT_MISMATCH"),
        ):
            doc = json.loads((ici_dir / fname).read_text(encoding="utf-8"), parse_float=Decimal)
            res = asm.run({"ici": doc})
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=fname)
            ok_cr, cr_errs, _ = self.mods["compute_result"].validate(res)
            self.assertTrue(ok_cr, msg=f"{fname}: {cr_errs}")
            self.assertEqual(res["scope_blocked"][0]["code"], exp_code, msg=fname)
            self.assertEqual(res["packs"][0]["status"], "SCOPE_BLOCKED", msg=fname)
            self.assertIsNone(res["packs"][0]["results"], msg=fname)

    def test_u3_workings_sum_to_totals_no_float_no_pii_and_citations(self) -> None:
        allowed_rl = {
            "PRIMARY_TEXT_READ",
            "EXCERPT",
            "SECONDARY_SOURCE",
            "OFFICIAL_SUMMARY_READ",
            "MEMORY_ONLY",
            "NEEDS_VERIFICATION",
        }
        stage_rank = {
            "SALPERQ_FY2526": 1,
            "SALEXEMP_FY2526": 2,
            "HPOS_FY2526": 3,
            "SETOFF_FY2526": 4,
            "DEDVIA_FY2526": 5,
            "LIABILITY_FY2526": 6,
        }
        pan_re = _re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")

        def _assert_no_float_or_pii(node: object, path: str, forbidden: tuple[str, ...]) -> None:
            self.assertFalse(isinstance(node, float), msg=f"Float found in workings at {path}")
            if isinstance(node, str):
                self.assertIsNone(pan_re.search(node), msg=f"PAN-like string at {path}: {node}")
                self.assertNotIn("@", node, msg=f"Email-like string at {path}: {node}")
                for bad in forbidden:
                    self.assertNotIn(bad, node, msg=f"PII substring {bad!r} leaked at {path}")
            elif isinstance(node, dict):
                for k, v in node.items():
                    _assert_no_float_or_pii(v, f"{path}.{k}", forbidden)
            elif isinstance(node, list):
                for idx, item in enumerate(node):
                    _assert_no_float_or_pii(item, f"{path}[{idx}]", forbidden)

        # Verify all CALCULATED_UNAPPROVED golden cases + key multi-pack valid fixtures
        targets: list[tuple[str, dict, tuple[str, ...]]] = []
        for gcase in self.golden["cases"]:
            dob = str(gcase.get("dob", ""))
            targets.append((gcase["case_id"], asm.run_golden_case(gcase), (dob,) if dob else ()))
        for fname in sorted((PACK_DIR / "examples" / "valid").glob("*.json")):
            if "_scope_blocked" in fname.name:
                continue
            targets.append((fname.name, asm.run_json(fname.read_bytes()), ("1995-06-15", "1990-01-01")))

        for label, res, pii_tokens in targets:
            workings = res["workings"]
            self.assertGreaterEqual(len(workings), 1, msg=label)
            _assert_no_float_or_pii(workings, label, pii_tokens)
            prev_rank = 0
            for idx, st in enumerate(workings, start=1):
                self.assertEqual(st["step_id"], f"W-{idx:04d}", msg=label)
                vals = st["values"]
                self.assertTrue(vals.get("pii_redacted") is True, msg=label)
                self.assertIn("inputs", vals, msg=label)
                self.assertIn("outputs", vals, msg=label)
                self.assertIn("parameters", vals, msg=label)
                rank = stage_rank.get(st["pack_id"], 0)
                if res["status"] == "CALCULATED_UNAPPROVED" and rank > 0:
                    self.assertGreaterEqual(rank, prev_rank, msg=f"{label}: out-of-order stage {st['pack_id']}")
                    prev_rank = rank
                    self.assertGreater(len(vals["parameters"]), 0, msg=f"{label}/{st['pack_id']}: empty parameters")
                    for pm in vals["parameters"]:
                        self.assertIn("id", pm)
                        self.assertGreater(len(pm["citations"]), 0)
                        self.assertIn(pm["reading_level"], allowed_rl)

            if res["status"] != "CALCULATED_UNAPPROVED":
                continue

            for reg in ("NEW", "OLD"):
                reg_sum = res["by_regime"][reg]
                if reg_sum is None:
                    continue
                by_pack = {st["pack_id"]: st["values"] for st in workings if st["regime"] == reg}
                if "SALPERQ_FY2526" in by_pack and "SALEXEMP_FY2526" in by_pack:
                    sp = by_pack["SALPERQ_FY2526"]
                    sx = by_pack["SALEXEMP_FY2526"]
                    self.assertEqual(
                        Decimal(sp["inputs"]["base_salary_total"]) + Decimal(sp["outputs"]["total_taxable_perquisites"]),
                        Decimal(sp["outputs"]["gross_salary_total"]),
                        msg=f"{label}/{reg} SALPERQ sum mismatch",
                    )
                    self.assertEqual(sp["outputs"]["gross_salary_total"], sx["inputs"]["gross_total"], msg=f"{label}/{reg} SALPERQ->SALEXEMP")
                    rem_sal = max(
                        Decimal("0.00"),
                        Decimal(sx["inputs"]["gross_total"])
                        - Decimal(sx["outputs"]["total_s10_exempt"])
                        - Decimal(sx["outputs"]["standard_deduction"])
                        - Decimal(sx["outputs"]["professional_tax"]),
                    )
                    self.assertEqual(rem_sal, Decimal(sx["outputs"]["salary_net"]), msg=f"{label}/{reg} SALEXEMP sum mismatch")
                    self.assertEqual(sx["outputs"]["salary_net"], by_pack["SETOFF_FY2526"]["inputs"]["salary_net"])
                if "HPOS_FY2526" in by_pack:
                    hp = by_pack["HPOS_FY2526"]
                    self.assertEqual(
                        Decimal(hp["outputs"]["hp_aggregation"]) + Decimal(hp["outputs"]["os_normal_rate"]) + Decimal(hp["outputs"]["os_special_total"]),
                        Decimal(hp["outputs"]["hp_and_os_total"]),
                        msg=f"{label}/{reg} HPOS sum mismatch",
                    )
                    self.assertEqual(hp["outputs"]["hp_aggregation"], by_pack["SETOFF_FY2526"]["inputs"]["hp_net"])
                so = by_pack["SETOFF_FY2526"]
                self.assertEqual(
                    Decimal(so["inputs"]["salary_net"])
                    + Decimal(so["inputs"]["hp_net"])
                    + Decimal(so["inputs"]["business_net"])
                    + Decimal(so["inputs"]["cg_normal"])
                    + Decimal(so["inputs"]["os_normal"])
                    + Decimal(so["inputs"]["os_special"]),
                    Decimal(so["inputs"]["pre_setoff_total"]),
                    msg=f"{label}/{reg} SETOFF pre total mismatch",
                )
                self.assertEqual(so["outputs"]["post_setoff_gti"], reg_sum["gross_total_income"], msg=f"{label}/{reg} SETOFF->GTI")
                li = by_pack["LIABILITY_FY2526"]
                if "DEDVIA_FY2526" in by_pack:
                    dv = by_pack["DEDVIA_FY2526"]
                    self.assertEqual(dv["inputs"]["gti"], reg_sum["gross_total_income"], msg=f"{label}/{reg} DEDVIA GTI")
                    self.assertEqual(
                        max(Decimal("0.00"), Decimal(dv["inputs"]["gti"]) - Decimal(dv["outputs"]["chapter_via_allowed"])),
                        Decimal(dv["outputs"]["total_income_after_dedvia"]),
                        msg=f"{label}/{reg} DEDVIA sum mismatch",
                    )
                    self.assertEqual(dv["outputs"]["total_income_after_dedvia"], li["inputs"]["total_income_before_rounding"], msg=f"{label}/{reg} DEDVIA->LIAB")
                else:
                    # Direct ICI path without chapter_via override skips DEDVIA cleanly
                    self.assertEqual(
                        max(Decimal("0.00"), Decimal(so["outputs"]["post_setoff_gti"]) - Decimal(reg_sum["chapter_via_deductions"])),
                        Decimal(li["inputs"]["total_income_before_rounding"]),
                        msg=f"{label}/{reg} SETOFF->LIAB direct ICI mismatch",
                    )
                self.assertEqual(li["outputs"]["total_tax"], reg_sum["total_tax"], msg=f"{label}/{reg} LIAB->total_tax")

    # ---- s.80CCD(2) employer type: RETURN_INPUT_V1 enum value is CENTRAL_STATE_GOVT (relay R9 fix) ----
    def _govt_nps_doc(self, types: list[str], nps: list[str]) -> dict:
        """V02 (OLD regime, basic 800000 on EMP_1) re-cut with the given employer types and employer NPS amounts."""
        doc = json.loads((PACK_DIR / "examples" / "valid" / "V02_on_time_dual_old_lower_hra_nps.json").read_text(encoding="utf-8"))
        doc["regime"] = "OLD"
        base = doc["salary_by_employer"][0]
        base["employer_type"] = types[0]
        base["employer_nps_80ccd2"] = nps[0]
        for idx in range(1, len(types)):
            extra = {
                "id": f"EMP_{idx + 1}",
                "gross_salary_before_standard_deduction": "400000.00",
                "basic_plus_da": "200000.00",
                "employer_type": types[idx],
                "employer_nps_80ccd2": nps[idx],
            }
            doc["salary_by_employer"].append(extra)
        return doc

    def test_80ccd2_govt_employer_gets_14_percent_old_regime(self) -> None:
        # Hand derivation (V02 shape, OLD): GTI 1167500.00; 80C 150000 + 80D min(50000,25000) 25000 + 80CCD(1B) 50000.
        # GOVT: 14% x 800000 = 112000 allowed (112000 paid) -> Chapter VI-A 337000.00 -> total income 830500.00.
        #   slab: 5% x 250000 (250000..500000) = 12500 + 20% x 330500 = 66100 -> 78600; cess 4% = 3144 -> 81744;
        #   s.288B nearest 10 -> 81740.00.
        # OTHER: 10% x 800000 = 80000 allowed (112000 paid) -> 305000.00 -> total income 862500.00 -> 85000 + cess 3400 = 88400.00.
        govt = asm.run(self._govt_nps_doc(["CENTRAL_STATE_GOVT"], ["112000.00"]))
        other = asm.run(self._govt_nps_doc(["OTHER"], ["112000.00"]))
        self.assertEqual(govt["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(govt["by_regime"]["OLD"]["chapter_via_deductions"], "337000.00")
        self.assertEqual(govt["by_regime"]["OLD"]["total_income_rounded"], "830500.00")
        self.assertEqual(govt["by_regime"]["OLD"]["total_tax"], "81740.00")
        self.assertEqual(other["by_regime"]["OLD"]["chapter_via_deductions"], "305000.00")
        self.assertEqual(other["by_regime"]["OLD"]["total_tax"], "88400.00")
        # PSU and PRIVATE are not Central/State Government: they use the 10% rate.
        for t in ("PSU", "PRIVATE"):
            res = asm.run(self._govt_nps_doc([t], ["112000.00"]))
            self.assertEqual(res["by_regime"]["OLD"]["chapter_via_deductions"], "305000.00", msg=t)

    def test_80ccd2_employer_type_has_no_effect_in_new_regime(self) -> None:
        # NEW regime uses 14% for every employer type (L_80CCD2_RATE_NEW_ALL): results must be identical.
        a = asm.run(self._govt_nps_doc(["CENTRAL_STATE_GOVT"], ["112000.00"]))
        b = asm.run(self._govt_nps_doc(["OTHER"], ["112000.00"]))
        self.assertEqual(a["by_regime"]["NEW"], b["by_regime"]["NEW"])

    def test_80ccd2_mixed_employer_types_use_lower_rate_and_warn(self) -> None:
        # EMP_1 govt (basic 800000), EMP_2 private (basic 200000): mixed -> OTHER rate on the 1000000 total basic.
        # 10% x 1000000 = 100000 allowed; paid 112000 + 20000 = 132000 -> 100000. Warning present.
        mixed = asm.run(self._govt_nps_doc(["CENTRAL_STATE_GOVT", "PRIVATE"], ["112000.00", "20000.00"]))
        self.assertEqual(mixed["status"], "CALCULATED_UNAPPROVED")
        self.assertIn("MIXED_EMPLOYER_TYPES_80CCD2", [w["code"] for w in mixed["warnings"]])
        all_govt = asm.run(self._govt_nps_doc(["CENTRAL_STATE_GOVT", "CENTRAL_STATE_GOVT"], ["112000.00", "20000.00"]))
        self.assertNotIn("MIXED_EMPLOYER_TYPES_80CCD2", [w["code"] for w in all_govt["warnings"]])
        # all-govt: 14% x 1000000 = 140000 allowed, paid 132000 -> 132000 deducted; mixed -> 100000 deducted: 32000 less.
        diff = Decimal(all_govt["by_regime"]["OLD"]["chapter_via_deductions"]) - Decimal(mixed["by_regime"]["OLD"]["chapter_via_deductions"])
        self.assertEqual(diff, Decimal("32000.00"))
        # No employer NPS paid -> no warning even when the types are mixed.
        quiet = asm.run(self._govt_nps_doc(["CENTRAL_STATE_GOVT", "PRIVATE"], ["0.00", "0.00"]))
        self.assertNotIn("MIXED_EMPLOYER_TYPES_80CCD2", [w["code"] for w in quiet["warnings"]])

    def test_80ccd2_employer_type_missing_is_treated_as_other(self) -> None:
        doc = self._govt_nps_doc(["OTHER"], ["112000.00"])
        del doc["salary_by_employer"][0]["employer_type"]
        res = asm.run(doc)
        self.assertEqual(res["by_regime"]["OLD"]["chapter_via_deductions"], "305000.00")


if __name__ == "__main__":
    unittest.main()
