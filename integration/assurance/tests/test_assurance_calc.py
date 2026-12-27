"""WP A04 independent assurance calculator tests: A03 examples, import isolation, golden cross-check."""
from __future__ import annotations

import ast
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

ASSURANCE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = ASSURANCE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.assurance.calc.common import load_params, round_nearest_10  # noqa: E402
from integration.assurance.calc.runner import compute_independent  # noqa: E402

FORBIDDEN_IMPORT_PREFIXES = ("rulepacks", "integration.engine", "integration.platform", "autoca")
ALLOWED_READING_LEVELS = {"PRIMARY_TEXT_READ", "OFFICIAL_SUMMARY_READ", "SECONDARY_SOURCE", "EXCERPT", "MEMORY_ONLY", "NEEDS_VERIFICATION"}


def _base_doc(**overrides) -> dict:
    doc = {
        "return_input_version": "1.0",
        "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1992-06-15"},
        "regime": "BOTH",
        "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
        "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "0.00"}],
        "interest": {"eligible_savings": "0.00", "eligible_bank_fd": "0.00", "nonqualifying_deposit": "0.00"},
        "house_properties": [],
        "other_sources": {
            "interest_savings": "0.00", "interest_deposits": "0.00", "interest_refund": "0.00",
            "dividends": "0.00", "family_pension": "0.00", "gifts_non_relative_total": "0.00", "winnings": "0.00",
        },
        "deductions": {"80C": "0.00", "80D": "0.00", "80CCD_1B": "0.00"},
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        "fact_status": {
            "salary": "CONFIRMED", "interest": "CONFIRMED", "house_property": "CONFIRMED",
            "other_sources": "CONFIRMED", "deductions": "CONFIRMED", "credits": "CONFIRMED",
        },
        "completeness": {"income_completeness": "CONFIRMED", "deduction_inventory_complete": True},
        "screening": {
            "business_income": False, "capital_gains": False, "house_property_income": False,
            "family_pension": False, "foreign_income": False, "foreign_assets": False,
            "foreign_signing_authority": False, "company_director": False, "unlisted_equity": False,
            "deferred_esop_tax": False, "tds_194N": False, "brought_forward_losses": False,
            "carry_forward_losses": False, "vda_income": False, "lottery_or_special_rate_income": False,
            "agricultural_income": False, "salary_exemptions_or_professional_tax": False,
            "employer_nps_deduction": False, "other_unmodelled_income_or_deduction": False,
        },
        "unmodelled_income": None,
    }
    doc.update(overrides)
    return doc


class TestIndependenceAndSchema(unittest.TestCase):
    def test_zero_forbidden_imports_in_calc_package(self) -> None:
        calc_dir = ASSURANCE_DIR / "calc"
        py_files = sorted(calc_dir.glob("*.py"))
        self.assertGreaterEqual(len(py_files), 4)
        for p in py_files:
            tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        for pref in FORBIDDEN_IMPORT_PREFIXES:
                            self.assertFalse(
                                alias.name == pref or alias.name.startswith(pref + "."),
                                msg=f"Forbidden import {alias.name!r} in {p.name}",
                            )
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    for pref in FORBIDDEN_IMPORT_PREFIXES:
                        self.assertFalse(
                            mod == pref or mod.startswith(pref + "."),
                            msg=f"Forbidden import-from {mod!r} in {p.name}",
                        )
                        self.assertFalse("rulepacks" in p.read_text(encoding="utf-8").replace("no rulepack imports", "").replace("rulepacks/engine/platform", ""), msg=f"Forbidden rulepacks reference in {p.name}")

    def test_official_examples_schema_and_reading_levels(self) -> None:
        data = json.loads((ASSURANCE_DIR / "official_examples.json").read_text(encoding="utf-8"))
        examples = data["examples"]
        self.assertGreaterEqual(len(examples), 15)
        seen_ids = set()
        for ex in examples:
            for req in ("id", "regime", "topic", "source_title", "publisher", "url", "date_checked", "reading_level", "inputs", "expected", "summary_basis"):
                self.assertIn(req, ex)
            self.assertNotIn(ex["id"], seen_ids)
            seen_ids.add(ex["id"])
            self.assertIn(ex["reading_level"], ALLOWED_READING_LEVELS)
            # Never claim PRIMARY_TEXT_READ when only summary/derived was used
            self.assertNotEqual(ex["reading_level"], "PRIMARY_TEXT_READ")
            for k, v in ex["expected"].items():
                self.assertIsInstance(v, str, msg=f"{ex['id']}.{k}")
                self.assertTrue(Decimal(v).is_finite())


