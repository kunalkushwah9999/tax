"""Tests for ICI_0_1 (STANDARDS section 6). Standard library only.

Run from this folder:  python3 -m unittest -v
Rule ids R-ICI-01 .. R-ICI-12 are explained in SPEC.md. Property tests use random.Random(20261206).
"""
from __future__ import annotations

import copy
import json
import random
import re
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import reference_model as rm

PACK_DIR = Path(__file__).resolve().parent
SCENARIOS = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((PACK_DIR / "ici.schema.json").read_text(encoding="utf-8"))
SPEC_TEXT = (PACK_DIR / "SPEC.md").read_text(encoding="utf-8")
PERIOD_END = date(2026, 3, 31)
DYNAMIC_MAPS = ("by_section", "applied", "carry_forward_out")
SEED = 20261206


def load_example(relative: str) -> dict[str, Any]:
    return json.loads((PACK_DIR / relative).read_text(encoding="utf-8"))


def example(example_id: str) -> dict[str, Any]:
    for entry in SCENARIOS["valid"] + SCENARIOS["invalid"]:
        if entry["id"] == example_id:
            return load_example(entry["file"])
    raise KeyError(example_id)


def errors_of(doc: Any) -> list[dict[str, str]]:
    return [f for f in rm.validate(doc) if f["severity"] == "ERROR"]


def warnings_of(doc: Any) -> list[dict[str, str]]:
    return [f for f in rm.validate(doc) if f["severity"] == "WARNING"]


def pairs(findings: list[dict[str, str]]) -> set[tuple[str, str]]:
    return {(f["code"], f["field"]) for f in findings}


def field_of(path: tuple[Any, ...]) -> str:
    text = ""
    for part in path:
        text += f"[{part}]" if isinstance(part, int) else (("." if text else "") + part)
    return text


def walk(node: Any, path: tuple[Any, ...] = ()) -> Iterator[tuple[tuple[Any, ...], Any]]:
    yield path, node
    if isinstance(node, dict):
        for key in sorted(node):
            yield from walk(node[key], path + (key,))
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from walk(item, path + (index,))


def get_at(doc: Any, path: tuple[Any, ...]) -> Any:
    for part in path:
        doc = doc[part]
    return doc


def with_value(doc: Any, path: tuple[Any, ...], value: Any) -> Any:
    clone = copy.deepcopy(doc)
    get_at(clone, path[:-1])[path[-1]] = value
    return clone


def without(doc: Any, path: tuple[Any, ...]) -> Any:
    clone = copy.deepcopy(doc)
    del get_at(clone, path[:-1])[path[-1]]
    return clone


def relative_field(field: str) -> str:
    for prefix in ("by_regime.NEW.", "by_regime.OLD."):
        if field.startswith(prefix):
            return field[len(prefix):]
    return field


def money_leaves(doc: Any) -> list[tuple[Any, ...]]:
    return [path for path, value in walk(doc) if isinstance(value, str) and rm.is_money(value)]


def contains_float(node: Any) -> bool:
    if isinstance(node, float):
        return True
    if isinstance(node, dict):
        return any(contains_float(v) for v in node.values())
    if isinstance(node, list):
        return any(contains_float(v) for v in node)
    return False


BASE_IDS = ("V03", "V07", "V09", "V10", "V11", "V15", "V16")


class ScenarioTests(unittest.TestCase):
    def test_example_counts_and_files(self) -> None:
        self.assertGreaterEqual(len(SCENARIOS["valid"]), 8)
        self.assertGreaterEqual(len(SCENARIOS["invalid"]), 8)
        listed = {e["file"] for e in SCENARIOS["valid"] + SCENARIOS["invalid"]}
        self.assertEqual(len(listed), len(SCENARIOS["valid"]) + len(SCENARIOS["invalid"]))
        on_disk = {str(p.relative_to(PACK_DIR)).replace("\\", "/") for p in (PACK_DIR / "examples").rglob("*.json")}
        self.assertEqual(listed, on_disk)
        for entry in SCENARIOS["invalid"]:
            self.assertTrue(entry["reason"].strip())
            self.assertTrue(entry["expected_error_code"])

    def test_valid_examples_have_no_errors_and_expected_warnings(self) -> None:
        for entry in SCENARIOS["valid"]:
            doc = load_example(entry["file"])
            with self.subTest(example=entry["id"]):
                self.assertEqual(errors_of(doc), [])
                self.assertEqual(sorted(f["code"] for f in warnings_of(doc)), entry["expected_warning_codes"])
                self.assertTrue(rm.compute(doc)["results"]["valid"])

    def test_invalid_examples_have_exactly_the_expected_error(self) -> None:
        for entry in SCENARIOS["invalid"]:
            doc = load_example(entry["file"])
            found = errors_of(doc)
            with self.subTest(example=entry["id"]):
                self.assertEqual({f["code"] for f in found}, {entry["expected_error_code"]})
                self.assertIn((entry["expected_error_code"], entry["expected_field"]), pairs(found))
                self.assertFalse(rm.compute(doc)["results"]["valid"])

    def test_example_files_are_canonical_json(self) -> None:
        for path in sorted((PACK_DIR / "examples").rglob("*.json")):
            raw = path.read_bytes().decode("utf-8")
            with self.subTest(file=path.name):
                self.assertEqual(raw, json.dumps(json.loads(raw), indent=2, sort_keys=True, ensure_ascii=False) + "\n")
                self.assertNotIn("\r", raw)

    def test_skeleton_from_standards_section_5_validates_unchanged(self) -> None:
        doc = example("V01")
        self.assertEqual(doc["heads"]["capital_gains"]["special"], [{"bucket": "STCG_111A", "amount": "0.00"}])
        self.assertEqual(rm.validate(doc), [])


