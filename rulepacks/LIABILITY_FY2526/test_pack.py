"""Tests for LIABILITY_FY2526 (STANDARDS section 6). Standard library only.

Run from this folder:  python3 -m unittest -v
Property tests use random.Random(20261206). The oracle inside this file is an independent Fraction-based
calculator (cumulative-base slab method) written for the tests; it shares no code with reference_impl.py.
"""
from __future__ import annotations

import copy
import json
import random
import re
import sys
import unittest
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))  # so python3 -I works
import reference_impl as ri  # noqa: E402
from ici_check import PackInputError

PACK_DIR = Path(__file__).resolve().parent
VECTORS = json.loads((PACK_DIR / "vectors.json").read_text(encoding="utf-8"))
RULES = json.loads((PACK_DIR / "rules.json").read_text(encoding="utf-8"))
SOURCES = json.loads((PACK_DIR / "sources.json").read_text(encoding="utf-8"))
ICI_EXAMPLES = json.loads((PACK_DIR / "ici_examples.json").read_text(encoding="utf-8"))["examples"]
SEED = 20261206

# ---------------------------------------------------------------- independent oracle
ORACLE_TABLES = {
    "NEW": [(400000, 0), (800000, 5), (1200000, 10), (1600000, 15), (2000000, 20), (2400000, 25), (None, 30)],
    "BELOW_60": [(250000, 0), (500000, 5), (1000000, 20), (None, 30)],
    "SENIOR": [(300000, 0), (500000, 5), (1000000, 20), (None, 30)],
    "SUPER_SENIOR": [(500000, 0), (1000000, 20), (None, 30)],
}


def oracle_round10(x: Fraction) -> int:
    whole = x.numerator // x.denominator
    return whole + 10 - whole % 10 if whole % 10 >= 5 else whole - whole % 10


def oracle(regime: str, category: str, gross: Fraction, deductions: Fraction) -> dict[str, Fraction]:
    before = max(Fraction(0), gross - deductions)
    ti = Fraction(oracle_round10(before))
    rows = ORACLE_TABLES["NEW" if regime == "NEW" else category]
    base, prev, tax = Fraction(0), 0, Fraction(0)
    for upper, rate in rows:
        if upper is None or ti <= upper:
            tax = base + max(Fraction(0), ti - prev) * Fraction(rate, 100)
            break
        base += (upper - prev) * Fraction(rate, 100)
        prev = upper
    rebate = relief = Fraction(0)
    if regime == "NEW":
        if ti <= 1200000:
            rebate = min(tax, Fraction(60000))
        else:
            relief = max(Fraction(0), tax - (ti - 1200000))
    elif ti <= 500000:
        rebate = min(tax, Fraction(12500))
    after = tax - rebate - relief
    liability = after * Fraction(104, 100)
    return {"ti": ti, "tax": tax, "rebate": rebate, "relief": relief, "after": after, "liability": liability, "rounded": Fraction(oracle_round10(liability))}


def money_of(fraction: Fraction) -> str:
    assert (fraction * 100).denominator == 1
    cents = int(fraction * 100)
    return f"{cents // 100}.{cents % 100:02d}"


def contains_float(node: Any) -> bool:
    if isinstance(node, float):
        return True
    if isinstance(node, dict):
        return any(contains_float(v) for v in node.values())
    if isinstance(node, (list, tuple)):
        return any(contains_float(v) for v in node)
    return False


# ---------------------------------------------------------------- document helpers
def heads(salary: str = "0.00", **extra: Any) -> dict[str, Any]:
    h = {"salary": {"net": salary}, "house_property": {"net": "0.00"}, "business_profession": {"net": "0.00", "speculative_net": "0.00"},
         "capital_gains": {"normal_rate": "0.00", "special": []}, "other_sources": {"normal_rate": "0.00", "special": []}}
    h.update(extra)
    return h


def single(regime: str, salary: str, dob: str = "1990-01-31", category: str = "BELOW_60", deductions: str = "0.00", sections: dict[str, str] | None = None) -> dict[str, Any]:
    return {"ici_version": "0.1", "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": dob, "age_category": category}, "regime": regime,
            "heads": heads(salary), "set_off": {"applied": {}, "carry_forward_out": {}},
            "deductions": {"chapter_via_allowed": deductions, "by_section": sections or ({"80C": deductions} if Decimal(deductions) else {})},
            "exempt_income_for_rate": {"agricultural": "0.00"}, "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"}}


def dual_of(doc: dict[str, Any]) -> dict[str, Any]:
    block = {k: copy.deepcopy(doc[k]) for k in ("heads", "set_off", "deductions", "exempt_income_for_rate")}
    return {"ici_version": "0.1", "period": copy.deepcopy(doc["period"]), "taxpayer": copy.deepcopy(doc["taxpayer"]),
            "by_regime": {"NEW": copy.deepcopy(block), "OLD": copy.deepcopy(block)}, "credits": copy.deepcopy(doc["credits"])}


