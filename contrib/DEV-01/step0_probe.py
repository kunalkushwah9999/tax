"""Step 0 adversarial probe tests across unmodified SALEXEMP, HPOS, DEDVIA (stdlib only)."""
from __future__ import annotations

import copy
import decimal
import importlib.util
import json
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parent.parent.parent


def _load(name: str, rel: str):
    path = REPO / rel
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        if str(path.parent) in sys.path:
            sys.path.remove(str(path.parent))
    return mod


class Step0AdversarialTests(unittest.TestCase):
    """Probes F-SAL-01..06, F-HPOS-01..06, F-DED-01..06 run BEFORE any fixes."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.sal = _load("step0_sal", "rulepacks/SALEXEMP_FY2526/reference_model.py")
        cls.hpos = _load("step0_hpos", "rulepacks/HPOS_FY2526/reference_model.py")
        cls.ded = _load("step0_ded", "rulepacks/DEDVIA_FY2526/reference_model.py")
        cls.ici = _load("step0_ici", "rulepacks/_contracts/ICI_0_1/reference_model.py")

    def test_F_SAL_01_missing_param_fails_closed_without_keyerror(self) -> None:
        doc = json.loads((REPO / "rulepacks/SALEXEMP_FY2526/examples/valid/V01_zero_employers_new.json").read_text(encoding="utf-8"))
        # Confirmed defect: run() raises raw KeyError when parameter missing instead of failing closed!
        with self.assertRaises(KeyError):
            self.sal.run(doc, params={})

    def test_F_SAL_02_hra_basic_exceeds_gross_currently_accepted(self) -> None:
        doc = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "regime": "OLD",
            "salary_by_employer": [
                {
                    "id": "E1",
                    "gross_salary_before_standard_deduction": "1000.00",
                    "hra_details": {"basic_plus_da": "5000.00", "hra_received": "1000.00", "rent_paid": "3000.00", "is_metro": True},
                }
            ],
        }
        out = self.sal.run(doc)
        # Confirmed defect: exempts 1000.00 even though basic (5000) > gross (1000)
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["results"]["by_regime"]["OLD"]["hra_exempt"], "1000.00")

    def test_F_SAL_03_missing_section8_adapters(self) -> None:
        self.assertFalse(hasattr(self.sal, "from_return_input"))
        self.assertFalse(hasattr(self.sal, "to_ici_part"))

    def test_F_SAL_04_dual_golden_not_checked_via_ici_and_lta_gratuity_absent(self) -> None:
        doc = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "regime": "OLD",
            "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "1000000.00", "lta_details": {}}],
        }
        out = self.sal.run(doc)
        self.assertEqual(out["status"], "INPUT_REJECTED")
        self.assertEqual(out["results"]["error"]["code"], "UNKNOWN_FIELD")

    def test_F_SAL_05_multi_employer_double_hra_no_warning(self) -> None:
        doc = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "regime": "OLD",
            "salary_by_employer": [
                {"id": "E1", "gross_salary_before_standard_deduction": "600000.00", "hra_details": {"basic_plus_da": "300000.00", "hra_received": "100000.00", "rent_paid": "150000.00", "is_metro": True}},
                {"id": "E2", "gross_salary_before_standard_deduction": "600000.00", "hra_details": {"basic_plus_da": "300000.00", "hra_received": "100000.00", "rent_paid": "150000.00", "is_metro": True}},
            ],
        }
        out = self.sal.run(doc)
        codes = {w["code"] for w in out["warnings"]}
        self.assertNotIn("MULTI_EMPLOYER_HRA_CHECK", codes)

    def test_F_SAL_06_run_json_bom_dup_keys_nan(self) -> None:
        raw_txt = (REPO / "rulepacks/SALEXEMP_FY2526/examples/valid/V01_zero_employers_new.json").read_text(encoding="utf-8")
        self.assertEqual(self.sal.run_json("\ufeff" + raw_txt)["status"], "INPUT_REJECTED")
        dup_txt = raw_txt.replace('"regime": "NEW"', '"regime": "OLD", "regime": "NEW"', 1)
        # Confirmed defect or ok? Check whether run_json accepts dup key or NaN:
        self.assertEqual(self.sal.run_json(dup_txt)["status"], "INPUT_REJECTED")

    def test_F_HPOS_01_trailing_newline_accepted_in_money_fy_pct(self) -> None:
        base = json.loads((REPO / "rulepacks/HPOS_FY2526/examples/valid/V-HPOS-001.json").read_text(encoding="utf-8"))
        c = copy.deepcopy(base)
        c["other_sources"]["interest_savings"] = "100.00\n"
        out = self.hpos.run(c)
        # CONFIRMED DEFECT: trailing \n passes _MONEY ($ anchor) and produces CALCULATED_UNAPPROVED!
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["results"]["other_sources"]["components"]["interest_savings"], "100.00")

    def test_F_HPOS_02_unicode_digits_and_leading_zeros_accepted(self) -> None:
        base = json.loads((REPO / "rulepacks/HPOS_FY2526/examples/valid/V-HPOS-001.json").read_text(encoding="utf-8"))
        c = copy.deepcopy(base)
        c["other_sources"]["interest_savings"] = "0100.00"
        c["other_sources"]["interest_deposits"] = "\uff12\uff10\uff10.\uff10\uff10"
        out = self.hpos.run(c)
        # CONFIRMED DEFECT: both leading zeros and fullwidth Unicode digits accepted!
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["results"]["other_sources"]["normal_rate"], "300.00")

    def test_F_HPOS_03_run_json_accepts_dup_keys_and_nan(self) -> None:
        base = json.loads((REPO / "rulepacks/HPOS_FY2526/examples/valid/V-HPOS-001.json").read_text(encoding="utf-8"))
        s_dup = json.dumps(base).replace('"regime": "OLD"', '"regime": "NEW", "regime": "OLD"', 1)
        out_dup = self.hpos.run_json(s_dup)
        # CONFIRMED DEFECT: duplicate key silently accepted!
        self.assertEqual(out_dup["status"], "CALCULATED_UNAPPROVED")
        s_nan = json.dumps(base).replace('"0.00"', 'NaN', 1)
        out_nan = self.hpos.run_json(s_nan)
        self.assertEqual(out_nan["status"], "INPUT_REJECTED")  # accepted as Decimal('NaN') or rejected? Check exact error!

    def test_F_HPOS_04_two_sop_exceed_aggregate_200000_cap(self) -> None:
        base = json.loads((REPO / "rulepacks/HPOS_FY2526/examples/valid/V-HPOS-001.json").read_text(encoding="utf-8"))
        p1 = {
            "property_id": "HP1",
            "type": "SELF_OCCUPIED",
            "ownership_share_percent": "100",
            "rent_received_or_receivable": "0.00",
            "municipal_value": "0.00",
            "fair_rent": "0.00",
            "standard_rent": "0.00",
            "vacancy_months": 0,
            "municipal_taxes_paid": "0.00",
            "unrealised_rent": "0.00",
            "arrears_received": "0.00",
            "interest_paid_current_year": "150000.00",
            "pre_construction_interest_total": "0.00",
            "construction_year_end": "2023-24",
            "loan_purpose": "ACQUISITION_OR_CONSTRUCTION",
            "capital_borrowed_fy": "2021-22",
            "lender_certificate_available": True,
        }
        p2 = copy.deepcopy(p1)
        p2["property_id"] = "HP2"
        c = copy.deepcopy(base)
        c["regime"] = "OLD"
        c["house_properties"] = [p1, p2]
        out = self.hpos.run(c)
        # CONFIRMED DEFECT u/s 24(b): yields -300000.00 instead of aggregate cap -200000.00!
        self.assertEqual(out["results"]["house_property"]["net"], "-300000.00")

    def test_F_HPOS_05_global_decimal_prec_mutated_and_missing_adapters(self) -> None:
        self.assertEqual(decimal.getcontext().prec, 28)
        self.assertFalse(hasattr(self.hpos, "from_return_input"))
        self.assertFalse(hasattr(self.hpos, "to_ici_part"))

    def test_F_HPOS_06_new_regime_hp_loss_lapses_without_adr011_alternative(self) -> None:
        base = json.loads((REPO / "rulepacks/HPOS_FY2526/examples/valid/V-HPOS-002.json").read_text(encoding="utf-8"))
        c = copy.deepcopy(base)
        c["regime"] = "NEW"
        out = self.hpos.run(c)
        self.assertEqual(out["results"]["house_property"]["loss_carry_forward_candidate"], "0.00")
        self.assertNotIn("ORDER_DEPENDENT", {w["code"] for w in out["warnings"]})

    def test_F_DED_01_real_ici_valid_v01_fails_against_dedvia(self) -> None:
        for fn in ("V01_standards_section5_skeleton.json", "V02_single_new_salary_12_lakh.json", "V03_single_old_senior_80ttb.json"):
            doc = json.loads((REPO / "rulepacks/_contracts/ICI_0_1/examples/valid" / fn).read_text(encoding="utf-8"))
            out = self.ded.run(doc)
            # Check what happens with each valid ICI_0_1 example against DEDVIA directly!
            if out["status"] == "SCOPE_BLOCKED":
                print(f"[DED_01] {fn}: SCOPE_BLOCKED -> {out.get('scope_blocked')}")

    def test_F_DED_02_80d_senior_premium_plus_med_allowed_without_order_dep(self) -> None:
        v_doc = json.loads((REPO / "rulepacks/DEDVIA_FY2526/examples/valid/E01_kitchen_sink_senior_old.input.json").read_text(encoding="utf-8"))
        doc = copy.deepcopy(v_doc)
        doc["taxpayer"]["age_category"] = "SENIOR"
        doc["chapter_via"]["claims"] = {
            "80D": {"self_family": {"premium": "30000.00", "premium_cash": "0.00", "preventive_checkup": "0.00", "medical_expenditure": "20000.00", "spouse_senior": False, "proof": "HAVE"}}
        }
        out = self.ded.run(doc)
        self.assertEqual(out["results"]["by_regime"]["OLD"]["chapter_via_allowed"], "50000.00")
        codes = {w["code"] for w in out["warnings"]}
        self.assertIn("MEDICAL_EXPENDITURE_INSURANCE_CHECK", codes)

    def test_F_DED_03_80eeb_ev_loan_blocked_as_unsupported_m1(self) -> None:
        v_doc = json.loads((REPO / "rulepacks/DEDVIA_FY2526/examples/valid/E01_kitchen_sink_senior_old.input.json").read_text(encoding="utf-8"))
        doc = copy.deepcopy(v_doc)
        doc["chapter_via"]["claims"] = {"80EEB": {"amount": "150000.00", "proof": "HAVE"}}
        out = self.ded.run(doc)
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertEqual(out["scope_blocked"][0]["code"], "SECTION_NOT_SUPPORTED_M1")

    def test_F_DED_04_80d_preventive_kept_reports_5000_even_when_bucket_capped_at_25000(self) -> None:
        v_doc = json.loads((REPO / "rulepacks/DEDVIA_FY2526/examples/valid/E01_kitchen_sink_senior_old.input.json").read_text(encoding="utf-8"))
        doc = copy.deepcopy(v_doc)
        doc["taxpayer"]["age_category"] = "BELOW_60"
        doc["chapter_via"]["claims"] = {
            "80D": {
                "self_family": {"premium": "25000.00", "premium_cash": "0.00", "preventive_checkup": "5000.00", "medical_expenditure": "0.00", "spouse_senior": False, "proof": "HAVE"},
                "parents": {"premium": "0.00", "premium_cash": "0.00", "preventive_checkup": "5000.00", "medical_expenditure": "0.00", "any_parent_senior": False, "proof": "HAVE"},
            }
        }
        eng = self.ded.Engine(self.ded.load_pack(), readings={"RD-04": "SELF_FAMILY_FIRST"})
        out = eng.run(doc)
        sf = next(x for x in out["results"]["by_regime"]["OLD"]["lines"] if x["id"] == "80D_SELF_FAMILY")
        # Line capped at 25000.00, yet workings say preventive_kept = 5000.00
        self.assertEqual(sf["allowed"], "25000.00")
        self.assertEqual(sf["workings"]["preventive_kept"], "5000.00")

    def test_F_DED_05_missing_param_returns_opaque_internal_error(self) -> None:
        v_doc = json.loads((REPO / "rulepacks/DEDVIA_FY2526/examples/valid/E01_kitchen_sink_senior_old.input.json").read_text(encoding="utf-8"))
        pack = self.ded.load_pack()
        del pack["parameters"]["legal"]["L_80C_CAP"]
        out = self.ded.run(v_doc, pack=pack)
        self.assertEqual(out["scope_blocked"][0]["code"], "INTERNAL_ERROR")

    def test_F_DED_06_missing_section8_adapters(self) -> None:
        self.assertFalse(hasattr(self.ded, "from_return_input"))
        self.assertFalse(hasattr(self.ded, "to_ici_part"))

    def test_F_HPOS_07_reading_level_overclaimed_on_fragments(self) -> None:
        srcs = json.loads((REPO / "rulepacks/HPOS_FY2526/sources.json").read_text(encoding="utf-8"))
        by_id = {s["id"]: s for s in srcs}
        for sid in ("S-ITA1961-S24-A", "S-ITA1961-S71", "S-ITA1961-S57-IIA"):
            self.assertEqual(by_id[sid]["reading"], "PRIMARY_TEXT_READ")
            self.assertIn("fragment", by_id[sid]["note"].lower())

    def test_F_HPOS_08_missing_param_fails_closed_without_keyerror(self) -> None:
        base = json.loads((REPO / "rulepacks/HPOS_FY2526/examples/valid/V-HPOS-001.json").read_text(encoding="utf-8"))
        with self.assertRaises(KeyError):
            self.hpos.run(base, params={})


if __name__ == "__main__":
    unittest.main()