class AgeCategoryTests(unittest.TestCase):
    TABLE_2026 = (
        ("2000-10-15", "BELOW_60"), ("2026-03-31", "BELOW_60"), ("1966-04-02", "BELOW_60"), ("1966-04-01", "SENIOR"),
        ("1966-03-31", "SENIOR"), ("1965-07-15", "SENIOR"), ("1947-04-02", "SENIOR"), ("1946-04-02", "SENIOR"),
        ("1946-04-01", "SUPER_SENIOR"), ("1946-03-31", "SUPER_SENIOR"), ("1900-01-01", "SUPER_SENIOR"),
        ("1960-02-29", "SENIOR"), ("1968-02-29", "BELOW_60"),
    )

    def test_age_category_table_for_fy_2025_26(self) -> None:
        for dob, expected in self.TABLE_2026:
            with self.subTest(dob=dob):
                self.assertEqual(rm.age_category_for(date.fromisoformat(dob), PERIOD_END), expected)

    def test_age_category_table_for_next_year(self) -> None:
        end = date(2027, 3, 31)
        for dob, expected in (("1967-04-01", "SENIOR"), ("1967-04-02", "BELOW_60"), ("1947-04-01", "SUPER_SENIOR"), ("1947-04-02", "SENIOR")):
            with self.subTest(dob=dob):
                self.assertEqual(rm.age_category_for(date.fromisoformat(dob), end), expected)

    def test_attained_on_uses_the_preceding_day(self) -> None:
        self.assertEqual(rm.attained_on(date(1966, 4, 1), 60), date(2026, 3, 31))
        self.assertEqual(rm.attained_on(date(1946, 4, 2), 80), date(2026, 4, 1))

    def test_leap_day_birthday_anniversary_is_first_of_march(self) -> None:
        self.assertEqual(rm.attained_on(date(2000, 2, 29), 18), date(2018, 2, 28))
        self.assertEqual(rm.attained_on(date(2000, 2, 29), 20), date(2020, 2, 28))

    def test_validator_rejects_wrong_category_in_every_direction(self) -> None:
        base = example("V02")
        for dob, expected in self.TABLE_2026:
            for category in rm.AGE_CATEGORIES:
                doc = copy.deepcopy(base)
                doc["taxpayer"].update({"dob": dob, "age_category": category})
                with self.subTest(dob=dob, category=category):
                    codes = {f["code"] for f in errors_of(doc)}
                    self.assertEqual(codes, set() if category == expected else {"AGE_CATEGORY_MISMATCH"})

    def test_dob_sanity_bound_is_a_warning_at_the_edge(self) -> None:
        doc = example("V04")
        doc["taxpayer"]["dob"] = "1900-01-01"
        self.assertEqual(warnings_of(doc), [])
        doc["taxpayer"]["dob"] = "1899-12-31"
        self.assertEqual([f["code"] for f in warnings_of(doc)], ["DOB_IMPLAUSIBLE"])
        self.assertEqual(errors_of(doc), [])

    def test_bad_dates_are_rejected(self) -> None:
        for text in ("2000-02-30", "2000-13-01", "20001015", "2000-1-5", "", " 2000-10-15", 20001015, None):
            doc = example("V02")
            doc["taxpayer"]["dob"] = text
            with self.subTest(dob=text):
                self.assertEqual(pairs(errors_of(doc)), {("BAD_DATE", "taxpayer.dob")})


