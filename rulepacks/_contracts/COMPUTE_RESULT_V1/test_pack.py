"""Exhaustive test suite for COMPUTE_RESULT_V1 (Python stdlib unittest)."""

from __future__ import annotations

import copy
import json
import random
import sys
import unittest
from fractions import Fraction
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as cr


def _frac(money: str) -> Fraction:
    return Fraction(money)


class TestComputeResultV1(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.vdir = PACK_DIR / "examples" / "valid"
        self.idir = PACK_DIR / "examples" / "invalid"
        self.base_v01 = json.loads(
            (self.vdir / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8")
        )

    def test_all_valid_examples_and_openapi_projection(self) -> None:
        files = sorted(self.vdir.glob("*.json"))
        self.assertGreaterEqual(len(files), 14)
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, errors, summary = cr.validate_json(raw)
                self.assertTrue(ok, msg=f"{fp.name} errors: {errors}")
                self.assertEqual(errors, [])
                env = cr.run_json(raw)
                self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
                self.assertTrue(env["results"]["valid"])
                for k, v in env["results"]["claims"].items():
                    self.assertIs(v, False, msg=f"claim {k} leaked True")

                doc = json.loads(raw.decode("utf-8"))
                oas = cr.to_openapi_compute_result(
                    doc,
                    run_id="run_01JFK8Z9ABCDEFGHJKMNPQRSTV",
                    duration_ms=12,
                )
                self.assertEqual(set(oas.keys()), {"status", "input_sha256", "packs", "claims", "run_id", "duration_ms"})
                self.assertEqual(
                    oas["claims"],
                    {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False},
                )
                for pk in oas["packs"]:
                    self.assertIsInstance(pk["results"], dict, msg=f"OpenAPI requires object results in {fp.name}")

    def test_all_invalid_examples_rejected(self) -> None:
        files = sorted(self.idir.glob("*.json"))
        self.assertGreaterEqual(len(files), 22)
        expected_codes = {
            "I01_approved_claim_true.json": "CLAIM_FLAG_MUST_BE_FALSE",
            "I02_ca_reviewed_true.json": "MISSING_FIELD",
            "I03_bad_top_status_approved.json": "BAD_STATUS",
            "I04_belated_not_suppressed.json": "COMPARISON_MUST_BE_SUPPRESSED",
            "I05_belated_saves_rs_text.json": "BELATED_SAVINGS_TEXT_FORBIDDEN",
            "I06_belated_wrong_suppression_code.json": "BELATED_SUPPRESSION_REASON",
            "I07_dual_wrong_difference.json": "COMPARISON_DIFF_MISMATCH",
            "I08_dual_wrong_cheaper_regime.json": "COMPARISON_REGIME_MISMATCH",
            "I09_scope_blocked_empty_array.json": "EMPTY_SCOPE_BLOCKED",
            "I10_calculated_with_blocked_pack.json": "STATUS_BLOCK_CONFLICT",
            "I11_order_dependent_no_open_questions.json": "ORDER_DEPENDENT_NEEDS_OPEN_QUESTIONS",
            "I12_negative_zero_money.json": "MONEY_FORMAT",
            "I13_one_decimal_money.json": "MONEY_FORMAT",
            "I14_unicode_digits_money.json": "MONEY_FORMAT",
            "I15_settlement_both_positive.json": "SETTLEMENT_AMBIGUOUS",
            "I16_settlement_arithmetic_mismatch.json": "SETTLEMENT_ARITHMETIC",
            "I17_taxes_paid_null_payable_present.json": "SETTLEMENT_WITHOUT_TAXES_PAID",
            "I18_duplicate_working_step_id.json": "DUPLICATE_STEP_ID",
            "I19_manifest_pack_mismatch.json": "PACK_MANIFEST_MISMATCH",
            "I20_single_new_with_old_present.json": "UNEXPECTED_REGIME",
            "I21_unknown_top_property.json": "UNKNOWN_FIELD",
            "I22_bad_disclaimer.json": "BAD_DISCLAIMER",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, errors, _ = cr.validate_json(raw)
                self.assertFalse(ok, msg=f"{fp.name} unexpectedly passed")
                self.assertGreaterEqual(len(errors), 1)
                if fp.name in expected_codes:
                    codes = {e["code"] for e in errors}
                    self.assertIn(expected_codes[fp.name], codes, msg=f"{fp.name}: {errors}")
                env = cr.run_json(raw)
                self.assertEqual(env["status"], "INPUT_REJECTED")
                self.assertFalse(env["results"]["valid"])

    def test_hand_derived_scenarios_and_fraction_oracle(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(scenarios), 12)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                raw = (PACK_DIR / sc["file"]).read_bytes()
                ok, errors, summary = cr.validate_json(raw)
                if sc["expect_valid"]:
                    self.assertTrue(ok, msg=f"{sc['id']} errors: {errors}")
                    self.assertEqual(summary["status"], sc["expected_status"])
                    self.assertEqual(summary["recommendation_suppressed"], sc["expected_suppressed"])
                    doc = json.loads(raw.decode("utf-8"))
                    for r in ("NEW", "OLD"):
                        ro = doc["by_regime"][r]
                        if ro is not None and ro["taxes_paid"] is not None:
                            self.assertEqual(
                                _frac(ro["total_tax"]) - _frac(ro["taxes_paid"]),
                                _frac(ro["net_tax_payable"]) - _frac(ro["refund_due"]),
                            )
                    if not sc["expected_suppressed"]:
                        new_t = _frac(doc["by_regime"]["NEW"]["total_tax"])
                        old_t = _frac(doc["by_regime"]["OLD"]["total_tax"])
                        self.assertEqual(abs(new_t - old_t), _frac(doc["comparison"]["difference_rupees"]))
                else:
                    self.assertFalse(ok)
                    self.assertIn(sc["expected_error_code"], {e["code"] for e in errors})

    def test_hostile_json_and_python_inputs(self) -> None:
        valid_bytes = (self.vdir / "V01_on_time_dual_new_lower.json").read_bytes()

        hostile_raws = [
            ("bom_bytes", b"\xef\xbb\xbf" + valid_bytes, "BAD_JSON"),
            ("bom_str", "\ufeff" + valid_bytes.decode("utf-8"), "BAD_JSON"),
            ("bad_utf8", b"\xff\xfe" + valid_bytes, "BAD_JSON"),
            ("trailing_bytes", valid_bytes + b"{}", "BAD_JSON"),
            ("dup_key", b'{"a":1,"a":2}', "DUPLICATE_KEY"),
            ("json_float", valid_bytes.replace(b'"78000.00"', b"78000.5"), "BAD_NUMBER"),
            ("json_exp", valid_bytes.replace(b'"78000.00"', b"1e3"), "BAD_NUMBER"),
            ("json_nan", b'{"x":NaN}', "BAD_NUMBER"),
            ("json_inf", b'{"x":Infinity}', "BAD_NUMBER"),
            ("oversize", b" " * (cr.PARAMS["max_json_bytes"] + 1), "BODY_TOO_LARGE"),
        ]
        for name, payload, code in hostile_raws:
            with self.subTest(hostile=name):
                ok, errors, _ = cr.validate_json(payload)
                self.assertFalse(ok)
                self.assertEqual(errors[0]["code"], code)
                env = cr.run_json(payload)
                self.assertEqual(env["status"], "INPUT_REJECTED")

        # Deep nesting > max_json_depth (32) with valid JSON structure
        deep = '{"a":' * 34 + "1" + "}" * 34
        ok, errors, _ = cr.validate_json(deep)
        self.assertFalse(ok)
        self.assertEqual(errors[0]["code"], "BAD_JSON")
        self.assertIn("depth", errors[0]["message"].lower())

        # Hostile Python types and regex newline smuggling
        for name, mutator in [
            ("python_float_in_results", lambda d: d["packs"][0]["results"].__setitem__("bad_num", 12.34)),  # not money
            ("claim_approved_true", lambda d: d["claims"].__setitem__("approved", True)),
            ("claim_ca_reviewed_true", lambda d: d["claims"].__setitem__("ca_reviewed", True)),
            ("newline_in_money", lambda d: d["by_regime"]["NEW"].__setitem__("cess", "3000.00\n")),
            ("plus_sign_money", lambda d: d["by_regime"]["NEW"].__setitem__("cess", "+3000.00")),
            ("leading_zero_money", lambda d: d["by_regime"]["NEW"].__setitem__("cess", "03000.00")),
            ("three_decimal_money", lambda d: d["by_regime"]["NEW"].__setitem__("cess", "3000.000")),
            ("non_string_bool_money", lambda d: d["by_regime"]["NEW"].__setitem__("cess", True)),
            ("bad_disclaimer_tail_nl", lambda d: d["comparison"].__setitem__("disclaimer", d["comparison"]["disclaimer"] + "\n")),
            ("suppressed_non_null_cheaper", lambda d: (d.__setitem__("regime_mode", "SINGLE_NEW"), d["by_regime"].__setitem__("OLD", None), d["comparison"].__setitem__("recommendation_suppressed", True), d["comparison"].__setitem__("suppression_reason", "SINGLE_REGIME_ONLY"), d["comparison"].__setitem__("difference_rupees", None), d["comparison"].__setitem__("cheaper_regime", "NEW"))),
            ("suppressed_bad_reason_fmt", lambda d: (d.__setitem__("regime_mode", "SINGLE_NEW"), d["by_regime"].__setitem__("OLD", None), d["comparison"].__setitem__("recommendation_suppressed", True), d["comparison"].__setitem__("suppression_reason", "bad-reason"), d["comparison"].__setitem__("difference_rupees", None), d["comparison"].__setitem__("cheaper_regime", None))),
            ("missing_required_top", lambda d: d.pop("claims")),
            ("non_suppressed_with_reason", lambda d: d["comparison"].__setitem__("suppression_reason", "EXTRA")),
            ("bad_oq_alt_money", lambda d: d["open_questions"].append({"id": "Q1", "question": "Q", "reading_used": "A", "alternative_reading": "B", "amount_used": "10.00", "alternative_amount": "10.0", "status": "UNRESOLVED"})),
            ("dup_open_q_id", lambda d: d["open_questions"].extend([
                {"id": "Q1", "question": "Q", "reading_used": "A", "alternative_reading": "B", "amount_used": "10.00", "alternative_amount": "20.00", "status": "UNRESOLVED"},
                {"id": "Q1", "question": "Q2", "reading_used": "A", "alternative_reading": "B", "amount_used": "10.00", "alternative_amount": "20.00", "status": "UNRESOLVED"},
            ])),
            ("bad_period", lambda d: d.__setitem__("period", "FY2024-25")),
            ("bad_input_sha_len", lambda d: d.__setitem__("input_sha256", "a" * 63)),
            ("empty_working_label", lambda d: d["workings"][0].__setitem__("label", "")),
        ]:
            with self.subTest(py_attack=name):
                doc = copy.deepcopy(self.base_v01)
                mutator(doc)
                ok, errors, _ = cr.validate(doc)
                self.assertFalse(ok, msg=f"{name} passed unexpectedly")
                self.assertGreaterEqual(len(errors), 1)

    def test_openapi_projection_rejects_bad_run_id_and_invalid_doc(self) -> None:
        bad = copy.deepcopy(self.base_v01)
        bad["claims"]["approved"] = True
        with self.assertRaises(cr.InputError):
            cr.to_openapi_compute_result(bad)
        with self.assertRaises(cr.InputError):
            cr.to_openapi_compute_result(self.base_v01, run_id="usr_01JFK8Z9ABCDEFGHJKMNPQRSTV")
        with self.assertRaises(cr.InputError):
            cr.to_openapi_compute_result(self.base_v01, run_id="run_01JFK8Z9ABCDEFGHJKMNPQRSTV\n")
        with self.assertRaises(cr.InputError):
            cr.to_openapi_compute_result(self.base_v01, duration_ms=-1)
        with self.assertRaises(cr.InputError):
            cr.to_openapi_compute_result(self.base_v01, duration_ms=True)

    def test_seeded_property_oracle_and_determinism(self) -> None:
        rng = random.Random(20261215)
        for trial in range(40):
            new_tot_paise = rng.randint(0, 50000000)
            old_tot_paise = rng.randint(0, 50000000)
            paid_paise = rng.randint(0, 50000000)
            belated = (trial % 4) == 0

            def fmt(paise: int) -> str:
                return f"{paise // 100}.{paise % 100:02d}"

            doc = copy.deepcopy(self.base_v01)
            for key, tot_p in (("NEW", new_tot_paise), ("OLD", old_tot_paise)):
                r = doc["by_regime"][key]
                r["total_tax"] = fmt(tot_p)
                r["taxes_paid"] = fmt(paid_paise)
                if tot_p >= paid_paise:
                    r["net_tax_payable"] = fmt(tot_p - paid_paise)
                    r["refund_due"] = "0.00"
                else:
                    r["net_tax_payable"] = "0.00"
                    r["refund_due"] = fmt(paid_paise - tot_p)

            if belated:
                doc["filing_timeliness"] = "BELATED"
                doc["comparison"] = {
                    "cheaper_regime": None,
                    "difference_rupees": None,
                    "recommendation_suppressed": True,
                    "suppression_reason": "BELATED_REGIME_CHOICE_NEEDS_CA",
                    "summary_lines": ["Belated filing: default regime computed without comparison."],
                    "disclaimer": "DRAFT - not reviewed by a CA - not for filing",
                }
            else:
                fn = Fraction(new_tot_paise, 100)
                fo = Fraction(old_tot_paise, 100)
                diff = abs(fn - fo)
                cents = int(diff * 100)
                doc["comparison"] = {
                    "cheaper_regime": "NEW" if fn < fo else ("OLD" if fo < fn else "EQUAL"),
                    "difference_rupees": fmt(cents),
                    "recommendation_suppressed": False,
                    "suppression_reason": None,
                    "summary_lines": ["Arithmetic comparison on unapproved draft."],
                    "disclaimer": "DRAFT - not reviewed by a CA - not for filing",
                }

            ok1, e1, s1 = cr.validate(doc)
            ok2, e2, s2 = cr.validate(doc)
            self.assertTrue(ok1, msg=f"trial {trial}: {e1}")
            self.assertEqual((ok1, e1, s1), (ok2, e2, s2))

            # Flip 1 paisa on net_tax_payable -> must fail
            corrupt = copy.deepcopy(doc)
            wrong_pay = abs(new_tot_paise - paid_paise) + 1
            corrupt["by_regime"]["NEW"]["net_tax_payable"] = fmt(wrong_pay)
            ok_bad, _, _ = cr.validate(corrupt)
            self.assertFalse(ok_bad)

    def test_live_repo_dedvia_and_setoff_outputs(self) -> None:
        ded_dir = PACK_DIR.parent.parent / "DEDVIA_FY2526"
        set_dir = PACK_DIR.parent.parent / "SETOFF_FY2526"
        if not (ded_dir.exists() and set_dir.exists()):
            self.skipTest("Sibling rulepacks not present in isolated copy")

        import importlib.util

        def load_pack_run(pdir: Path):
            spec = importlib.util.spec_from_file_location(f"live_{pdir.name}", pdir / "reference_model.py")
            mod = importlib.util.module_from_spec(spec)
            assert spec.loader is not None
            spec.loader.exec_module(mod)
            return mod.run

        ded_run = load_pack_run(ded_dir)
        set_run = load_pack_run(set_dir)
        ded_sample = json.loads((ded_dir / "examples" / "valid" / "E01_kitchen_sink_senior_old.input.json").read_text(encoding="utf-8"))
        set_sample = json.loads((set_dir / "examples" / "V08_like_single_old_request.json").read_text(encoding="utf-8"))
        ded_out = ded_run(ded_sample)
        set_out = set_run(set_sample)

        doc = copy.deepcopy(self.base_v01)
        doc["pack_manifest"] = [
            {"pack_id": set_out["pack_id"], "pack_version": set_out["pack_version"], "manifest_sha256": "a" * 64},
            {"pack_id": ded_out["pack_id"], "pack_version": ded_out["pack_version"], "manifest_sha256": "b" * 64},
        ]
        doc["packs"] = [set_out, ded_out]
        ok, errs, _ = cr.validate(doc)
        self.assertTrue(ok, msg=errs)
        oas = cr.to_openapi_compute_result(doc)
        self.assertEqual(len(oas["packs"]), 2)


if __name__ == "__main__":
    unittest.main()
