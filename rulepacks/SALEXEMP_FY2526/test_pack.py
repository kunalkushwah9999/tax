"""Comprehensive test suite for SALEXEMP_FY2526 (stdlib unittest + Fraction oracle + 30 golden cases)."""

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

import reference_model as sal


def _oracle_paisa_round(f: Fraction) -> Fraction:
    cents = f * 100
    num = cents.numerator
    den = cents.denominator
    q, r = divmod(num, den)
    if r * 2 >= den:
        q += 1
    return Fraction(q, 100)


def _oracle_salary(doc: dict) -> dict[str, str]:
    emps = doc["salary_by_employer"]
    gross = sum((Fraction(e["gross_salary_before_standard_deduction"]) for e in emps), Fraction(0))
    pt_paid = sum((Fraction(e.get("professional_tax_paid", "0.00")) for e in emps), Fraction(0))
    hra_old = Fraction(0)
    for e in emps:
        h = e.get("hra_details")
        if h:
            basic = Fraction(h["basic_plus_da"])
            recv = Fraction(h["hra_received"])
            rent = Fraction(h["rent_paid"])
            if recv > 0 and rent > 0 and basic > 0:
                l1 = recv
                l2 = max(Fraction(0), rent - _oracle_paisa_round(basic * Fraction(1, 10)))
                ratio = Fraction(1, 2) if h["is_metro"] else Fraction(2, 5)
                l3 = _oracle_paisa_round(basic * ratio)
                hra_old += min(l1, l2, l3)

    regs = ("NEW", "OLD") if doc["regime"] == "DUAL" else (doc["regime"],)
    out = {}
    for reg in regs:
        if reg == "NEW":
            after_ex = gross
            std = min(after_ex, Fraction(75000))
            pt = Fraction(0)
        else:
            after_ex = max(Fraction(0), gross - hra_old)
            std = min(after_ex, Fraction(50000))
            rem = max(Fraction(0), after_ex - std)
            pt = min(rem, pt_paid, Fraction(2500))
        net = max(Fraction(0), after_ex - std - pt)
        cents = int(round(net * 100))
        out[reg] = f"{cents // 100}.{cents % 100:02d}"
    return out