class MoneyTests(unittest.TestCase):
    def test_valid_money_strings(self) -> None:
        for text in ("0.00", "1.00", "0.05", "125000.00", "999999999999999.99", "-5000.00", "-0.01"):
            with self.subTest(text=text):
                self.assertTrue(rm.is_money(text))

    def test_invalid_money_values(self) -> None:
        for value in ("", "0", "0.0", "00.00", "01.00", "1,000.00", "1e3", " 1.00", "1.00 ", "-0.00", "+1.00", "1.000", ".50", "1.",
                      "1000000000000000.00", "Rs 1.00", None, 1.0, 1, True, False, [], {}, "NaN"):
            with self.subTest(value=value):
                self.assertFalse(rm.is_money(value))

    def test_negative_money_everywhere(self) -> None:
        for base_id in BASE_IDS:
            base = example(base_id)
            for path in money_leaves(base):
                mutated = with_value(base, path, "-1.00")
                signed = relative_field(field_of(path)) in rm.SIGNED_FIELDS
                found = errors_of(mutated)
                with self.subTest(base=base_id, field=field_of(path)):
                    if signed:
                        self.assertNotIn("NEGATIVE_NOT_ALLOWED", {f["code"] for f in found})
                    else:
                        self.assertEqual(pairs(found), {("NEGATIVE_NOT_ALLOWED", field_of(path))})

    def test_float_and_bool_money_everywhere(self) -> None:
        for base_id in BASE_IDS:
            base = example(base_id)
            for path in money_leaves(base):
                for bad in (1.5, True, 7, "1.5"):
                    mutated = with_value(base, path, bad)
                    with self.subTest(base=base_id, field=field_of(path), bad=bad):
                        self.assertEqual(pairs(errors_of(mutated)), {("BAD_MONEY", field_of(path))})

    def test_signed_fields_are_exactly_the_three_loss_fields(self) -> None:
        self.assertEqual(rm.SIGNED_FIELDS, {"heads.house_property.net", "heads.business_profession.net", "heads.business_profession.speculative_net"})


class StructureTests(unittest.TestCase):
    def test_missing_key_everywhere(self) -> None:
        for base_id in BASE_IDS:
            base = example(base_id)
            for path, _ in walk(base):
                if not path:
                    continue
                parent_path = path[:-1]
                parent = get_at(base, parent_path)
                if not isinstance(parent, dict) or (parent_path and parent_path[-1] in DYNAMIC_MAPS):
                    continue
                expected_field = "regime" if path in (("regime",), ("by_regime",)) else field_of(path)
                with self.subTest(base=base_id, field=field_of(path)):
                    self.assertIn(("MISSING_KEY", expected_field), pairs(errors_of(without(base, path))))

    def test_unknown_key_everywhere(self) -> None:
        for base_id in BASE_IDS:
            base = example(base_id)
            for path, value in walk(base):
                if not isinstance(value, dict) or (path and path[-1] in DYNAMIC_MAPS):
                    continue
                target = path + ("zzz_extra",)
                with self.subTest(base=base_id, field=field_of(target)):
                    self.assertEqual(pairs(errors_of(with_value(base, target, "x"))), {("UNKNOWN_KEY", field_of(target))})

    def test_wrong_container_type_everywhere(self) -> None:
        for base_id in BASE_IDS:
            base = example(base_id)
            for path, value in walk(base):
                if not path or not isinstance(value, (dict, list)):
                    continue
                replacement: Any = [] if isinstance(value, dict) else {}
                with self.subTest(base=base_id, field=field_of(path)):
                    self.assertIn(("WRONG_TYPE", field_of(path)), pairs(errors_of(with_value(base, path, replacement))))

    def test_non_objects_are_rejected(self) -> None:
        for bad in ([], "x", None, 5, 1.5, True):
            with self.subTest(bad=bad):
                self.assertEqual(rm.validate(bad)[0]["code"], "NOT_AN_OBJECT")
                with self.assertRaises(rm.PackInputError) as caught:
                    rm.compute(bad)  # type: ignore[arg-type]
                self.assertEqual(caught.exception.code, "NOT_AN_OBJECT")
                self.assertEqual(caught.exception.field, "$")
                self.assertIsInstance(caught.exception, ValueError)

    def test_version_must_match(self) -> None:
        for bad in ("0.2", "", "0.1.0", 0.1, None):
            doc = example("V02")
            doc["ici_version"] = bad
            with self.subTest(version=bad):
                self.assertEqual(pairs(errors_of(doc)), {("BAD_VERSION", "ici_version")})

    def test_enum_fields(self) -> None:
        doc = example("V02")
        for key, bad in (("type", "HUF"), ("residency", "ROR "), ("age_category", "senior")):
            mutated = copy.deepcopy(doc)
            mutated["taxpayer"][key] = bad
            with self.subTest(key=key):
                self.assertIn(("BAD_ENUM", f"taxpayer.{key}"), pairs(errors_of(mutated)))
        for bad in ("new", "BOTH", None, 1):
            mutated = copy.deepcopy(doc)
            mutated["regime"] = bad
            with self.subTest(regime=bad):
                self.assertEqual(pairs(errors_of(mutated)), {("BAD_ENUM", "regime")})
        for residency in rm.RESIDENCIES:
            mutated = copy.deepcopy(doc)
            mutated["taxpayer"]["residency"] = residency
            self.assertEqual(errors_of(mutated), [])