class VectorTests(unittest.TestCase):
    def test_every_vector_matches_exactly(self) -> None:
        for vector in VECTORS:
            expected = vector["expected"]
            with self.subTest(vector=vector["vector_id"]):
                if "error" in expected:
                    with self.assertRaises(PackInputError) as caught:
                        ri.compute(copy.deepcopy(vector["input"]))
                    self.assertEqual({"code": caught.exception.code, "field": caught.exception.field}, expected["error"])
                    continue
                out = ri.compute(copy.deepcopy(vector["input"]))
                self.assertEqual(out["status"], expected["status"])
                self.assertEqual(sorted(w["code"] for w in out["warnings"]), expected["warning_codes"])
                if expected["status"] == "SCOPE_BLOCKED":
                    self.assertIsNone(out["results"])
                    self.assertEqual(out["scope_blocked"]["code"], expected["scope_blocked"]["code"])
                    self.assertEqual([r.split(":")[0] for r in out["scope_blocked"]["reasons"]], expected["scope_blocked"]["reason_codes"])
                else:
                    self.assertEqual(out["results"], expected["results"])
                    if "order_dependent" in expected:
                        self.assertEqual(out["order_dependent"], expected["order_dependent"])
                    if "alternative_total" in expected:
                        self.assertEqual(out["alternative_total"], expected["alternative_total"])
                    self.assertIsNone(out["scope_blocked"])

    def test_vector_file_shape_and_counts(self) -> None:
        self.assertGreaterEqual(len(VECTORS), 114)
        ids = [v["vector_id"] for v in VECTORS]
        self.assertEqual(ids, [f"V-LIAB-{i:03d}" for i in range(1, len(VECTORS) + 1)])
        kinds = [v["kind"] for v in VECTORS]
        self.assertGreaterEqual(kinds.count("BOUNDARY"), 8)
        self.assertGreaterEqual(kinds.count("NEGATIVE") + kinds.count("SCOPE_BLOCKED"), 4)
        golden = [v for v in VECTORS if v["title"].startswith("Golden G")]
        self.assertEqual([v["title"][7:10].strip(": ") for v in golden], [f"G{i:02d}" for i in range(1, 31)])
        rule_ids = {r["rule_id"] for r in RULES}
        for vector in VECTORS:
            with self.subTest(vector=vector["vector_id"]):
                self.assertIn(vector["kind"], ("TYPICAL", "BOUNDARY", "NEGATIVE", "SCOPE_BLOCKED"))
                self.assertEqual(sorted(vector), sorted(["vector_id", "title", "kind", "rule_ids", "input", "expected", "derivation"] + (["boundary_of"] if vector["kind"] == "BOUNDARY" else [])))
                self.assertTrue(vector["derivation"] and all(isinstance(line, str) and line for line in vector["derivation"]))
                self.assertTrue(set(vector["rule_ids"]) <= rule_ids)
                if vector["kind"] == "BOUNDARY":
                    self.assertTrue(vector["boundary_of"])

    def test_edges_of_every_slab_are_covered_by_vectors(self) -> None:
        seen: dict[str, set[str]] = {}
        for vector in VECTORS:
            results = vector["expected"].get("results") or {}
            for regime, block in results.items():
                if regime != "regime_comparison":
                    seen.setdefault(block["slab_table"], set()).add(block["total_income_rounded"])
        for table, edges in (("NEW", (400000, 800000, 1200000, 1600000, 2000000, 2400000, 5000000)), ("OLD_BELOW_60", (250000, 500000, 1000000)),
                             ("OLD_SENIOR", (300000, 500000, 1000000)), ("OLD_SUPER_SENIOR", (500000, 1000000))):
            for edge in edges:
                for delta in (0, 10):
                    if table == "NEW" and edge == 5000000 and delta == 10:
                        continue
                    with self.subTest(table=table, edge=edge, delta=delta):
                        self.assertIn(money_of(Fraction(edge + delta)), seen[table])

    def test_vector_inputs_are_canonical_json(self) -> None:
        raw = (PACK_DIR / "vectors.json").read_text(encoding="utf-8")
        self.assertEqual(raw, json.dumps(json.loads(raw), indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        self.assertNotIn("\r", raw)


class EnvelopeAndPurityTests(unittest.TestCase):
    def test_determinism_purity_and_no_floats(self) -> None:
        for vector in VECTORS:
            if "error" in vector["expected"]:
                continue
            doc = copy.deepcopy(vector["input"])
            before = copy.deepcopy(doc)
            first = ri.compute(doc)
            with self.subTest(vector=vector["vector_id"]):
                self.assertEqual(doc, before)
                self.assertEqual(first, ri.compute(copy.deepcopy(doc)))
                self.assertFalse(contains_float(first))
                self.assertEqual(
                    sorted(first),
                    ["alternative_total", "claims", "order_dependent", "pack_id", "pack_version", "results", "scope_blocked", "status", "warnings", "workings"],
                )
                self.assertEqual((first["pack_id"], first["pack_version"]), ("LIABILITY_FY2526", "0.3.0"))
                self.assertEqual(len(first["claims"]), 8)
                self.assertTrue(all(v is False for v in first["claims"].values()))
                if first["status"] == "CALCULATED_UNAPPROVED":
                    self.assertTrue(first["workings"])
                    for step in first["workings"]:
                        self.assertRegex(step["rule_id"], r"^R-LIAB-[0-9]{2}$")
                        self.assertTrue(all(isinstance(v, str) for v in step["values"].values()))
                    regimes = [k for k in first["results"] if k != "regime_comparison"]
                    self.assertEqual(len([s for s in first["workings"] if s["step"].endswith("-07")]), len(regimes))
                else:
                    self.assertEqual(first["workings"], [])

    def test_single_document_computes_only_its_regime(self) -> None:
        out = ri.compute(single("OLD", "800000.00"))
        self.assertEqual(sorted(out["results"]), ["OLD", "regime_comparison"])
        self.assertIsNone(out["results"]["regime_comparison"])
        out = ri.compute(dual_of(single("OLD", "800000.00")))
        self.assertEqual(sorted(out["results"]), ["NEW", "OLD", "regime_comparison"])
        self.assertIn(out["results"]["regime_comparison"]["cheaper"], ("NEW", "OLD", "EQUAL"))

    def test_non_objects_are_rejected(self) -> None:
        for bad in ([], "x", None, 5, True):
            with self.subTest(bad=bad):
                with self.assertRaises(PackInputError) as caught:
                    ri.compute(bad)  # type: ignore[arg-type]
                self.assertEqual((caught.exception.code, caught.exception.field), ("NOT_AN_OBJECT", "$"))
                self.assertIsInstance(caught.exception, ValueError)


class ScopeBlockTests(unittest.TestCase):
    def blocked(self, doc: dict[str, Any]) -> tuple[str, list[str]]:
        out = ri.compute(doc)
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertIsNone(out["results"])
        return out["scope_blocked"]["code"], [r.split(":")[0] for r in out["scope_blocked"]["reasons"]]

    def test_each_reason(self) -> None:
        doc = single("NEW", "700000.00")
        doc["period"] = {"act": "ITA_2025", "income_fy": None, "assessment_year": None, "tax_year": "2026-27"}
        self.assertEqual(self.blocked(doc), ("PERIOD_NOT_SUPPORTED", ["PERIOD_NOT_SUPPORTED"]))
        doc = single("NEW", "700000.00")
        doc["period"].update({"income_fy": "2024-25", "assessment_year": "2025-26"})
        self.assertEqual(self.blocked(doc)[0], "PERIOD_NOT_SUPPORTED")
        for residency in ("RNOR", "NON_RESIDENT"):
            doc = single("NEW", "700000.00")
            doc["taxpayer"]["residency"] = residency
            self.assertEqual(self.blocked(doc), ("RESIDENCY_NOT_SUPPORTED", ["RESIDENCY_NOT_SUPPORTED"]))
        for field in (("house_property", "net"), ("business_profession", "net"), ("business_profession", "speculative_net")):
            doc = single("OLD", "700000.00")
            doc["heads"][field[0]][field[1]] = "-1.00"
            self.assertEqual(self.blocked(doc), ("SET_OFF_REQUIRED", ["SET_OFF_REQUIRED"]))
        doc = single("NEW", "700000.00")
        doc["exempt_income_for_rate"]["agricultural"] = "0.01"
        self.assertEqual(self.blocked(doc), ("AGRICULTURAL_INCOME_NOT_IN_M1", ["AGRICULTURAL_INCOME_NOT_IN_M1"]))

    def test_priority_order_and_all_reasons_listed(self) -> None:
        doc = single("OLD", "700000.00")
        doc["taxpayer"]["residency"] = "RNOR"
        doc["heads"]["house_property"]["net"] = "-5.00"
        doc["exempt_income_for_rate"]["agricultural"] = "9.00"
        code, reasons = self.blocked(doc)
        self.assertEqual(reasons, ["RESIDENCY_NOT_SUPPORTED", "SET_OFF_REQUIRED", "AGRICULTURAL_INCOME_NOT_IN_M1"])
        self.assertEqual(code, "RESIDENCY_NOT_SUPPORTED")
        doc["period"] = {"act": "ITA_2025", "income_fy": None, "assessment_year": None, "tax_year": "2026-27"}
        self.assertEqual(self.blocked(doc)[1][0], "PERIOD_NOT_SUPPORTED")

    def test_zero_and_nonzero_special_buckets_compute_in_m3(self) -> None:
        doc = single("NEW", "700000.00")
        doc["heads"]["capital_gains"]["special"] = [{"bucket": "STCG_111A", "amount": "0.00"}]
        self.assertEqual(ri.compute(doc)["status"], "CALCULATED_UNAPPROVED")
        doc2 = single("NEW", "700000.00")
        doc2["heads"]["other_sources"]["special"] = [{"bucket": "WINNINGS_115BB", "amount": "10000.00"}]
        out2 = ri.compute(doc2)
        self.assertEqual(out2["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out2["results"]["NEW"]["tax_on_special_rate_total"], "3000.00")

    def test_surcharge_limit_is_checked_on_the_rounded_total_income(self) -> None:
        for salary, expected_sur in (("5000000.00", "0.00"), ("5000004.99", "0.00"), ("5000005.00", "7.00"), ("4999995.00", "0.00")):
            with self.subTest(salary=salary):
                out = ri.compute(single("NEW", salary))
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(out["results"]["NEW"]["surcharge"], expected_sur)
        doc = dual_of(single("NEW", "5100000.00"))
        doc["by_regime"]["OLD"]["deductions"] = {"chapter_via_allowed": "200000.00", "by_section": {"80C": "200000.00"}}
        out = ri.compute(doc)
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["results"]["NEW"]["surcharge"], "70000.00")
        self.assertEqual(out["results"]["OLD"]["surcharge"], "0.00")
        doc = dual_of(single("NEW", "4900000.00"))
        doc["by_regime"]["OLD"]["heads"]["salary"]["net"] = "5100000.00"
        out_rev = ri.compute(doc)
        self.assertEqual(out_rev["results"]["NEW"]["surcharge"], "0.00")
        self.assertNotEqual(out_rev["results"]["OLD"]["surcharge"], "0.00")


class InputConformanceTests(unittest.TestCase):
    def test_ici_valid_examples_are_accepted(self) -> None:
        for example in ICI_EXAMPLES:
            if example["expect"] != "VALID":
                continue
            with self.subTest(example=example["id"]):
                out = ri.compute(copy.deepcopy(example["doc"]))
                self.assertIn(out["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))

    def test_ici_invalid_examples_are_rejected_with_the_expected_code(self) -> None:
        for example in ICI_EXAMPLES:
            if example["expect"] != "INVALID":
                continue
            with self.subTest(example=example["id"]):
                with self.assertRaises(PackInputError) as caught:
                    ri.compute(copy.deepcopy(example["doc"]))
                self.assertEqual(caught.exception.code, example["expected_error_code"])
                self.assertEqual(caught.exception.field, example["expected_field"])

    def test_warnings_of_the_contract_check_are_passed_through(self) -> None:
        out = ri.compute(single("NEW", "1000000.00", deductions="150000.00"))
        self.assertEqual([w["code"] for w in out["warnings"]], ["NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST"])
        doc = single("OLD", "1000000.00", deductions="100000.00", sections={"80C": "150000.00"})
        self.assertEqual([w["code"] for w in ri.compute(doc)["warnings"]], ["CHAPTER_VIA_BELOW_SECTIONS"])

    def test_bad_money_strings_are_rejected_in_a_head(self) -> None:
        for bad in ("-0.00", "0", "1.5", "01.00", "1e3", " 1.00", "1,000.00", "+1.00", "", "1.000", None, 1.5, True):  # not money
            doc = single("NEW", "100.00")
            doc["heads"]["salary"]["net"] = bad
            with self.subTest(bad=bad):
                with self.assertRaises(PackInputError) as caught:
                    ri.compute(doc)
                self.assertEqual((caught.exception.code, caught.exception.field), ("BAD_MONEY", "heads.salary.net"))

    def test_age_category_must_match_dob(self) -> None:
        for dob, category, ok in (("1966-04-01", "SENIOR", True), ("1966-04-01", "BELOW_60", False), ("1966-04-02", "SENIOR", False), ("1966-04-02", "BELOW_60", True),
                                  ("1946-04-01", "SUPER_SENIOR", True), ("1946-04-02", "SUPER_SENIOR", False), ("1946-04-02", "SENIOR", True)):
            with self.subTest(dob=dob, category=category):
                doc = single("OLD", "400000.00", dob=dob, category=category)
                if ok:
                    self.assertEqual(ri.compute(doc)["status"], "CALCULATED_UNAPPROVED")
                else:
                    with self.assertRaises(PackInputError) as caught:
                        ri.compute(doc)
                    self.assertEqual(caught.exception.code, "AGE_CATEGORY_MISMATCH")


class ArithmeticUnitTests(unittest.TestCase):
    def test_slab_tables_are_contiguous_start_at_zero_and_rates_never_fall(self) -> None:
        tables = [ri._NEW_SLABS] + [ri._OLD_SLABS[name] for name in ("BELOW_60", "SENIOR", "SUPER_SENIOR")]
        for table in tables:
            with self.subTest(first_row=str(table[0])):
                self.assertEqual(table[0][0], 0)
                self.assertIsNone(table[-1][1])
                for previous, current in zip(table, table[1:]):
                    self.assertEqual(previous[1], current[0])
                    self.assertLessEqual(previous[2], current[2])
                self.assertEqual(table[0][2], 0)
        self.assertEqual([row[0] for row in ri._OLD_SLABS["SUPER_SENIOR"]], [Decimal(0), Decimal(500000), Decimal(1000000)])

    def test_round_off_table(self) -> None:
        step, up = Decimal("10"), Decimal("5")
        for text, expected in (("0.00", "0"), ("4.99", "0"), ("5.00", "10"), ("5.01", "10"), ("9.99", "10"), ("10.00", "10"), ("14.50", "10"), ("15.00", "20"),
                               ("1200004.99", "1200000"), ("1200005.00", "1200010"), ("4999994.99", "4999990"), ("13035.36", "13040"), ("13014.56", "13010")):
            with self.subTest(amount=text):
                self.assertEqual(ri.round_off(Decimal(text), step, up), Decimal(expected))

    def test_slab_tax_at_every_edge_matches_the_oracle(self) -> None:
        for regime, category, table in (("NEW", "BELOW_60", ri._NEW_SLABS), ("OLD", "BELOW_60", ri._OLD_SLABS["BELOW_60"]),
                                        ("OLD", "SENIOR", ri._OLD_SLABS["SENIOR"]), ("OLD", "SUPER_SENIOR", ri._OLD_SLABS["SUPER_SENIOR"])):
            for lower, upper, _ in table:
                for edge in {lower, upper} - {None}:
                    for delta in (-10, 0, 10):
                        income = edge + delta
                        if income < 0:
                            continue
                        want = oracle(regime, category, Fraction(int(income)), Fraction(0))
                        with self.subTest(regime=regime, category=category, income=income):
                            self.assertEqual(ri.slab_tax(table, income), Decimal(want["tax"].numerator) / Decimal(want["tax"].denominator))

    def test_deductions_equal_to_gross_do_not_warn_but_larger_do(self) -> None:
        out = ri.compute(single("OLD", "150000.00", deductions="150000.00"))
        self.assertEqual(out["warnings"], [])
        self.assertEqual(out["results"]["OLD"]["total_income_rounded"], "0.00")
        out = ri.compute(single("OLD", "150000.00", deductions="150000.01"))
        self.assertIn("DEDUCTIONS_EXCEED_GROSS_TOTAL_INCOME", [w["code"] for w in out["warnings"]])
        self.assertEqual(out["results"]["OLD"]["total_income_before_rounding"], "0.00")
        self.assertEqual(out["results"]["OLD"]["chapter_via_deductions"], "150000.01")

    def test_all_heads_are_added_and_special_rate_zero_has_no_tax(self) -> None:
        doc = single("NEW", "100.00")
        doc["heads"].update({"house_property": {"net": "20.00"}, "business_profession": {"net": "30.00", "speculative_net": "40.00"},
                             "capital_gains": {"normal_rate": "50.00", "special": []}, "other_sources": {"normal_rate": "60.00", "special": []}})
        block = ri.compute(doc)["results"]["NEW"]
        self.assertEqual((block["gross_total_income"], block["tax_on_special_rate"]), ("300.00", []))

    def test_comparison_text_and_direction(self) -> None:
        doc = dual_of(single("NEW", "1300000.00"))
        doc["by_regime"]["OLD"]["deductions"] = {"chapter_via_allowed": "625000.00", "by_section": {"80C": "150000.00", "80E": "475000.00"}}
        comparison = ri.compute(doc)["results"]["regime_comparison"]
        self.assertEqual((comparison["cheaper"], comparison["difference"]), ("OLD", "28600.00"))
        self.assertEqual(len(comparison["explanation"]), 6)
        self.assertTrue(comparison["explanation"][-1].endswith("it is not advice."))
        equal = ri.compute(dual_of(single("NEW", "0.00")))["results"]["regime_comparison"]
        self.assertEqual((equal["cheaper"], equal["difference"], equal["explanation"][1]), ("EQUAL", "0.00", "Both regimes give the same figure."))


class PropertyTests(unittest.TestCase):
    def random_income(self, rng: random.Random) -> Fraction:
        return Fraction(rng.randrange(0, 5_100_000_00 // 1), 100) if rng.random() < 0.5 else Fraction(rng.randrange(0, 5_100_000))  # not money

    def test_results_match_the_independent_oracle(self) -> None:
        rng = random.Random(SEED)
        for index in range(400):
            gross = Fraction(rng.randrange(0, 5_050_000_00), 100)
            deductions = Fraction(rng.randrange(0, 600_000_00), 100) if rng.random() < 0.4 else Fraction(0)  # not money
            category = rng.choice(("BELOW_60", "SENIOR", "SUPER_SENIOR"))
            regime = rng.choice(("NEW", "OLD"))
            want = oracle(regime, category, gross, deductions)
            dob = {"BELOW_60": "1990-01-31", "SENIOR": "1960-01-01", "SUPER_SENIOR": "1940-01-01"}[category]
            doc = single(regime, money_of(gross), dob=dob, category=category, deductions=money_of(deductions), sections={"80C": money_of(deductions)} if deductions else {})
            out = ri.compute(doc)
            with self.subTest(index=index, regime=regime, category=category, gross=money_of(gross)):
                block = out["results"][regime]
                if want["ti"] > 5_000_000:
                    self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
                    self.assertGreaterEqual(Decimal(block["surcharge"]), Decimal("0.00"))
                    continue
                self.assertEqual((block["total_income_rounded"], block["tax_on_normal_income"], block["rebate_87a"], block["marginal_relief"]),
                                 (money_of(want["ti"]), money_of(want["tax"]), money_of(want["rebate"]), money_of(want["relief"])))
                self.assertEqual((block["tax_after_rebate"], block["cess"], block["tax_liability_before_rounding"], block["tax_liability_rounded"]),
                                 (money_of(want["after"]), money_of(want["after"] * Fraction(4, 100)), money_of(want["liability"]), money_of(want["rounded"])))

    def test_more_income_never_lowers_the_tax(self) -> None:
        rng = random.Random(SEED)
        for regime, category, dob in (("NEW", "BELOW_60", "1990-01-31"), ("OLD", "BELOW_60", "1990-01-31"), ("OLD", "SENIOR", "1960-01-01"), ("OLD", "SUPER_SENIOR", "1940-01-01")):
            previous = None
            incomes = sorted(Fraction(rng.randrange(0, 5_000_000_00), 100) for _ in range(150)) + [Fraction(x) for x in (400000, 500000, 500010, 1200000, 1200010)]
            for income in sorted(incomes):
                out = ri.compute(single(regime, money_of(income), dob=dob, category=category))
                liability = Decimal(out["results"][regime]["tax_liability_rounded"])
                if previous is not None:
                    with self.subTest(regime=regime, category=category, income=money_of(income)):
                        self.assertGreaterEqual(liability, previous)
                previous = liability

    def test_caps_are_never_exceeded(self) -> None:
        rng = random.Random(SEED)
        for index in range(300):
            regime = rng.choice(("NEW", "OLD"))
            income = Fraction(rng.randrange(0, 5_000_000_00), 100)
            block = ri.compute(single(regime, money_of(income)))["results"][regime]
            tax, rebate, relief, ti = (Decimal(block[k]) for k in ("tax_on_normal_income", "rebate_87a", "marginal_relief", "total_income_rounded"))
            with self.subTest(index=index, regime=regime, income=money_of(income)):
                self.assertLessEqual(rebate, Decimal("60000.00") if regime == "NEW" else Decimal("12500.00"))
                self.assertLessEqual(rebate + relief, tax)
                self.assertGreaterEqual(Decimal(block["tax_after_rebate"]), 0)
                if regime == "OLD":
                    self.assertEqual(relief, 0)
                if regime == "NEW" and relief > 0:
                    self.assertEqual(Decimal(block["tax_after_rebate"]), ti - Decimal("1200000.00"))
                if regime == "NEW" and ti > Decimal("1200000.00"):
                    self.assertLessEqual(Decimal(block["tax_after_rebate"]), tax)
                self.assertLessEqual(abs(Decimal(block["tax_liability_before_rounding"]) - Decimal(block["tax_liability_rounded"])), 5)
                self.assertEqual(Decimal(block["tax_liability_rounded"]) % 10, 0)
                self.assertEqual(Decimal(block["total_income_rounded"]) % 10, 0)

    def test_every_amount_is_a_two_decimal_string(self) -> None:
        rng = random.Random(SEED)
        for index in range(100):
            out = ri.compute(dual_of(single("NEW", money_of(Fraction(rng.randrange(0, 5_000_000_00), 100)))))
            for regime in ("NEW", "OLD"):
                for key, value in out["results"][regime].items():
                    if key not in ("slab_table", "tax_on_special_rate"):
                        with self.subTest(index=index, regime=regime, key=key):
                            if key == "net_payable_or_refund":
                                self.assertRegex(value, r"^-?(0|[1-9][0-9]*)\.[0-9]{2}$")
                                self.assertNotEqual(value, "-0.00")
                            else:
                                self.assertRegex(value, r"^(0|[1-9][0-9]*)\.[0-9]{2}$")


class PackHygieneTests(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        for name in ("pack.json", "README.md", "OPEN_QUESTIONS.md", "sources.json", "rules.json", "vectors.json", "reference_impl.py", "ici_check.py",
                     "ici_examples.json", "test_pack.py", "check_mutations.py"):
            with self.subTest(file=name):
                self.assertTrue((PACK_DIR / name).is_file())

    def test_pack_json(self) -> None:
        pack = json.loads((PACK_DIR / "pack.json").read_text(encoding="utf-8"))
        self.assertEqual((pack["pack_id"], pack["kind"], pack["owner"], pack["status"], pack["depends_on_contracts"]), ("LIABILITY_FY2526", "RULES", "DEV-04", "DRAFT_UNAPPROVED", ["ICI_0_1"]))
        self.assertTrue(pack["claims"] and all(value is False for value in pack["claims"].values()))
        self.assertEqual(
            sorted(pack["claims"]),
            ["approved", "ca_reviewed", "filing_ready", "independent_ca_approved", "measured_scale_claim", "official_utility_verified", "production_ready", "public_release_authorized"],
        )

    def test_rules_and_sources_are_consistent(self) -> None:
        source_ids = {s["id"] for s in SOURCES}
        self.assertEqual(len(source_ids), len(SOURCES))
        readings = {s["id"]: s["reading"] for s in SOURCES}
        names: set[str] = set()
        for rule in RULES:
            with self.subTest(rule=rule["rule_id"]):
                self.assertRegex(rule["rule_id"], r"^R-LIAB-[0-9]{2}$")
                self.assertEqual(sorted(rule), ["applies_if", "edge_cases", "formula", "legal_basis", "parameters", "rule_id", "statement", "status", "title"])
                self.assertIn(rule["status"], ("VERIFIED_FROM_PRIMARY", "NEEDS_VERIFICATION"))
                self.assertEqual(sorted(rule["legal_basis"]), ["ita_1961", "ita_2025"])
                for key in ("ita_1961", "ita_2025"):
                    basis = rule["legal_basis"][key]
                    self.assertTrue(basis == "UNMAPPED" or (isinstance(basis, list) and set(basis) <= source_ids))
                for name, entry in rule["parameters"].items():
                    self.assertNotIn(name, names)
                    names.add(name)
                    self.assertTrue({"value", "effective_from", "effective_to", "source"} <= set(entry))
                    self.assertIn(entry["source"], source_ids)
                if rule["status"] == "VERIFIED_FROM_PRIMARY":
                    for source in set(rule["legal_basis"]["ita_1961"]) | {e["source"] for e in rule["parameters"].values()}:
                        self.assertEqual(readings[source], "PRIMARY_TEXT_READ", msg=f"{rule['rule_id']} relies on {source}")
        for source in SOURCES:
            with self.subTest(source=source["id"]):
                self.assertEqual(sorted(source), ["checked_on", "citation", "id", "kind", "note", "reading", "url"])
                self.assertIn(source["reading"], ("PRIMARY_TEXT_READ", "OFFICIAL_SUMMARY_READ", "SECONDARY_SOURCE", "MEMORY_ONLY"))
                self.assertIn(source["kind"], ("STATUTE", "RULE", "NOTIFICATION", "CIRCULAR", "FORM_INSTRUCTION", "OFFICIAL_PAGE", "STANDARD", "OTHER"))

    def test_only_fully_read_rules_are_marked_verified(self) -> None:
        verified = {r["rule_id"] for r in RULES if r["status"] == "VERIFIED_FROM_PRIMARY"}
        self.assertEqual(verified, {"R-LIAB-04"})

    def test_no_legal_constant_is_hard_coded(self) -> None:
        source = (PACK_DIR / "reference_impl.py").read_text(encoding="utf-8")
        for digits in ("400000", "800000", "1200000", "1600000", "2000000", "2400000", "250000", "300000", "500000", "1000000", "5000000", "60000", "12500", "2025-26", "ITA_1961"):
            with self.subTest(digits=digits):
                self.assertFalse(digits in source, msg=f"possible hard-coded legal constant {digits}")

    def test_code_has_no_forbidden_constructs(self) -> None:
        for name in ("reference_impl.py", "ici_check.py"):
            source = (PACK_DIR / name).read_text(encoding="utf-8")
            for token in ("import subprocess", "import socket", "import urllib", "import http", "import requests", "import pickle", "import ctypes", "os.system",
                          "eval(", "exec(", "float(", "environ", "getenv", "datetime.now", "date.today", "time.time", "import os"):
                with self.subTest(file=name, token=token):
                    self.assertFalse(token in source, msg=f"forbidden construct present: {token}")
            self.assertEqual(source.count("open("), 1)

    def test_effective_dates_are_ordered(self) -> None:
        for rule in RULES:
            for name, entry in rule["parameters"].items():
                if entry["effective_to"] is not None:
                    with self.subTest(parameter=name):
                        self.assertLessEqual(entry["effective_from"], entry["effective_to"])
                        self.assertRegex(entry["effective_from"], r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

    def test_docs_mention_every_open_question_number(self) -> None:
        text = (PACK_DIR / "OPEN_QUESTIONS.md").read_text(encoding="utf-8")
        numbers = re.findall(r"^\*\*([0-9]+)\.", text, flags=re.M)
        self.assertEqual(numbers, [str(i) for i in range(1, len(numbers) + 1)])
        self.assertGreaterEqual(len(numbers), 8)

    def test_pack_layout_and_ici_parity(self) -> None:
        import importlib.util
        import ici_check as vendored

        for name in ("SPEC.md", "DESIGN.md", "DECISIONS.md", "GAPS.md", "scenarios.json", "make_manifest.py", "reference_model.py"):
            self.assertTrue((PACK_DIR / name).is_file(), name)

        spec = importlib.util.spec_from_file_location("liab_reference_model", PACK_DIR / "reference_model.py")
        assert spec is not None and spec.loader is not None
        rm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rm)

        vfiles = sorted((PACK_DIR / "examples" / "valid").glob("*.json"))
        ifiles = sorted((PACK_DIR / "examples" / "invalid").glob("*.json"))
        self.assertGreaterEqual(len(vfiles), 12)
        self.assertGreaterEqual(len(ifiles), 1)
        for fp in vfiles:
            out = rm.run_json(fp.read_bytes())
            self.assertIn(out["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"), fp.name)
        for fp in ifiles:
            out = rm.run_json(fp.read_bytes())
            self.assertEqual(out["status"], "INPUT_REJECTED", fp.name)

        ici_mod_path = PACK_DIR.parent / "_contracts" / "ICI_0_1" / "reference_model.py"
        if ici_mod_path.is_file():
            ispec = importlib.util.spec_from_file_location("frozen_ici_for_liab", ici_mod_path)
            assert ispec is not None and ispec.loader is not None
            ici_mod = importlib.util.module_from_spec(ispec)
            ispec.loader.exec_module(ici_mod)
            ici_examples_dir = PACK_DIR.parent / "_contracts" / "ICI_0_1" / "examples"
            for sub in ("valid", "invalid"):
                for fp in sorted((ici_examples_dir / sub).glob("*.json")):
                    doc = json.loads(fp.read_text(encoding="utf-8"))
                    f1 = [(x["code"], x["severity"], x["field"], x["rule_id"]) for x in ici_mod.validate(doc)]
                    f2 = [(x["code"], x["severity"], x["field"], x["rule_id"]) for x in vendored.validate(doc)]
                    self.assertEqual(f1, f2, msg=f"Vendored ici_check diverged from ICI_0_1 on {fp.name}")


class M3FeaturesAndAdaptersTests(unittest.TestCase):
    def test_strict_run_json_and_all_claims_false(self) -> None:
        import reference_model as rm

        base_txt = json.dumps(single("NEW", "1500000.00"))
        res_ok = rm.run_json(base_txt)
        self.assertEqual(res_ok["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(res_ok["results"]["NEW"]["tax_liability_rounded"], "109200.00")
        self.assertTrue(all(v is False for v in res_ok["claims"].values()))

        # Duplicate key, NaN, Infinity, raw float, excessive depth
        dup = base_txt.replace('"regime": "NEW"', '"regime": "NEW", "regime": "OLD"')
        self.assertEqual(rm.run_json(dup)["status"], "INPUT_REJECTED")
        nan_txt = base_txt.replace('"1500000.00"', "NaN", 1)
        inf_txt = base_txt.replace('"1500000.00"', "Infinity", 1)
        flt_txt = base_txt.replace('"1500000.00"', "1500000.5", 1)
        for bad_txt, exp_code in ((nan_txt, "BAD_JSON"), (inf_txt, "BAD_JSON"), (flt_txt, "BAD_JSON"), ("[]", "NOT_AN_OBJECT"), ("", "BAD_JSON")):
            out = rm.run_json(bad_txt)
            self.assertEqual(out["status"], "INPUT_REJECTED")
            self.assertEqual(out["results"]["error"]["code"], exp_code)
            self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_deleting_every_runtime_param_fails_closed(self) -> None:
        import reference_model as rm

        base_params = rm.load_params()
        doc = single("NEW", "6000000.00")
        doc["heads"]["capital_gains"]["special"] = [{"bucket": "STCG_111A", "amount": "50000.00"}]
        runtime_keys = [
            "supported_act",
            "supported_income_fy",
            "supported_residencies",
            "credit_heads_summed",
            "max_input_bytes",
            "max_json_depth",
            "total_income_rounding_step",
            "total_income_round_up_from_last_figure",
            "tax_rounding_step",
            "tax_round_up_from_last_figure",
            "new_regime_slabs",
            "old_regime_slabs_below_60",
            "old_regime_slabs_senior",
            "old_regime_slabs_super_senior",
            "new_rebate_income_limit",
            "new_rebate_max",
            "old_rebate_income_limit",
            "old_rebate_max",
            "cess_rate_percent",
            "special_rate_percentages",
            "shortfall_eligible_buckets",
            "shortfall_offset_order",
            "rebate_excluded_buckets_new",
            "rebate_excluded_buckets_old",
            "surcharge_bands_by_regime",
            "surcharge_capped_15_buckets",
            "surcharge_capped_15_max_rate",
            "surcharge_new_max_rate",
            "surcharge_uncapped_special_buckets",
        ]
        for pname in runtime_keys:
            with self.subTest(param=pname):
                broken = copy.deepcopy(base_params)
                del broken[pname]
                out = rm.run(doc, params=broken)
                self.assertEqual(out["status"], "SCOPE_BLOCKED")
                self.assertEqual(out["scope_blocked"]["code"], "MISSING_PARAMETER")

    def test_surcharge_override_acceptance_and_validation(self) -> None:
        import reference_model as rm

        doc = single("NEW", "6000000.00")
        fake_sur_env = {
            "pack_id": "SURCHARGE_FY2526",
            "pack_version": "0.1.0",
            "status": "CALCULATED_UNAPPROVED",
            "regime": "NEW",
            "results": {"surcharge_amount": "138000.00"},
        }
        out = rm.run(doc, surcharge_result=fake_sur_env)
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["results"]["NEW"]["surcharge"], "138000.00")
        self.assertEqual(out["results"]["NEW"]["cess"], "60720.00")
        self.assertEqual(out["results"]["NEW"]["tax_liability_rounded"], "1578720.00")

        # Distinct overridden surcharge_amount proves runtime override is actually honored (kills ignored-override mutant)
        distinct_sur = dict(fake_sur_env, results={"surcharge_amount": "140000.00"})
        out_diff = rm.run(doc, surcharge_result=distinct_sur)
        self.assertEqual(out_diff["results"]["NEW"]["surcharge"], "140000.00")
        self.assertEqual(out_diff["results"]["NEW"]["cess"], "60800.00")
        self.assertEqual(out_diff["results"]["NEW"]["tax_liability_rounded"], "1580800.00")

        # Mismatched regime rejected cleanly
        bad_sur = dict(fake_sur_env, regime="OLD")
        self.assertEqual(rm.run(doc, surcharge_result=bad_sur)["status"], "INPUT_REJECTED")

    def test_section8_adapters_and_special_fraction_oracle_200_cases(self) -> None:
        import reference_model as rm

        ri_doc = {
            "return_input_version": "1.0",
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1990-01-31"},
            "regime": "NEW",
            "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "1500000.00"}],
            "house_properties": [],
            "other_sources": {"winnings": "10000.00"},
            "credits": {"tds": "50000.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        }
        adapted = rm.from_return_input(ri_doc)
        res = rm.run(adapted)
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(res["results"]["NEW"]["tax_on_special_rate_total"], "3000.00")
        frag = rm.to_ici_part(res)
        self.assertEqual(frag["pack_id"], "LIABILITY_FY2526")
        self.assertFalse(frag["claims"]["approved"])

        rng = random.Random(12345)
        for _ in range(200):
            sal = rng.randrange(0, 1_500_000)
            stcg = rng.randrange(0, 400_000)
            ltcg = rng.randrange(0, 400_000)
            vda = rng.randrange(0, 200_000)
            tds = rng.randrange(0, 500_000)
            doc = single("NEW", f"{sal}.00")
            cg = []
            if stcg:
                cg.append({"bucket": "STCG_111A", "amount": f"{stcg}.00"})
            if ltcg:
                cg.append({"bucket": "LTCG_112A", "amount": f"{ltcg}.00"})
            if vda:
                cg.append({"bucket": "VDA_115BBH", "amount": f"{vda}.00"})
            doc["heads"]["capital_gains"]["special"] = cg
            doc["credits"]["tds"] = f"{tds}.00"
            out = rm.run(doc)
            self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
            r = out["results"]["NEW"]
            self.assertEqual(
                Decimal(r["net_tax_payable"]) - Decimal(r["refund_due"]),
                Decimal(r["tax_liability_rounded"]) - Decimal(r["credits_total"]),
            )
            self.assertEqual(Decimal(r["net_payable_or_refund"]), Decimal(r["tax_liability_rounded"]) - Decimal(r["credits_total"]))


if __name__ == "__main__":
    unittest.main()