class TestSalExempFy2526(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.vdir = PACK_DIR / "examples" / "valid"
        self.idir = PACK_DIR / "examples" / "invalid"
        self.v06 = json.loads((self.vdir / "V06_above_cap_dual_1275000.json").read_text(encoding="utf-8"))

    def test_valid_examples_and_fraction_oracle(self) -> None:
        files = sorted(self.vdir.glob("*.json"))
        self.assertGreaterEqual(len(files), 14)
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                out = sal.run_json(raw)
                self.assertIn(out["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))
                if out["status"] == "CALCULATED_UNAPPROVED":
                    for k, v in out["results"]["claims"].items():
                        self.assertIs(v, False)
                    doc = json.loads(raw.decode("utf-8"))
                    want = _oracle_salary(doc)
                    for reg, net_str in want.items():
                        self.assertEqual(out["results"]["by_regime"][reg]["salary_net"], net_str)
                else:
                    for k, v in out["scope_blocked"]["claims"].items():
                        self.assertIs(v, False)

    def test_invalid_examples_rejected(self) -> None:
        files = sorted(self.idir.glob("*.json"))
        self.assertGreaterEqual(len(files), 16)
        expected = {
            "I01_wrong_period.json": "PERIOD_NOT_SUPPORTED",
            "I02_wrong_act.json": "ACT_NOT_SUPPORTED",
            "I03_bad_regime.json": "BAD_REGIME",
            "I04_duplicate_employer_id.json": "DUPLICATE_EMPLOYER_ID",
            "I05_negative_gross.json": "BAD_MONEY",
            "I06_negative_zero_gross.json": "BAD_MONEY",
            "I07_one_decimal_gross.json": "BAD_MONEY",
            "I08_unicode_digits_gross.json": "BAD_MONEY",
            "I09_negative_pt.json": "BAD_MONEY",
            "I10_hra_exceeds_gross.json": "HRA_EXCEEDS_GROSS_SALARY",
            "I11_hra_is_metro_string.json": "BAD_TYPE",
            "I12_unknown_top_key.json": "UNKNOWN_FIELD",
            "I13_unknown_employer_key.json": "UNKNOWN_FIELD",
            "I14_missing_salary_list.json": "MISSING_FIELD",
            "I15_empty_employer_id.json": "BAD_EMPLOYER_ID",
            "I16_non_bool_unmodelled_flag.json": "BAD_TYPE",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                out = sal.run_json(fp.read_bytes())
                self.assertEqual(out["status"], "INPUT_REJECTED", msg=fp.name)
                self.assertEqual(out["results"]["error"]["code"], expected[fp.name])

    def test_scenarios(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(scenarios), 14)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                out = sal.run_json((PACK_DIR / sc["file"]).read_bytes())
                self.assertEqual(out["status"], sc["expect_status"])
                if sc["expect_status"] == "CALCULATED_UNAPPROVED":
                    for reg, net_val in sc["expected_net"].items():
                        self.assertEqual(out["results"]["by_regime"][reg]["salary_net"], net_val)
                elif sc["expect_status"] == "INPUT_REJECTED":
                    self.assertEqual(out["results"]["error"]["code"], sc["expected_error"])

    def test_hostile_inputs(self) -> None:
        vbytes = (self.vdir / "V06_above_cap_dual_1275000.json").read_bytes()
        for label, payload, code in (
            ("bom", b"\xef\xbb\xbf" + vbytes, "BAD_JSON"),
            ("bad_utf8", b"\xff\xfe" + vbytes, "BAD_JSON"),
            ("trailing", vbytes + b"{}", "BAD_JSON"),
            ("dup_key", b'{"period":"FY2025-26","period":"FY2025-26"}', "DUPLICATE_KEY"),
            ("float_json", vbytes.replace(b'"1275000.00"', b"1275000.5"), "BAD_NUMBER"),
            ("nan_json", b'{"a":NaN}', "BAD_NUMBER"),
            ("oversize", b" " * (sal.PARAMS["max_json_bytes"] + 1), "BODY_TOO_LARGE"),
            ("deep", '{"a":' * 18 + "1" + "}" * 18, "BAD_JSON"),
        ):
            with self.subTest(raw=label):
                out = sal.run_json(payload)
                self.assertEqual(out["status"], "INPUT_REJECTED")
                self.assertEqual(out["results"]["error"]["code"], code)

        for name, bad_doc in (
            ("non_dict", ["bad"]),
            ("too_many_employers", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": f"E{i}", "gross_salary_before_standard_deduction": "0.00"} for i in range(21)]}),
            ("python_float", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": float("100.5")}]}),  # not money
            ("newline_money", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "100.00\n"}]}),
            ("exp_money", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "1e3"}]}),
            ("leading_zero", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "0100.00"}]}),
            ("bad_emp_id_chars", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "bad id!", "gross_salary_before_standard_deduction": "100.00"}]}),
            ("pt_bool", {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "100.00", "professional_tax_paid": True}]}),
        ):
            with self.subTest(py=name):
                out = sal.run(bad_doc)
                self.assertEqual(out["status"], "INPUT_REJECTED")

    def test_seeded_properties_and_oracle(self) -> None:
        rng = random.Random(20261215)
        for trial in range(40):
            n_emp = rng.randint(0, 4)
            emps = []
            for i in range(n_emp):
                g_paise = rng.randint(0, 30000000)
                pt_paise = rng.randint(0, 500000)
                entry = {
                    "id": f"EMP_{i}",
                    "gross_salary_before_standard_deduction": f"{g_paise // 100}.{g_paise % 100:02d}",
                    "professional_tax_paid": f"{pt_paise // 100}.{pt_paise % 100:02d}",
                }
                if g_paise > 0 and trial % 2 == 0:
                    basic_p = rng.randint(0, g_paise)
                    hra_p = rng.randint(0, g_paise - basic_p)
                    rent_p = rng.randint(0, g_paise)
                    entry["hra_details"] = {
                        "basic_plus_da": f"{basic_p // 100}.{basic_p % 100:02d}",
                        "hra_received": f"{hra_p // 100}.{hra_p % 100:02d}",
                        "rent_paid": f"{rent_p // 100}.{rent_p % 100:02d}",
                        "is_metro": (i % 2 == 0),
                    }
                emps.append(entry)
            doc = {"period": "FY2025-26", "act": "ITA_1961", "regime": "DUAL", "salary_by_employer": emps}
            out1 = sal.run(doc)
            out2 = sal.run(doc)
            self.assertEqual(out1, out2)
            self.assertEqual(out1["status"], "CALCULATED_UNAPPROVED")
            want = _oracle_salary(doc)
            self.assertEqual(out1["results"]["by_regime"]["NEW"]["salary_net"], want["NEW"])
            self.assertEqual(out1["results"]["by_regime"]["OLD"]["salary_net"], want["OLD"])

    def test_golden_cases_salary_and_ici_parity(self) -> None:
        repo_root = PACK_DIR.parent.parent
        gc_path = repo_root / "taxdesk" / "golden_cases_v0.json"
        ici_path = repo_root / "rulepacks" / "_contracts" / "ICI_0_1" / "reference_model.py"
        ici_v01 = repo_root / "rulepacks" / "_contracts" / "ICI_0_1" / "examples" / "valid" / "V01_standards_section5_skeleton.json"
        if not (gc_path.is_file() and ici_path.is_file()):
            self.skipTest("Golden cases or ICI_0_1 not present in isolated copy")

        gc = json.loads(gc_path.read_text(encoding="utf-8"))
        spec = importlib.util.spec_from_file_location("frozen_ici_sal", ici_path)
        assert spec is not None and spec.loader is not None
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)
        template = json.loads(ici_v01.read_text(encoding="utf-8"))

        self.assertEqual(len(gc["cases"]), 30)
        for case in gc["cases"]:
            with self.subTest(case=case["case_id"]):
                reg = "DUAL" if case["regime"] == "BOTH" else case["regime"]
                s_in = {
                    "period": "FY2025-26",
                    "act": "ITA_1961",
                    "regime": reg,
                    "salary_by_employer": case["salary_by_employer"],
                }
                out = sal.run(s_in)
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", msg=case["case_id"])
                if reg == "NEW":
                    ici_doc = copy.deepcopy(template)
                    ici_doc["regime"] = "NEW"
                    ici_doc["heads"]["salary"]["net"] = out["results"]["by_regime"]["NEW"]["heads"]["salary"]["net"]
                    self.assertTrue(ici_mod.compute(ici_doc)["results"]["valid"])
                elif reg == "OLD":
                    ici_doc = copy.deepcopy(template)
                    ici_doc["regime"] = "OLD"
                    ici_doc["heads"]["salary"]["net"] = out["results"]["by_regime"]["OLD"]["heads"]["salary"]["net"]
                    self.assertTrue(ici_mod.compute(ici_doc)["results"]["valid"])
                else:
                    self.assertIn("NEW", out["results"]["by_regime"])
                    self.assertIn("OLD", out["results"]["by_regime"])


if __name__ == "__main__":
    unittest.main()