class PeriodTests(unittest.TestCase):
    P1961 = {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None}
    P2025 = {"act": "ITA_2025", "income_fy": None, "assessment_year": None, "tax_year": "2026-27"}

    def check(self, period: dict[str, Any], expected: set[tuple[str, str]]) -> None:
        doc = example("V02")
        doc["period"] = period
        self.assertEqual(pairs(errors_of(doc)), expected, msg=str(period))

    def test_period_table(self) -> None:
        def variant(base: dict[str, Any], **changes: Any) -> dict[str, Any]:
            return {**base, **changes}
        table = (
            (self.P1961, set()), (self.P2025, set()),
            (variant(self.P1961, income_fy="2025-27"), {("BAD_PERIOD", "period.income_fy")}),
            (variant(self.P1961, income_fy="2025-26 "), {("BAD_PERIOD", "period.income_fy")}),
            (variant(self.P1961, income_fy=None), {("BAD_PERIOD", "period.income_fy")}),
            (variant(self.P1961, assessment_year="2027-28"), {("BAD_PERIOD", "period.assessment_year")}),
            (variant(self.P1961, assessment_year="2025-26"), {("BAD_PERIOD", "period.assessment_year")}),
            (variant(self.P1961, tax_year="2026-27"), {("BAD_PERIOD", "period.tax_year")}),
            (variant(self.P2025, income_fy="2025-26"), {("BAD_PERIOD", "period.income_fy")}),
            (variant(self.P2025, assessment_year="2026-27"), {("BAD_PERIOD", "period.assessment_year")}),
            (variant(self.P2025, tax_year=None), {("BAD_PERIOD", "period.tax_year")}),
            (variant(self.P2025, tax_year="2026-28"), {("BAD_PERIOD", "period.tax_year")}),
            (variant(self.P1961, act="ITA_1999"), {("BAD_ENUM", "period.act")}),
            (variant(self.P1961, zzz="x"), {("UNKNOWN_KEY", "period.zzz")}),
            (variant(self.P1961, income_fy="1899-00", assessment_year="1900-01"), {("BAD_PERIOD", "period.income_fy")}),
        )
        for period, expected in table:
            with self.subTest(period=period):
                self.check(period, expected)

    def test_century_wrap_and_derived_period_end(self) -> None:
        doc = example("V02")
        doc["period"] = {"act": "ITA_1961", "income_fy": "2099-00", "assessment_year": "2100-01", "tax_year": None}
        doc["taxpayer"]["dob"] = "2095-01-01"
        self.assertEqual(errors_of(doc), [])
        self.assertEqual(rm.compute(doc)["results"]["derived"]["period_end"], "2100-03-31")
        self.assertEqual(rm.compute(example("V02"))["results"]["derived"]["period_end"], "2026-03-31")
        self.assertEqual(rm.compute(example("V15"))["results"]["derived"]["period_end"], "2027-03-31")

    def test_dob_on_and_after_period_end(self) -> None:
        for dob, expected in (("2026-03-31", set()), ("2026-04-01", {("DOB_AFTER_PERIOD_END", "taxpayer.dob")})):
            doc = example("V02")
            doc["taxpayer"]["dob"] = dob
            with self.subTest(dob=dob):
                self.assertEqual(pairs(errors_of(doc)), expected)


class DualAndRegimeTests(unittest.TestCase):
    def test_regime_keys(self) -> None:
        single, dual = example("V02"), example("V10")
        both = copy.deepcopy(single)
        both["by_regime"] = copy.deepcopy(dual["by_regime"])
        self.assertEqual(pairs(errors_of(both)), {("REGIME_CONFLICT", "regime")})
        neither = copy.deepcopy(single)
        del neither["regime"]
        self.assertEqual(pairs(errors_of(neither)), {("MISSING_KEY", "regime")})
        self.assertEqual(rm.compute(single)["results"]["document_kind"], "SINGLE")
        self.assertEqual(rm.compute(dual)["results"]["document_kind"], "DUAL")

    def test_dual_requires_exactly_new_and_old(self) -> None:
        dual = example("V10")
        extra = copy.deepcopy(dual)
        extra["by_regime"]["BOTH"] = copy.deepcopy(dual["by_regime"]["NEW"])
        self.assertEqual(pairs(errors_of(extra)), {("UNKNOWN_KEY", "by_regime.BOTH")})
        for regime in ("NEW", "OLD"):
            missing = copy.deepcopy(dual)
            del missing["by_regime"][regime]
            self.assertEqual(pairs(errors_of(missing)), {("MISSING_KEY", f"by_regime.{regime}")})

    def test_dual_blocks_are_validated_separately(self) -> None:
        dual = example("V10")
        broken = with_value(dual, ("by_regime", "OLD", "heads", "salary", "net"), "-1.00")
        self.assertEqual(pairs(errors_of(broken)), {("NEGATIVE_NOT_ALLOWED", "by_regime.OLD.heads.salary.net")})
        broken = with_value(dual, ("by_regime", "NEW", "heads", "salary", "net"), "-1.00")
        self.assertEqual(pairs(errors_of(broken)), {("NEGATIVE_NOT_ALLOWED", "by_regime.NEW.heads.salary.net")})

    def test_dual_loss_warning_names_the_regime_block(self) -> None:
        dual = with_value(example("V10"), ("by_regime", "OLD", "heads", "house_property", "net"), "-10.00")
        self.assertEqual(errors_of(dual), [])
        self.assertEqual(pairs(warnings_of(dual)), {("SET_OFF_PENDING", "by_regime.OLD.heads.house_property.net")})


