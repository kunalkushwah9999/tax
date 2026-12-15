"""Tests for RETURN_INPUT_V1 contract (examples, scenarios, 30 golden cases, hostile inputs, seeded properties)."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import random
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import reference_model as rm  # noqa: E402


class ReturnInputV1Tests(unittest.TestCase):
    def _load_json(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)

    def test_valid_examples_directory(self):
        valid_dir = HERE / "examples" / "valid"
        files = sorted(valid_dir.glob("*.json"))
        self.assertGreaterEqual(len(files), 15)
        for path in files:
            with self.subTest(path.name):
                raw = path.read_bytes()
                self.assertNotIn(b"\r\n", raw)
                doc = rm.parse_strict_json(raw)
                before = copy.deepcopy(doc)
                findings = rm.validate(doc)
                self.assertEqual(doc, before)
                errs = [f for f in findings if f["severity"] == "ERROR"]
                self.assertEqual(errs, [], f"{path.name}: {errs}")
                env = rm.compute(doc)
                self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
                self.assertTrue(env["results"]["valid"])
                self.assertIsNone(env["scope_blocked"])
                self.assertTrue(all(v is False for v in env["results"]["claims"].values()))

    def test_invalid_examples_and_scenarios(self):
        invalid_dir = HERE / "examples" / "invalid"
        files = sorted(invalid_dir.glob("*.json"))
        self.assertGreaterEqual(len(files), 20)
        scen_data = self._load_json(HERE / "scenarios.json")
        scenarios = {s["id"]: s for s in scen_data["scenarios"]}

        for sid in ("S-RI-01", "S-RI-02", "S-RI-03", "S-RI-04"):
            sc = scenarios[sid]
            doc = self._load_json(HERE / sc["example"])
            env = rm.compute(doc)
            self.assertTrue(env["results"]["valid"])
            if "expected_age_category" in sc:
                self.assertEqual(env["results"]["derived"]["expected_age_category"], sc["expected_age_category"])
            if "expected_total_gross_salary" in sc:
                self.assertEqual(env["results"]["derived"]["total_gross_salary"], sc["expected_total_gross_salary"])
            for wcode in sc.get("expected_warnings", []):
                self.assertIn(wcode, {w["code"] for w in env["warnings"]})

        inv_map = scenarios["S-RI-05"]["invalid_examples"]
        self.assertEqual(set(inv_map), {p.name for p in files})
        for fname, expected_code in sorted(inv_map.items()):
            with self.subTest(fname):
                findings = rm.validate_json((invalid_dir / fname).read_bytes())
                err_codes = {f["code"] for f in findings if f["severity"] == "ERROR"}
                self.assertIn(expected_code, err_codes, f"{fname}: got {err_codes}")
                env = rm.compute(rm.parse_strict_json((invalid_dir / fname).read_bytes()))
                self.assertFalse(env["results"]["valid"])

    def test_all_30_golden_cases_convert_and_validate(self):
        golden_path = ROOT / "taxdesk" / "golden_cases_v0.json"
        if not golden_path.exists():
            golden_path = Path.cwd() / "taxdesk" / "golden_cases_v0.json"
        golden = self._load_json(golden_path)
        cases = golden["cases"]
        self.assertEqual(len(cases), 30)

        age_by_id = {}
        for case in cases:
            cid = case["case_id"]
            with self.subTest(cid):
                before = copy.deepcopy(case)
                converted = rm.from_golden_case(case)
                self.assertEqual(case, before)
                for forbidden_key in ("expected", "review", "engineering_expectation", "case_id"):
                    self.assertNotIn(forbidden_key, converted)
                env = rm.compute(converted)
                self.assertTrue(env["results"]["valid"], f"{cid}: {env['results']['errors']}")
                age_by_id[cid] = env["results"]["derived"]["expected_age_category"]
                warn_codes = {w["code"] for w in env["warnings"]}
                if cid == "G26":
                    self.assertIn("RNOR_OUTSIDE_STARTER_SCOPE", warn_codes)
                if cid == "G27":
                    self.assertIn("SCREENING_SCOPE_FLAG_SET", warn_codes)
                    self.assertTrue(env["results"]["derived"]["any_screening_blocked"])
                if cid == "G28":
                    self.assertIn("SCREENING_SCOPE_FLAG_SET", warn_codes)
                if cid == "G29":
                    self.assertIn("INCOMPLETE_FACTS", warn_codes)
                    self.assertIsNone(converted["interest"]["eligible_savings"])
                if cid == "G30":
                    self.assertIn("UNCONFIRMED_DEDUCTIONS", warn_codes)
                    self.assertIn("INCOMPLETE_FACTS", warn_codes)
                    self.assertIsNone(converted["deductions"]["80C"])

        # Preceding-day age boundary checks matching golden cases G18..G22
        self.assertEqual(age_by_id["G18"], "SENIOR")
        self.assertEqual(age_by_id["G19"], "SENIOR")
        self.assertEqual(age_by_id["G20"], "BELOW_60")
        self.assertEqual(age_by_id["G21"], "SUPER_SENIOR")
        self.assertEqual(age_by_id["G22"], "SENIOR")

    def test_house_property_and_deduction_edge_cases(self):
        base = self._load_json(HERE / "examples" / "valid" / "V07_self_occupied_house_property.json")

        # DEEMED_LET_OUT with non-zero vacancy
        d = copy.deepcopy(base)
        d["house_properties"][0].update({"property_id": "HP2", "type": "DEEMED_LET_OUT", "vacancy_months": 1})
        self.assertIn("INCONSISTENT_INPUT", {f["code"] for f in rm.validate(d)})

        # Duplicate property_id
        d = copy.deepcopy(base)
        d["house_properties"].append(copy.deepcopy(d["house_properties"][0]))
        self.assertIn("DUPLICATE_PROPERTY_ID", {f["code"] for f in rm.validate(d)})

        # Ownership share out of range
        for bad_pct in ("0", "100.01", "abc"):
            d = copy.deepcopy(base)
            d["house_properties"][0]["ownership_share_percent"] = bad_pct
            self.assertIn("INVALID_PERCENT", {f["code"] for f in rm.validate(d)})

        # Unrealised rent > rent OR missing conditions flag
        d = copy.deepcopy(base)
        d["house_properties"][0].update({"type": "LET_OUT", "rent_received_or_receivable": "5000.00", "unrealised_rent": "6000.00", "unrealised_rent_conditions_met": True})
        self.assertIn("INCONSISTENT_INPUT", {f["code"] for f in rm.validate(d)})

        d = copy.deepcopy(base)
        d["house_properties"][0].update({"type": "LET_OUT", "rent_received_or_receivable": "10000.00", "unrealised_rent": "1000.00"})
        self.assertIn("MISSING_KEY", {f["code"] for f in rm.validate(d)})

        # 80C item sum mismatch & bad section key name
        d = copy.deepcopy(base)
        d["deductions"] = {"80C": "10000.00", "80D": "0.00", "80CCD_1B": "0.00", "chapter_via": {"claims": {"80C": {"items": [{"amount": "5000.00"}]}, "badKey": {}}}}
        codes = {f["code"] for f in rm.validate(d)}
        self.assertIn("INCONSISTENT_DEDUCTION", codes)
        self.assertIn("BAD_KEY_NAME", codes)

    def test_hostile_json_and_python_inputs(self):
        with self.assertRaises(rm.PackInputError) as ctx:
            rm.validate_json('{"a": 1, "a": 2}')
        self.assertEqual(ctx.exception.code, "DUPLICATE_KEY")

        with self.assertRaises(rm.PackInputError) as ctx:
            rm.validate_json('{"a": NaN}')
        self.assertEqual(ctx.exception.code, "JSON_NONFINITE")

        with self.assertRaises(rm.PackInputError) as ctx:
            rm.validate_json("\ufeff{}")
        self.assertEqual(ctx.exception.code, "INVALID_ENCODING")

        with self.assertRaises(rm.PackInputError) as ctx:
            rm.validate_json(b"\xff\xfe{}")
        self.assertEqual(ctx.exception.code, "INVALID_ENCODING")

        with self.assertRaises(rm.PackInputError) as ctx:
            rm.validate_json('{"a":' * 80 + "0" + "}" * 80)
        self.assertEqual(ctx.exception.code, "INPUT_TOO_DEEP")

        with self.assertRaises(rm.PackInputError) as ctx:
            rm.validate_json(" " * (rm.MAX_BYTES + 1))
        self.assertEqual(ctx.exception.code, "INPUT_TOO_LARGE")

        cyc: dict = {}
        cyc["self"] = cyc
        with self.assertRaises(rm.PackInputError) as ctx:
            rm.validate(cyc)
        self.assertEqual(ctx.exception.code, "CYCLIC_INPUT")

        for non_obj in ([], "hello", 123, None):
            with self.assertRaises(rm.PackInputError) as ctx:
                rm.compute(non_obj)
            self.assertEqual(ctx.exception.code, "NOT_AN_OBJECT")

        base = self._load_json(HERE / "examples" / "valid" / "V01_zero_confirmed.json")
        for hostile_money in ("+100.00", " 100.00", "1000000000000000.00"):
            d = copy.deepcopy(base)
            d["salary_by_employer"][0]["gross_salary_before_standard_deduction"] = hostile_money
            self.assertIn("BAD_MONEY", {f["code"] for f in rm.validate(d)})

    def test_determinism_and_seeded_properties(self):
        base = self._load_json(HERE / "examples" / "valid" / "V01_zero_confirmed.json")
        rng = random.Random(20261215)
        for trial in range(40):
            d = copy.deepcopy(base)
            n_emp = rng.randint(0, 4)
            emps = []
            sal_sum = Decimal("0.00")
            for idx in range(n_emp):
                rupees = rng.randint(0, 2500000)
                paise = rng.randint(0, 99)
                amt_str = f"{rupees}.{paise:02d}"
                sal_sum += Decimal(amt_str)
                emps.append({"id": f"E_{idx}", "gross_salary_before_standard_deduction": amt_str})
            d["salary_by_employer"] = emps
            sav = Decimal(f"{rng.randint(0, 20000)}.00")
            fd = Decimal(f"{rng.randint(0, 50000)}.00")
            nq = Decimal(f"{rng.randint(0, 10000)}.00")
            d["interest"] = {"eligible_savings": f"{sav:.2f}", "eligible_bank_fd": f"{fd:.2f}", "nonqualifying_deposit": f"{nq:.2f}"}
            d["other_sources"]["interest_savings"] = f"{sav:.2f}"
            d["other_sources"]["interest_deposits"] = f"{fd + nq:.2f}"
            env1 = rm.compute(d)
            env2 = rm.compute(copy.deepcopy(d))
            self.assertEqual(json.dumps(env1, sort_keys=True), json.dumps(env2, sort_keys=True), f"trial {trial}")
            self.assertTrue(env1["results"]["valid"])
            self.assertEqual(env1["results"]["derived"]["total_gross_salary"], f"{sal_sum:.2f}")


if __name__ == "__main__":
    unittest.main()
