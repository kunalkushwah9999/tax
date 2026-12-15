"""Test suite for ICI_0_1_1 contract including 0.1<->0.1.1 interoperability (stdlib only)."""

from __future__ import annotations

import copy
import importlib.util
import json
import random
import sys
import unittest
from datetime import date
from fractions import Fraction
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as ici11


class TestIci011Contract(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.vdir = PACK_DIR / "examples" / "valid"
        self.idir = PACK_DIR / "examples" / "invalid"
        self.v01 = json.loads((self.vdir / "V01_minimal_single_new_0_1_1.json").read_text(encoding="utf-8"))

    def test_all_valid_examples(self) -> None:
        files = sorted(self.vdir.glob("*.json"))
        self.assertGreaterEqual(len(files), 16)
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, findings, derived = ici11.validate_json(raw)
                self.assertTrue(ok, msg=f"{fp.name}: {findings}")
                env = ici11.run_json(raw)
                self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
                self.assertTrue(env["results"]["valid"])
                for k, v in env["results"]["claims"].items():
                    self.assertIs(v, False, msg=f"Claim leaked True: {k}")

    def test_all_invalid_examples(self) -> None:
        files = sorted(self.idir.glob("*.json"))
        self.assertGreaterEqual(len(files), 20)
        expected = {
            "I01_wrong_version_0_1_0.json": "BAD_VERSION",
            "I02_belated_section_on_time_timeliness.json": "TIMELINESS_SECTION_MISMATCH",
            "I03_belated_with_old_available.json": "BELATED_OLD_REGIME_UNAVAILABLE",
            "I04_on_time_section_belated_timeliness.json": "TIMELINESS_SECTION_MISMATCH",
            "I05_revised_section_on_time_timeliness.json": "TIMELINESS_SECTION_MISMATCH",
            "I06_filed_before_dob.json": "FILED_BEFORE_DOB",
            "I07_negative_loss_remaining.json": "NEGATIVE_NOT_ALLOWED",
            "I08_duplicate_business_flag.json": "DUPLICATE_FLAG",
            "I09_unknown_business_flag.json": "BAD_ENUM",
            "I10_bad_provenance_field_path.json": "BAD_KEY_NAME",
            "I11_negative_zero_hp.json": "BAD_MONEY",
            "I12_unicode_digits_salary.json": "BAD_MONEY",
            "I13_age_category_mismatch_g20.json": "AGE_CATEGORY_MISMATCH",
            "I14_dob_after_period_end.json": "DOB_AFTER_PERIOD_END",
            "I15_chapter_via_exceeds_sections.json": "CHAPTER_VIA_EXCEEDS_SECTIONS",
            "I16_set_off_ambiguous.json": "SET_OFF_AMBIGUOUS",
            "I17_duplicate_special_bucket.json": "DUPLICATE_BUCKET",
            "I18_unknown_top_key.json": "UNKNOWN_KEY",
            "I19_both_regime_and_by_regime.json": "REGIME_CONFLICT",
            "I20_negative_online_games.json": "NEGATIVE_NOT_ALLOWED",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, findings, _ = ici11.validate_json(raw)
                self.assertFalse(ok, msg=f"{fp.name} unexpectedly passed")
                codes = {f["code"] for f in findings if f["severity"] == "ERROR"}
                self.assertIn(expected[fp.name], codes, msg=findings)
                env = ici11.run_json(raw)
                self.assertEqual(env["status"], "INPUT_REJECTED")

    def test_scenarios_and_fraction_oracle(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(scenarios), 14)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                raw = (PACK_DIR / sc["file"]).read_bytes()
                ok, findings, derived = ici11.validate_json(raw)
                if sc["expect_valid"]:
                    self.assertTrue(ok, msg=findings)
                    self.assertEqual(derived["expected_age_category"], sc["expected_age"])
                    wcodes = sorted({f["code"] for f in findings if f["severity"] == "WARNING"})
                    for exp_w in sc["expected_warnings"]:
                        self.assertIn(exp_w, wcodes)
                    doc = json.loads(raw.decode("utf-8"))
                    if doc.get("regime"):
                        total = Fraction(doc["deductions"]["chapter_via_allowed"])
                        sec_sum = sum((Fraction(v) for v in doc["deductions"]["by_section"].values()), Fraction(0))
                        self.assertLessEqual(total, sec_sum)
                else:
                    self.assertFalse(ok)
                    ecodes = {f["code"] for f in findings if f["severity"] == "ERROR"}
                    self.assertIn(sc["expected_error"], ecodes)

    def test_downgrade_guards_and_lossless_roundtrip(self) -> None:
        # Lossless downgrade on V16 (has filing_context, zero loss_remaining, empty flags)
        v16 = json.loads((self.vdir / "V16_zero_0_1_1_lossless_downgrade_ready.json").read_text(encoding="utf-8"))
        d01 = ici11.downgrade_to_0_1(v16)
        self.assertEqual(d01["ici_version"], "0.1")
        self.assertNotIn("filing_context", d01)
        reup = ici11.upgrade_from_0_1(d01)
        self.assertEqual(reup["ici_version"], "0.1.1")
        ok, findings, _ = ici11.validate(reup)
        self.assertTrue(ok, msg=findings)

        # Lossy downgrades must fail closed
        for lossy_name in (
            "V05_cg_loss_remaining.json",
            "V06_online_games_115bbj.json",
            "V07_stcg_normal_bucket.json",
            "V08_presumptive_44ad_flag.json",
            "V09_specified_35ad_flag_warning.json",
        ):
            with self.subTest(lossy=lossy_name):
                doc = json.loads((self.vdir / lossy_name).read_text(encoding="utf-8"))
                with self.assertRaises(ici11.LossyDowngradeError):
                    ici11.downgrade_to_0_1(doc)

        # Zeroed 0.1.1 bucket item CAN be downgraded cleanly
        zero_bbj = copy.deepcopy(self.v01)
        zero_bbj["heads"]["other_sources"]["special"].append({"bucket": "ONLINE_GAMES_115BBJ", "amount": "0.00"})
        d_zero = ici11.downgrade_to_0_1(zero_bbj)
        self.assertEqual([x["bucket"] for x in d_zero["heads"]["other_sources"]["special"]], ["WINNINGS_115BB"])

    def test_hostile_json_and_python_attacks(self) -> None:
        vbytes = (self.vdir / "V01_minimal_single_new_0_1_1.json").read_bytes()
        for label, payload, code in (
            ("bom", b"\xef\xbb\xbf" + vbytes, "BAD_JSON"),
            ("bad_utf8", b"\xff\xfe" + vbytes, "BAD_JSON"),
            ("trailing", vbytes + b"[]", "BAD_JSON"),
            ("dup_key", b'{"ici_version":"0.1.1","ici_version":"0.1.1"}', "DUPLICATE_KEY"),
            ("float_json", vbytes.replace(b'"900000.00"', b"900000.5"), "BAD_NUMBER"),
            ("exp_json", vbytes.replace(b'"900000.00"', b"1e5"), "BAD_NUMBER"),
            ("nan_json", b'{"a":NaN}', "BAD_NUMBER"),
            ("oversize", b" " * (ici11.PARAMS["max_json_bytes"] + 1), "BODY_TOO_LARGE"),
            ("deep", '{"a":' * 34 + "1" + "}" * 34, "BAD_JSON"),
        ):
            with self.subTest(attack=label):
                ok, findings, _ = ici11.validate_json(payload)
                self.assertFalse(ok)
                self.assertEqual(findings[0]["code"], code)

        # Python scalar & edge attacks
        def _mut_apply(fn):
            doc = copy.deepcopy(self.v01)
            fn(doc)
            return doc

        for name, candidate in (
            ("non_dict", "not-a-dict"),
            ("missing_req_root", _mut_apply(lambda d: d.pop("credits"))),
            ("newline_money", _mut_apply(lambda d: d["heads"]["salary"].__setitem__("net", "900000.00\n"))),
            ("python_float", _mut_apply(lambda d: d["heads"]["salary"].__setitem__("net", float("900000.5")))),  # not money
            ("non_consecutive_span", _mut_apply(lambda d: d["period"].__setitem__("income_fy", "2025-27"))),
            ("ay_mismatch", _mut_apply(lambda d: d["period"].__setitem__("assessment_year", "2027-28"))),
            ("ita1961_non_null_tax_year", _mut_apply(lambda d: d["period"].__setitem__("tax_year", "2026-27"))),
            ("ita2025_non_null_fy", _mut_apply(lambda d: d.__setitem__("period", {"act": "ITA_2025", "income_fy": "2025-26", "assessment_year": None, "tax_year": "2026-27"}))),
            ("dob_implausible_leap_check_non_leap", _mut_apply(lambda d: d["taxpayer"].__setitem__("dob", "2025-02-29"))),
            ("bad_doc_id", _mut_apply(lambda d: d.__setitem__("document_id", "bad id!"))),
            ("empty_prov_ref", _mut_apply(lambda d: d.__setitem__("provenance", {"heads.salary.net": {"pack_id": "P", "pack_version": "1", "workings_ref": ""}}))),
            ("empty_basis", _mut_apply(lambda d: d.__setitem__("filing_context", {"return_section": "139(1)", "filing_timeliness": "ON_TIME", "filed_on": None, "regime_option": {"OLD": "AVAILABLE", "basis": [""]}}))),
        ):
            with self.subTest(py=name):
                ok, findings, _ = ici11.validate(candidate)
                self.assertFalse(ok, msg=f"{name} unexpectedly valid")

    def test_leap_day_age_attainment(self) -> None:
        # Person born 1964-02-29 turns 60 in 2024; 1966 is not leap; test 1964-02-29 on FY 2023-24 end 2024-03-31 vs FY2025-26
        cat = ici11.age_category_for(date(1964, 2, 29), date(2024, 3, 31))
        self.assertEqual(cat, "SENIOR")
        cat_feb28 = ici11.age_category_for(date(1944, 2, 29), date(2024, 2, 28))
        self.assertEqual(cat_feb28, "SUPER_SENIOR")
        # Non-leap target year fallback (1964-02-29 + 61 years -> 2025-03-01 - 1 day = 2025-02-28)
        cat_2025 = ici11.age_category_for(date(1965, 2, 28), date(2025, 2, 26))
        self.assertEqual(cat_2025, "BELOW_60")

    def test_seeded_random_properties(self) -> None:
        rng = random.Random(20261215)
        for trial in range(40):
            sal = rng.randint(0, 50000000)
            hp = rng.randint(-30000000, 30000000)
            sec_80c = rng.randint(0, 15000000)
            allowed = min(sec_80c, 15000000)
            if trial % 2 == 1 and sec_80c > 0:
                allowed = sec_80c // 2

            def fmt(p: int) -> str:
                if p < 0:
                    ap = -p
                    return f"-{ap // 100}.{ap % 100:02d}"
                return f"{p // 100}.{p % 100:02d}"

            doc = copy.deepcopy(self.v01)
            doc["heads"]["salary"]["net"] = fmt(sal)
            doc["heads"]["house_property"]["net"] = fmt(hp)
            doc["deductions"]["by_section"] = {"80C": fmt(sec_80c)}
            doc["deductions"]["chapter_via_allowed"] = fmt(allowed)
            doc["filing_context"] = {
                "return_section": "139(1)" if trial % 3 != 0 else "139(4)",
                "filing_timeliness": "ON_TIME" if trial % 3 != 0 else "BELATED",
                "filed_on": "2026-07-10",
                "regime_option": {"OLD": "AVAILABLE" if trial % 3 != 0 else "NOT_AVAILABLE", "basis": ["SEEDED"]},
            }

            ok1, f1, d1 = ici11.validate(doc)
            ok2, f2, d2 = ici11.validate(doc)
            self.assertTrue(ok1, msg=f"trial {trial}: {f1}")
            self.assertEqual((ok1, f1, d1), (ok2, f2, d2))

            # Downgrade -> re-upgrade roundtrip preserves core structure cleanly
            d01 = ici11.downgrade_to_0_1(doc)
            up = ici11.upgrade_from_0_1(d01)
            ok3, _, _ = ici11.validate(up)
            self.assertTrue(ok3)

    def test_frozen_ici_0_1_repo_interop(self) -> None:
        ici01_dir = PACK_DIR.parent / "ICI_0_1"
        if not ici01_dir.exists():
            self.skipTest("Sibling ICI_0_1 not present in isolated directory")

        spec = importlib.util.spec_from_file_location("frozen_ici_0_1", ici01_dir / "reference_model.py")
        m01 = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(m01)

        # All 17 valid 0.1 docs upgrade losslessly to valid 0.1.1 docs
        for fp in sorted((ici01_dir / "examples" / "valid").glob("*.json")):
            with self.subTest(valid_0_1=fp.name):
                doc = json.loads(fp.read_text(encoding="utf-8"))
                upgraded = ici11.upgrade_from_0_1(doc)
                ok, findings, _ = ici11.validate(upgraded)
                self.assertTrue(ok, msg=f"{fp.name}: {findings}")
                downgraded = ici11.downgrade_to_0_1(upgraded)
                self.assertEqual(m01.compute(downgraded)["results"]["valid"], True)

        # V16 downgraded passes frozen ICI_0_1 strictly
        v16 = json.loads((self.vdir / "V16_zero_0_1_1_lossless_downgrade_ready.json").read_text(encoding="utf-8"))
        self.assertTrue(m01.compute(ici11.downgrade_to_0_1(v16))["results"]["valid"])


if __name__ == "__main__":
    unittest.main()