class SetOffAndBucketTests(unittest.TestCase):
    def test_pending_versus_ambiguous(self) -> None:
        pending = example("V08")
        self.assertEqual(pairs(warnings_of(pending)), {("SET_OFF_PENDING", "heads.house_property.net")})
        ambiguous = with_value(pending, ("set_off", "applied", "HP_LOSS_AGAINST_SALARY"), "1.00")
        self.assertEqual(pairs(errors_of(ambiguous)), {("SET_OFF_AMBIGUOUS", "set_off.applied")})
        self.assertEqual(warnings_of(ambiguous), [])
        recorded_but_nonnegative = example("V09")
        self.assertEqual(rm.validate(recorded_but_nonnegative), [])

    def test_set_off_key_names(self) -> None:
        doc = example("V09")
        doc["set_off"]["applied"]["hp_loss"] = "1.00"
        self.assertEqual(pairs(errors_of(doc)), {("BAD_KEY_NAME", "set_off.applied.hp_loss")})

    def test_buckets_belong_to_their_head(self) -> None:
        for bucket in rm.BUCKETS["capital_gains"]:
            doc = example("V02")
            doc["heads"]["capital_gains"]["special"] = [{"bucket": bucket, "amount": "1.00"}]
            doc["heads"]["other_sources"]["special"] = [{"bucket": bucket, "amount": "1.00"}]
            with self.subTest(bucket=bucket):
                self.assertEqual(pairs(errors_of(doc)), {("BAD_BUCKET", "heads.other_sources.special[0].bucket")})
        for bucket in rm.BUCKETS["other_sources"]:
            doc = example("V02")
            doc["heads"]["capital_gains"]["special"] = [{"bucket": bucket, "amount": "1.00"}]
            with self.subTest(bucket=bucket):
                self.assertEqual(pairs(errors_of(doc)), {("BAD_BUCKET", "heads.capital_gains.special[0].bucket")})
        doc = example("V02")
        doc["heads"]["capital_gains"]["special"] = [{"bucket": 5, "amount": "1.00"}, {"bucket": None, "amount": "1.00"}]
        self.assertEqual(len(errors_of(doc)), 2)

    def test_duplicate_bucket_reported_once_per_list(self) -> None:
        doc = example("V02")
        doc["heads"]["capital_gains"]["special"] = [{"bucket": "STCG_111A", "amount": "1.00"}] * 3
        self.assertEqual([(f["code"], f["field"]) for f in errors_of(doc)], [("DUPLICATE_BUCKET", "heads.capital_gains.special")])
        doc["heads"]["capital_gains"]["special"] = [{"bucket": "STCG_111A", "amount": "1.00"}, {"bucket": "LTCG_112A", "amount": "1.00"}]
        self.assertEqual(errors_of(doc), [])


class DeductionTests(unittest.TestCase):
    def doc(self, regime: str, total: str, sections: dict[str, str]) -> dict[str, Any]:
        doc = example("V02")
        doc["regime"] = regime
        doc["deductions"] = {"chapter_via_allowed": total, "by_section": sections}
        return doc

    def test_total_versus_sections(self) -> None:
        self.assertEqual(rm.validate(self.doc("OLD", "0.30", {"80C": "0.10", "80D": "0.20"})), [])
        self.assertEqual(pairs(errors_of(self.doc("OLD", "0.31", {"80C": "0.10", "80D": "0.20"}))), {("CHAPTER_VIA_EXCEEDS_SECTIONS", "deductions.chapter_via_allowed")})
        below = self.doc("OLD", "0.29", {"80C": "0.10", "80D": "0.20"})
        self.assertEqual(errors_of(below), [])
        self.assertEqual(pairs(warnings_of(below)), {("CHAPTER_VIA_BELOW_SECTIONS", "deductions.chapter_via_allowed")})
        self.assertEqual(pairs(errors_of(self.doc("OLD", "0.01", {}))), {("CHAPTER_VIA_EXCEEDS_SECTIONS", "deductions.chapter_via_allowed")})
        self.assertEqual(rm.validate(self.doc("OLD", "0.00", {})), [])

    def test_new_regime_warning_only_for_nonzero_unlisted_sections(self) -> None:
        for section in ("80C", "80D", "80TTA", "80CCD_1B"):
            warned = self.doc("NEW", "1.00", {section: "1.00"})
            self.assertEqual(pairs(warnings_of(warned)), {("NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST", f"deductions.by_section.{section}")})
            self.assertEqual(rm.validate(self.doc("NEW", "0.00", {section: "0.00"})), [])
            self.assertEqual(warnings_of(self.doc("OLD", "1.00", {section: "1.00"})), [])
        for section in sorted(rm.NEW_REGIME_ALLOWED_SECTIONS):
            self.assertEqual(rm.validate(self.doc("NEW", "5.00", {section: "5.00"})), [])

    def test_section_key_names(self) -> None:
        for key in ("C80", "80c", "80 C", "", "80C-1", "80CCD__1B"):
            with self.subTest(key=key):
                self.assertEqual(pairs(errors_of(self.doc("OLD", "0.00", {key: "0.00"}))), {("BAD_KEY_NAME", f"deductions.by_section.{key}")})
        for key in ("80C", "80CCD_1B", "80CCD_2", "80TTA", "80"):
            self.assertEqual(errors_of(self.doc("OLD", "0.00", {key: "0.00"})), [])