class TestOfficialWorkedExamples(unittest.TestCase):
    def test_all_16_official_examples_match_independent_calculator(self) -> None:
        data = json.loads((ASSURANCE_DIR / "official_examples.json").read_text(encoding="utf-8"))
        for ex in data["examples"]:
            inp = ex["inputs"]
            dob = "1990-01-01"
            if inp.get("age_category") == "SENIOR":
                dob = "1960-01-01"
            elif inp.get("age_category") == "SUPER_SENIOR":
                dob = "1940-01-01"
            emp = {"id": "E1", "gross_salary_before_standard_deduction": inp.get("gross_salary", "0.00")}
            if "employer_type" in inp:
                emp["employer_type"] = inp["employer_type"]
            if "basic_plus_da" in inp:
                emp["basic_plus_da"] = inp["basic_plus_da"]
            if "employer_nps_80ccd2" in inp:
                emp["employer_nps_80ccd2"] = inp["employer_nps_80ccd2"]
            hps = []
            if "property_type" in inp:
                hps.append({
                    "property_id": "HP1", "type": inp["property_type"], "ownership_share_percent": "100",
                    "rent_received_or_receivable": "0.00", "municipal_value": "0.00", "fair_rent": "0.00",
                    "standard_rent": "0.00", "vacancy_months": 0, "municipal_taxes_paid": "0.00",
                    "unrealised_rent": "0.00", "arrears_received": "0.00",
                    "interest_paid_current_year": inp["interest_paid"],
                    "pre_construction_interest_total": "0.00", "construction_year_end": None,
                    "loan_purpose": inp.get("loan_purpose", "ACQUISITION_OR_CONSTRUCTION"),
                    "lender_certificate_available": True,
                })
            doc = _base_doc(
                taxpayer={"type": "INDIVIDUAL", "residency": inp.get("residency", "ROR"), "dob": dob},
                regime="BOTH",
                salary_by_employer=[emp],
                house_properties=hps,
            )
            doc["other_sources"]["family_pension"] = inp.get("family_pension", "0.00")
            res = compute_independent(doc)
            reg_out = res["by_regime"][ex["regime"]]
            self.assertEqual(reg_out["status"], "MODELLED", msg=ex["id"])
            exp = ex["expected"]
            key_map = {
                "standard_deduction": "standard_deduction",
                "rounded_total_income": "rounded_total_income",
                "unrounded_total_income": "unrounded_total_income",
                "slab_tax": "slab_tax",
                "rebate_87a": "rebate_87a",
                "marginal_relief": "rebate_marginal_relief",
                "surcharge_rate": "surcharge_rate",
                "surcharge_raw": "surcharge_raw",
                "surcharge_marginal_relief": "surcharge_marginal_relief",
                "surcharge_net": "surcharge_net",
                "cess": "cess",
                "total_tax": "annual_tax_before_credits",
                "nps_80ccd2_deduction": "deduction_80ccd2",
            }
            for ek, ok in key_map.items():
                if ek in exp:
                    self.assertEqual(reg_out[ok], exp[ek], msg=f"{ex['id']}.{ek}: got {reg_out[ok]} != {exp[ek]}")
            if "net_family_pension" in exp:
                self.assertEqual(reg_out["other_sources"], exp["net_family_pension"], msg=ex["id"])
            if "hp_income_old" in exp:
                self.assertEqual(res["by_regime"]["OLD"]["house_property"], exp["hp_income_old"], msg=ex["id"])
            if "hp_income_new" in exp:
                self.assertEqual(res["by_regime"]["NEW"]["house_property"], exp["hp_income_new"], msg=ex["id"])

    def test_boundaries_and_not_modelled_guards(self) -> None:
        self.assertEqual(round_nearest_10(Decimal("1200004.99")), Decimal("1200000.00"))
        self.assertEqual(round_nearest_10(Decimal("1200005.00")), Decimal("1200010.00"))
        self.assertEqual(round_nearest_10(Decimal("0.00")), Decimal("0.00"))

        # Non-resident -> NOT_MODELLED
        nr = _base_doc(taxpayer={"type": "INDIVIDUAL", "residency": "NON_RESIDENT", "dob": "1990-01-01"})
        out_nr = compute_independent(nr)
        self.assertEqual(out_nr["by_regime"]["NEW"]["status"], "NOT_MODELLED")
        self.assertIn("RESIDENCY_NOT_MODELLED", out_nr["by_regime"]["NEW"]["reasons"])

        # Unknown salary -> NOT_MODELLED
        unk = _base_doc(salary_by_employer=[{"id": "E1", "gross_salary_before_standard_deduction": None}])
        out_unk = compute_independent(unk)
        self.assertEqual(out_unk["by_regime"]["OLD"]["status"], "NOT_MODELLED")
        self.assertIn("SALARY_AMOUNT_UNKNOWN", out_unk["by_regime"]["OLD"]["reasons"])

        # Screening flag -> NOT_MODELLED
        cg = _base_doc()
        cg["screening"]["capital_gains"] = True
        self.assertEqual(compute_independent(cg)["by_regime"]["NEW"]["status"], "NOT_MODELLED")

        # Cheaper regime selection + float rejection
        sal = _base_doc(salary_by_employer=[{"id": "E1", "gross_salary_before_standard_deduction": "1200000.00"}])
        self.assertEqual(compute_independent(sal)["cheaper_regime"], "NEW")
        bad_float = _base_doc(salary_by_employer=[{"id": "E1", "gross_salary_before_standard_deduction": 1200000.0}])  # not money
        with self.assertRaises(ValueError):
            compute_independent(bad_float)

        # Claims always False
        self.assertFalse(compute_independent(sal)["claims"]["ca_approved"])
        self.assertFalse(compute_independent(sal)["claims"]["filing_ready"])

        # Preceding-day age rule: born 1966-04-01 turns 60 on 2026-03-31 -> SENIOR
        sr = _base_doc(taxpayer={"type": "INDIVIDUAL", "residency": "ROR", "dob": "1966-04-01"})
        self.assertEqual(compute_independent(sr)["by_regime"]["OLD"]["age_category"], "SENIOR")
        sr_no = _base_doc(taxpayer={"type": "INDIVIDUAL", "residency": "ROR", "dob": "1966-04-02"})
        self.assertEqual(compute_independent(sr_no)["by_regime"]["OLD"]["age_category"], "BELOW_60")

        # Params load sanity
        p = load_params()
        self.assertEqual(p["period"], "FY2025-26")


if __name__ == "__main__":
    unittest.main()