class EnvelopeTests(unittest.TestCase):
    def test_envelope_shape_and_purity(self) -> None:
        for entry in SCENARIOS["valid"] + SCENARIOS["invalid"]:
            doc = load_example(entry["file"])
            before = copy.deepcopy(doc)
            first = rm.compute(doc)
            with self.subTest(example=entry["id"]):
                self.assertEqual(doc, before)
                self.assertEqual(first, rm.compute(copy.deepcopy(doc)))
                self.assertEqual(sorted(first), ["pack_id", "pack_version", "results", "scope_blocked", "status", "warnings", "workings"])
                self.assertEqual((first["pack_id"], first["pack_version"], first["status"], first["scope_blocked"]), ("ICI_0_1", "0.1.0", "CALCULATED_UNAPPROVED", None))
                self.assertFalse(contains_float(first))
                self.assertEqual(first["results"]["error_count"], len(first["results"]["errors"]))
                self.assertEqual(first["results"]["valid"], first["results"]["error_count"] == 0)
                self.assertEqual(len(first["warnings"]), first["results"]["warning_count"])
                for step in first["workings"]:
                    self.assertTrue(all(isinstance(v, str) for v in step["values"].values()))
                    self.assertRegex(step["rule_id"], r"^R-ICI-[0-9]{2}$")

    def test_derived_age_category_is_reported(self) -> None:
        self.assertEqual(rm.compute(example("V06"))["results"]["derived"]["expected_age_category"], "SENIOR")
        self.assertEqual(rm.compute(example("V05"))["results"]["derived"]["expected_age_category"], "BELOW_60")
        self.assertEqual(rm.compute(example("V04"))["results"]["derived"]["expected_age_category"], "SUPER_SENIOR")

    def test_findings_are_sorted_and_stable_under_key_order(self) -> None:
        rng = random.Random(SEED)
        for entry in SCENARIOS["valid"] + SCENARIOS["invalid"]:
            doc = load_example(entry["file"])
            findings = rm.validate(doc)
            self.assertEqual(findings, sorted(findings, key=lambda f: (f["field"], f["code"], f["severity"], f["message"])))
            self.assertEqual(findings, rm.validate(shuffled(doc, rng)))


def shuffled(node: Any, rng: random.Random) -> Any:
    if isinstance(node, dict):
        keys = list(node)
        rng.shuffle(keys)
        return {key: shuffled(node[key], rng) for key in keys}
    if isinstance(node, list):
        return [shuffled(item, rng) for item in node]
    return node


def random_money(rng: random.Random, signed: bool = False) -> str:
    text = f"{rng.randrange(0, 10 ** 8)}.{rng.randrange(0, 100):02d}"
    return "-" + text if signed and text != "0.00" and rng.random() < 0.3 else text


def random_block(rng: random.Random, regime: str) -> dict[str, Any]:
    special_cg = [{"bucket": b, "amount": random_money(rng)} for b in rm.BUCKETS["capital_gains"] if rng.random() < 0.5]
    special_os = [{"bucket": b, "amount": random_money(rng)} for b in rm.BUCKETS["other_sources"] if rng.random() < 0.5]
    sections = {s: random_money(rng) for s in ("80C", "80CCD_1B", "80D", "80TTA", "80CCD_2") if rng.random() < 0.5}
    total = sum((Decimal(v) for v in sections.values()), Decimal("0.00"))
    if total > 0 and rng.random() < 0.3:
        total -= Decimal(rng.randrange(1, 100)) / Decimal(100) if total >= 1 else total
    return {
        "heads": {"salary": {"net": random_money(rng)}, "house_property": {"net": random_money(rng, True)},
                  "business_profession": {"net": random_money(rng, True), "speculative_net": random_money(rng, True)},
                  "capital_gains": {"normal_rate": random_money(rng), "special": special_cg},
                  "other_sources": {"normal_rate": random_money(rng), "special": special_os}},
        "set_off": {"applied": {}, "carry_forward_out": {"CARRY_" + str(i): random_money(rng) for i in range(rng.randrange(0, 3))}},
        "deductions": {"chapter_via_allowed": format(total.quantize(Decimal("0.01")), "f"), "by_section": sections},
        "exempt_income_for_rate": {"agricultural": random_money(rng)},
    }


def random_document(rng: random.Random) -> dict[str, Any]:
    dob = date.fromordinal(rng.randint(date(1930, 1, 1).toordinal(), date(2008, 12, 31).toordinal()))
    category = "SUPER_SENIOR" if dob <= date(1946, 4, 1) else "SENIOR" if dob <= date(1966, 4, 1) else "BELOW_60"
    doc: dict[str, Any] = {
        "ici_version": "0.1",
        "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
        "taxpayer": {"type": "INDIVIDUAL", "residency": rng.choice(rm.RESIDENCIES), "dob": dob.isoformat(), "age_category": category},
        "credits": {k: random_money(rng) for k in ("tds", "tcs", "advance_tax", "self_assessment_tax")},
    }
    if rng.random() < 0.5:
        regime = rng.choice(rm.REGIMES)
        doc["regime"] = regime
        doc.update(random_block(rng, regime))
    else:
        doc["by_regime"] = {"NEW": random_block(rng, "NEW"), "OLD": random_block(rng, "OLD")}
    return doc


class PropertyTests(unittest.TestCase):
    ALLOWED_WARNINGS = {"SET_OFF_PENDING", "CHAPTER_VIA_BELOW_SECTIONS", "NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST"}

    def test_random_documents_are_valid(self) -> None:
        rng = random.Random(SEED)
        for index in range(300):
            doc = random_document(rng)
            findings = rm.validate(doc)
            with self.subTest(index=index):
                self.assertEqual([f for f in findings if f["severity"] == "ERROR"], [])
                self.assertLessEqual({f["code"] for f in findings}, self.ALLOWED_WARNINGS)
                self.assertEqual(findings, rm.validate(json.loads(json.dumps(shuffled(doc, rng)))))

    def test_single_corruption_is_always_detected(self) -> None:
        rng = random.Random(SEED)
        for index in range(120):
            doc = random_document(rng)
            leaves = money_leaves(doc)
            path = rng.choice(leaves)
            with self.subTest(index=index, field=field_of(path)):
                self.assertEqual(pairs(errors_of(with_value(doc, path, rng.choice([1.5, True, "1.5", "-0.00"])))), {("BAD_MONEY", field_of(path))})
            keyed = [p for p, v in walk(doc) if p and isinstance(get_at(doc, p[:-1]), dict) and not (p[:-1] and p[:-1][-1] in DYNAMIC_MAPS)]
            victim = rng.choice(keyed)
            expected_field = "regime" if victim in (("regime",), ("by_regime",)) else field_of(victim)
            with self.subTest(index=index, removed=field_of(victim)):
                self.assertIn(("MISSING_KEY", expected_field), pairs(errors_of(without(doc, victim))))


class SchemaAgreementTests(unittest.TestCase):
    def test_enumerations_match_the_schema(self) -> None:
        defs = SCHEMA["$defs"]
        self.assertEqual(tuple(defs["act"]["enum"]), rm.ACTS)
        self.assertEqual(tuple(defs["taxpayer_type"]["enum"]), rm.TAXPAYER_TYPES)
        self.assertEqual(tuple(defs["residency"]["enum"]), rm.RESIDENCIES)
        self.assertEqual(tuple(defs["age_category"]["enum"]), rm.AGE_CATEGORIES)
        self.assertEqual(tuple(defs["regime"]["enum"]), rm.REGIMES)
        self.assertEqual(tuple(defs["bucket_capital_gains"]["enum"]), rm.BUCKETS["capital_gains"])
        self.assertEqual(tuple(defs["bucket_other_sources"]["enum"]), rm.BUCKETS["other_sources"])

    def test_signed_fields_match_the_schema_definitions(self) -> None:
        signed = set()
        for head, node in SCHEMA["$defs"]["heads"]["properties"].items():
            for field, ref in node["properties"].items():
                if ref == {"$ref": "#/$defs/money_signed"}:
                    signed.add(f"heads.{head}.{field}")
        self.assertEqual(signed, set(rm.SIGNED_FIELDS))

    def test_required_keys_match_the_schema(self) -> None:
        self.assertEqual(set(SCHEMA["$defs"]["ici_single"]["required"]), set(rm._SINGLE_KEYS))
        self.assertEqual(set(SCHEMA["$defs"]["ici_dual"]["required"]), set(rm._DUAL_KEYS))
        self.assertEqual(set(SCHEMA["$defs"]["regime_block"]["required"]), set(rm._BLOCK_KEYS))
        self.assertEqual(set(SCHEMA["$defs"]["heads"]["required"]), set(rm._HEAD_KEYS))
        self.assertEqual(set(SCHEMA["$defs"]["credits"]["required"]), set(rm._CREDIT_KEYS))
        self.assertEqual(SCHEMA["$defs"]["ici_single"]["properties"]["ici_version"]["const"], rm.ICI_VERSION)

    def test_parameters_have_sources_and_dates(self) -> None:
        source_ids = {s["id"] for s in json.loads((PACK_DIR / "sources.json").read_text(encoding="utf-8"))}
        for name, entry in SCHEMA["x-parameters"].items():
            with self.subTest(parameter=name):
                self.assertEqual(sorted(k for k in entry if k in ("value", "effective_from", "effective_to", "source")), ["effective_from", "effective_to", "source", "value"])
                self.assertIn(entry["source"], source_ids)

    def test_every_code_is_documented_in_spec(self) -> None:
        codes = ("BAD_VERSION", "REGIME_CONFLICT", "MISSING_KEY", "UNKNOWN_KEY", "WRONG_TYPE", "NOT_AN_OBJECT", "BAD_ENUM", "BAD_MONEY", "NEGATIVE_NOT_ALLOWED",
                 "BAD_PERIOD", "BAD_DATE", "DOB_AFTER_PERIOD_END", "DOB_IMPLAUSIBLE", "AGE_CATEGORY_MISMATCH", "BAD_BUCKET", "DUPLICATE_BUCKET", "BAD_KEY_NAME",
                 "SET_OFF_AMBIGUOUS", "SET_OFF_PENDING", "CHAPTER_VIA_EXCEEDS_SECTIONS", "CHAPTER_VIA_BELOW_SECTIONS", "NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST")
        for code in codes:
            with self.subTest(code=code):
                self.assertIn(code, SPEC_TEXT)
        for number in range(1, 13):
            self.assertIn(f"R-ICI-{number:02d}", SPEC_TEXT)
        used = set(re.findall(r'"([A-Z][A-Z_]{3,})"', (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")))
        for code in used & set(codes):
            self.assertIn(code, SPEC_TEXT)


class PackHygieneTests(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        for name in ("pack.json", "README.md", "OPEN_QUESTIONS.md", "SPEC.md", "CHANGELOG.md", "sources.json", "ici.schema.json", "scenarios.json",
                     "reference_model.py", "test_pack.py", "check_mutations.py"):
            with self.subTest(file=name):
                self.assertTrue((PACK_DIR / name).is_file())

    def test_pack_json_claims_are_all_false(self) -> None:
        pack = json.loads((PACK_DIR / "pack.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(pack["claims"]), ["filing_ready", "independent_ca_approved", "measured_scale_claim", "official_utility_verified", "public_release_authorized"])
        self.assertTrue(all(value is False for value in pack["claims"].values()))
        self.assertEqual((pack["status"], pack["kind"], pack["owner"], pack["pack_id"]), ("DRAFT_UNAPPROVED", "SPEC", "DEV-04", "ICI_0_1"))

    def test_sources_use_honest_reading_levels(self) -> None:
        for source in json.loads((PACK_DIR / "sources.json").read_text(encoding="utf-8")):
            with self.subTest(source=source["id"]):
                self.assertIn(source["reading"], ("PRIMARY_TEXT_READ", "OFFICIAL_SUMMARY_READ", "SECONDARY_SOURCE", "MEMORY_ONLY"))
                self.assertIn(source["kind"], ("STATUTE", "RULE", "NOTIFICATION", "CIRCULAR", "FORM_INSTRUCTION", "OFFICIAL_PAGE", "STANDARD", "OTHER"))
                self.assertEqual(sorted(source), ["checked_on", "citation", "id", "kind", "note", "reading", "url"])
        for name, entry in SCHEMA["x-parameters"].items():
            if entry["source"] in ("S-AGE-DEFINITIONS", "S-AGE-ATTAINMENT", "S-115BAC-NEW-REGIME-DEDUCTIONS"):
                self.assertEqual(entry.get("status"), "NEEDS_VERIFICATION", msg=name)

    def test_reference_model_has_no_forbidden_constructs(self) -> None:
        source = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
        for token in ("import subprocess", "import socket", "import urllib", "import http", "import requests", "import pickle", "import ctypes", "os.system",
                      "eval(", "exec(", "float(", "environ", "getenv", "datetime.now", "date.today", "time.time"):
            with self.subTest(token=token):
                self.assertFalse(token in source, msg=f"forbidden construct present: {token}")
        self.assertEqual(source.count("open("), 1)
        self.assertEqual(source.count("with _SCHEMA_FILE.open("), 1)


if __name__ == "__main__":
    unittest.main()
