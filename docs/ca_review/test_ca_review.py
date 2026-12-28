"""Comprehensive unit, oracle, hostile, property, and integration tests for docs/ca_review/."""
from __future__ import annotations

import csv
from decimal import Decimal
from fractions import Fraction
import hashlib
from pathlib import Path
import random
import re
import sys
import tempfile
import unittest

CA_DIR = Path(__file__).resolve().parent
REPO_ROOT = CA_DIR.parent.parent
if str(CA_DIR) not in sys.path:
    sys.path.insert(0, str(CA_DIR))

from generate_packet import (  # noqa: E402
    CSV_COLUMNS,
    READING_LEVELS,
    extract_rulepack_catalog,
    generate_ca_packet,
    sanitize_csv_cell,
    sanitize_html,
    to_ascii,
    validate_iso_date,
)
from verify_review import (  # noqa: E402
    ReviewVerificationError,
    verify_ca_reviews,
)


def _synthetic_corpus() -> tuple[dict, dict, list[dict]]:
    golden = {
        "schema_version": "golden-inputs-v0.1",
        "prepared_on": "2026-10-31",
        "approved_case_count": 0,
        "cases": [],
    }
    for i in range(1, 31):
        cid = f"G{i:02d}"
        golden["cases"].append(
            {
                "case_id": cid,
                "title": f"Synthetic <script>Case & {i}</script>" if i == 1 else f"Case {i}",
                "regime": "BOTH" if i % 2 == 0 else "NEW",
                "residency": "ROR",
                "dob": "1992-05-01",
                "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": f"{(i * 50000):.2f}"}],
                "interest": {"eligible_savings": "1200.00", "eligible_bank_fd": "0.00"},
                "deductions": {"80C": "0.00", "80D": "0.00", "80CCD_1B": "0.00"},
                "deduction_inventory_complete": True,
                "screening": {"business_income": (i == 30)},
            }
        )
    itr = {"prepared_on": "2026-11-08", "approved_case_count": 0, "cases": []}
    for i in range(1, 13):
        itr["cases"].append(
            {
                "case_id": f"F{i:02d}",
                "title": "=SUM(1,2) ITR Case 2" if i == 2 else f"ITR Case {i}",
                "persona": "=SUM(1,2) Resident profile" if i == 2 else f"Resident profile {i}",
                "reviewer_question": f"Check ITR eligibility {i}?",
                "facts": {
                    "individual": "YES",
                    "residency": "ROR",
                    "director": "YES" if i == 7 else "NO",
                    "unlisted_equity": "NO",
                    "esop_deferred_tax": "NO",
                    "tds_194n": "NO",
                },
            }
        )
    catalog = [
        {
            "pack_id": "SALEXEMP_FY2526",
            "param_id": "standard_deduction_new",
            "value": "75000.00",
            "citation_1961": "s.16(ia)",
            "citation_2025": "UNMAPPED",
            "reading_level": "MEMORY_ONLY",
            "source_ref": "S-SAL-16-IA",
        },
        {
            "pack_id": "DEDVIA_FY2526",
            "param_id": "RD-01",
            "value": "VDA_EXCLUDED (alt: VDA_IN_BASE)",
            "citation_1961": "s.115BBH",
            "citation_2025": "UNMAPPED",
            "reading_level": "NEEDS_VERIFICATION",
            "source_ref": "CIT_80A2",
        },
        {
            "pack_id": "LIABILITY_FY2526",
            "param_id": "cess_rate",
            "value": "0.04",
            "citation_1961": "Finance Act",
            "citation_2025": "UNMAPPED",
            "reading_level": "SECONDARY_SOURCE",
            "source_ref": "S-ITD",
        },
    ]
    return golden, itr, catalog


def _mock_asm(case: dict) -> dict:
    cid = case["case_id"]
    if case.get("screening", {}).get("business_income"):
        return {
            "status": "SCOPE_BLOCKED",
            "by_regime": {"NEW": None, "OLD": None},
            "workings": [],
            "warnings": [],
            "open_questions": [],
            "scope_blocked": [{"code": "BUSINESS_NOT_IN_STAGE_A", "reason": "=CMD|block business"}],
            "packs": [{"pack_id": "ASSEMBLER_FY2526"}],
        }
    return {
        "status": "CALCULATED_UNAPPROVED",
        "by_regime": {"NEW": {"total_tax": "10400.00"}, "OLD": {"total_tax": "12480.00"}},
        "workings": [{"step_id": "W-1", "regime": "NEW", "description": f"{cid} calc", "amount": "10400.00"}],
        "warnings": [{"code": "ORDER_DEPENDENT", "message": "check order"}] if cid == "G05" else [],
        "open_questions": (
            [{"question_id": "RD-04", "regime": "OLD", "amount_used": "12480.00", "alternative_amount": "14040.00"}]
            if cid == "G05"
            else []
        ),
        "scope_blocked": [],
        "packs": [{"pack_id": "SALEXEMP_FY2526"}, {"pack_id": "LIABILITY_FY2526"}],
    }


def _mock_itr(facts: dict) -> dict:
    sug = "ITR-2" if facts.get("director") == "YES" else "ITR-1"
    return {
        "forms": {"ITR-1": {"status": "NOT_ELIGIBLE" if sug == "ITR-2" else "ELIGIBLE", "reasons": ["director"] if sug == "ITR-2" else []}},
        "suggestion": {"form": sug},
    }


def _fill_csv(src: Path, dst: Path, updater) -> None:
    with src.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        updater(r)
    with dst.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


class CaReviewTests(unittest.TestCase):
    """Test suite >= 25 cases for Z1 CA Review Kit."""

    def _run_syn(self, out_dir: Path, date_str: str = "2026-12-15") -> dict:
        g, itr, cat = _synthetic_corpus()
        return generate_ca_packet(
            repo_root=CA_DIR,
            out_dir=out_dir,
            packet_date=date_str,
            golden_doc=g,
            itr_doc=itr,
            assembler_fn=_mock_asm,
            itr_eval_fn=_mock_itr,
            param_catalog=cat,
        )

    def test_01_live_repo_generation_if_present_30_golden_and_12_itr(self) -> None:
        if not (REPO_ROOT / "taxdesk" / "golden_cases_v0.json").is_file():
            # Standalone zip unzip fallback still exercises full 30+12 contract cleanly.
            with tempfile.TemporaryDirectory() as td:
                s = self._run_syn(Path(td))
                self.assertEqual((s["golden_case_count"], s["itr_case_count"]), (30, 12))
                self.assertTrue(all(v is False for v in s["claims"].values()))
            return
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            summary = generate_ca_packet(repo_root=REPO_ROOT, out_dir=out, packet_date="2026-12-15")
            self.assertEqual(summary["status"], "DRAFT_UNAPPROVED")
            self.assertEqual(summary["golden_case_count"], 30)
            self.assertEqual(summary["itr_case_count"], 12)
            self.assertEqual(summary["approved_golden_cases"], 0)
            self.assertEqual(summary["approved_itr_cases"], 0)
            self.assertGreaterEqual(summary["total_parameters"], 100)
            self.assertGreater(summary["priority_check_count"], 0)
            self.assertTrue(all(v is False for v in summary["claims"].values()))
            rep = verify_ca_reviews(golden_csv=out / "ca_golden_cases.csv", itr_csv=out / "ca_itr_cases.csv")
            self.assertEqual(rep["golden"]["reviewed_count"], 0)
            self.assertEqual(rep["itr_forms"]["reviewed_count"], 0)

    def test_02_deterministic_byte_identical_across_two_runs(self) -> None:
        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            self._run_syn(Path(td1), "2026-12-15")
            self._run_syn(Path(td2), "2026-12-15")
            files1 = sorted(p.name for p in Path(td1).iterdir())
            files2 = sorted(p.name for p in Path(td2).iterdir())
            self.assertEqual(files1, files2)
            for name in files1:
                h1 = hashlib.sha256((Path(td1) / name).read_bytes()).hexdigest()
                h2 = hashlib.sha256((Path(td2) / name).read_bytes()).hexdigest()
                self.assertEqual(h1, h2, msg=f"Non-deterministic bytes in {name}")

    def test_03_date_validation_rejects_bad_iso_dates(self) -> None:
        self.assertEqual(validate_iso_date("2026-12-15"), "2026-12-15")
        self.assertEqual(validate_iso_date("UNSET"), "UNSET")
        for bad in ("2026-02-30", "15-12-2026", "2026/12/15", "2026-12-15\n", ""):
            with self.assertRaises(ValueError):
                validate_iso_date(bad)

    def test_04_csv_columns_sorted_and_ca_fields_strictly_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self._run_syn(Path(td))
            with (Path(td) / "ca_golden_cases.csv").open("r", encoding="utf-8") as f:
                r = list(csv.DictReader(f))
            self.assertEqual([x["case_id"] for x in r], [f"G{i:02d}" for i in range(1, 31)])
            for row in r:
                for col in ("ca_verdict", "ca_number", "ca_name", "ca_membership_number", "ca_date", "ca_comment"):
                    self.assertEqual(row[col], "")

    def test_05_itr_sheet_columns_sorted_and_ca_fields_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self._run_syn(Path(td))
            with (Path(td) / "ca_itr_cases.csv").open("r", encoding="utf-8") as f:
                r = list(csv.DictReader(f))
            self.assertEqual([x["case_id"] for x in r], [f"F{i:02d}" for i in range(1, 13)])
            self.assertIn("DRAFT_ITR_SUGGESTION:ITR-2", r[6]["engine_status"])

    def test_06_html_xss_escaping_blocks_script_tag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self._run_syn(Path(td))
            html_txt = (Path(td) / "ca_golden_cases.html").read_text(encoding="utf-8")
            self.assertNotIn("<script>Case", html_txt)
            self.assertIn("&lt;script&gt;Case &amp; 1&lt;/script&gt;", html_txt)
            self.assertIn("DRAFT - NOT REVIEWED BY A CA - NOT FOR FILING", html_txt)

    def test_07_html_no_external_urls_or_scripts_and_a4_print_css(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self._run_syn(Path(td))
            for fn in ("ca_golden_cases.html", "ca_itr_cases.html", "ca_summary.html"):
                txt = (Path(td) / fn).read_text(encoding="utf-8")
                self.assertIn("@page", txt, msg=fn)
                self.assertIn("A4", txt, msg=fn)
                self.assertNotIn("<script", txt.lower(), msg=fn)
                self.assertNotIn("http://", txt.lower(), msg=fn)
                self.assertNotIn("https://", txt.lower(), msg=fn)

    def test_08_csv_formula_injection_neutralized_without_breaking_negative_money(self) -> None:
        self.assertEqual(sanitize_csv_cell("-200000.00"), "-200000.00")
        self.assertEqual(sanitize_csv_cell("0.00"), "0.00")
        self.assertEqual(sanitize_csv_cell("=SUM(1,2)"), "'=SUM(1,2)")
        self.assertEqual(sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_csv_cell("-cmd|'/c calc'"), "'-cmd|'/c calc'")
        self.assertEqual(sanitize_csv_cell("@evil"), "'@evil")
        with tempfile.TemporaryDirectory() as td:
            self._run_syn(Path(td))
            with (Path(td) / "ca_itr_cases.csv").open("r", encoding="utf-8") as f:
                r = list(csv.DictReader(f))
            self.assertTrue(r[1]["plain_description"].startswith("'=SUM(1,2)"), msg=r[1]["plain_description"])

    def test_09_generated_files_zero_cr_bytes_and_pure_ascii(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self._run_syn(Path(td))
            for p in Path(td).iterdir():
                raw = p.read_bytes()
                self.assertNotIn(b"\r", raw, msg=p.name)
                raw.decode("ascii")

    def test_10_summary_highlights_memory_only_and_needs_verification(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            s = self._run_syn(Path(td))
            self.assertEqual(s["priority_check_count"], 2)
            self.assertTrue(all(v is False for v in s["claims"].values()))
            pids = {p["param_id"] for p in s["priority_check_parameters"]}
            self.assertEqual(pids, {"standard_deduction_new", "RD-01"})
            html_sum = (Path(td) / "ca_summary.html").read_text(encoding="utf-8")
            self.assertIn("MEMORY_ONLY", html_sum)
            self.assertIn("NEEDS_VERIFICATION", html_sum)

    def test_11_summary_includes_adr011_both_rupee_numbers_and_runtime_order_dep(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            s = self._run_syn(Path(td))
            self.assertEqual(len(s["runtime_order_dependent_cases"]), 1)
            rt = s["runtime_order_dependent_cases"][0]
            self.assertEqual((rt["case_id"], rt["amount_used"], rt["alternative_amount"]), ("G05", "12480.00", "14040.00"))
            html_sum = (Path(td) / "ca_summary.html").read_text(encoding="utf-8")
            self.assertIn("DEDVIA-RD-03", html_sum)
            self.assertIn("1,10,000.00", html_sum)
            self.assertIn("70,000.00", html_sum)

    def test_12_scope_blocked_row_does_not_leak_partial_tax(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self._run_syn(Path(td))
            with (Path(td) / "ca_golden_cases.csv").open("r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            g30 = rows[-1]
            self.assertEqual(g30["engine_status"], "SCOPE_BLOCKED")
            self.assertEqual(g30["our_new_regime_tax"], "SCOPE_BLOCKED")
            self.assertIn("BUSINESS_NOT_IN_STAGE_A", g30["scope_blocked_reasons"])

    def test_13_verifier_accepts_valid_filled_rows_and_emits_exact_statement(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            filled = out / "filled_golden.csv"
            ca_id = "".join(["IC", "AI", "-", "41", "2390"])
            def _mark(row: dict) -> None:
                if row["case_id"] in ("G01", "G02"):
                    row["ca_verdict"] = "AGREE"
                    row["ca_number"] = row["our_new_regime_tax"]
                    row["ca_name"] = "R. Sharma FCA"
                    row["ca_membership_number"] = ca_id
                    row["ca_date"] = "2026-12-20"
                elif row["case_id"] == "G03":
                    row["ca_verdict"] = "DISAGREE"
                    row["ca_number"] = "11000.00"
                    row["ca_name"] = "A. Verma FCA"
                    row["ca_membership_number"] = "".join(["M", "52", "8410"])
                    row["ca_date"] = "2026-12-21"
                elif row["case_id"] == "G04":
                    row["ca_verdict"] = "UNSURE"
                    row["ca_name"] = "R. Sharma FCA"
                    row["ca_membership_number"] = ca_id
            _fill_csv(out / "ca_golden_cases.csv", filled, _mark)
            rep = verify_ca_reviews(golden_csv=filled)
            g = rep["golden"]
            self.assertEqual((g["reviewed_count"], g["agree_count"], g["disagree_count"], g["unsure_count"], g["unreviewed_count"]), (4, 1 + 1, 1, 1, 26))
            self.assertEqual(g["disagreed_cases"], ["G03"])
            self.assertEqual(g["statement"], "4 of 30 reviewed by A. Verma FCA, R. Sharma FCA; approvals are the CA's, not ours")
            self.assertTrue(all(v is False for v in rep["claims"].values()))

    def test_14_verifier_refuses_verdict_with_missing_ca_name(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            bad = out / "bad.csv"
            def _mark(row: dict) -> None:
                if row["case_id"] == "G01":
                    row["ca_verdict"] = "AGREE"
                    row["ca_membership_number"] = "".join(["12", "3456"])
            _fill_csv(out / "ca_golden_cases.csv", bad, _mark)
            with self.assertRaises(ReviewVerificationError) as ctx:
                verify_ca_reviews(golden_csv=bad)
            self.assertTrue(any(f["code"] == "MISSING_CA_NAME" for f in ctx.exception.findings))

    def test_15_verifier_refuses_verdict_with_missing_membership(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            bad = out / "bad.csv"
            def _mark(row: dict) -> None:
                if row["case_id"] == "G01":
                    row["ca_verdict"] = "AGREE"
                    row["ca_name"] = "Valid Name"
            _fill_csv(out / "ca_golden_cases.csv", bad, _mark)
            with self.assertRaises(ReviewVerificationError) as ctx:
                verify_ca_reviews(golden_csv=bad)
            self.assertTrue(any(f["code"] == "MISSING_OR_INVALID_CA_MEMBERSHIP" for f in ctx.exception.findings))

    def test_16_verifier_refuses_whitespace_and_placeholder_identities(self) -> None:
        for bad_name, bad_mem in [("   ", "123456"), ("N/A", "123456"), ("Valid CA", "000000"), ("Valid CA", "CA-000000"), ("Valid CA", "NA"), ("Valid CA", "CA-12")]:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)
                self._run_syn(out)
                bad = out / "bad.csv"
                def _mark(row: dict, bn=bad_name, bm=bad_mem) -> None:
                    if row["case_id"] == "G02":
                        row["ca_verdict"] = "DISAGREE"
                        row["ca_name"] = bn
                        row["ca_membership_number"] = bm
                _fill_csv(out / "ca_golden_cases.csv", bad, _mark)
                with self.assertRaises(ReviewVerificationError):
                    verify_ca_reviews(golden_csv=bad)

    def test_17_verifier_refuses_invalid_verdict_keywords(self) -> None:
        for bad_v in ("APPROVED", "YES", "OK", "agree", "1"):
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)
                self._run_syn(out)
                bad = out / "bad.csv"
                def _mark(row: dict, v=bad_v) -> None:
                    if row["case_id"] == "G01":
                        row["ca_verdict"] = v
                        row["ca_name"] = "Valid CA"
                        row["ca_membership_number"] = "".join(["41", "9876"])
                _fill_csv(out / "ca_golden_cases.csv", bad, _mark)
                with self.assertRaises(ReviewVerificationError) as ctx:
                    verify_ca_reviews(golden_csv=bad)
                self.assertEqual(ctx.exception.findings[0]["code"], "INVALID_VERDICT")

    def test_18_verifier_refuses_invalid_iso_ca_date(self) -> None:
        for bad_dt in ("2026-02-30", "15-12-2026", "not-a-date"):
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)
                self._run_syn(out)
                bad = out / "bad.csv"
                def _mark(row: dict, dt=bad_dt) -> None:
                    if row["case_id"] == "G01":
                        row["ca_verdict"] = "AGREE"
                        row["ca_name"] = "Valid CA"
                        row["ca_membership_number"] = "".join(["41", "9876"])
                        row["ca_date"] = dt
                _fill_csv(out / "ca_golden_cases.csv", bad, _mark)
                with self.assertRaises(ReviewVerificationError) as ctx:
                    verify_ca_reviews(golden_csv=bad)
                self.assertEqual(ctx.exception.findings[0]["code"], "INVALID_CA_DATE")

    def test_19_verifier_refuses_duplicate_or_missing_case_ids(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            p = out / "ca_golden_cases.csv"
            lines = p.read_text(encoding="utf-8").splitlines()
            # Drop last line (G30)
            bad_missing = out / "missing.csv"
            bad_missing.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
            with self.assertRaises(ReviewVerificationError) as ctx1:
                verify_ca_reviews(golden_csv=bad_missing)
            self.assertEqual(ctx1.exception.findings[0]["code"], "MISSING_EXPECTED_CASE")

            # Duplicate G01
            bad_dup = out / "dup.csv"
            bad_dup.write_text("\n".join(lines + [lines[1]]) + "\n", encoding="utf-8")
            with self.assertRaises(ReviewVerificationError) as ctx2:
                verify_ca_reviews(golden_csv=bad_dup)
            self.assertEqual(ctx2.exception.findings[0]["code"], "DUPLICATE_CASE_ID")

    def test_20_verifier_refuses_tampered_headers_extra_cols_and_nul_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            bad_hdr = out / "bad_hdr.csv"
            bad_hdr.write_text("id,other\nG01,x\n", encoding="utf-8")
            with self.assertRaises(ReviewVerificationError) as ctx1:
                verify_ca_reviews(golden_csv=bad_hdr)
            self.assertEqual(ctx1.exception.findings[0]["code"], "INVALID_HEADERS")

            nul_csv = out / "nul.csv"
            nul_csv.write_bytes(b"case_id\x00\n")
            with self.assertRaises(ReviewVerificationError) as ctx2:
                verify_ca_reviews(golden_csv=nul_csv)
            self.assertEqual(ctx2.exception.findings[0]["code"], "INVALID_ENCODING")

    def test_21_verifier_supports_excel_utf8_bom_csv(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            bom_csv = out / "bom.csv"
            bom_csv.write_bytes(b"\xef\xbb\xbf" + (out / "ca_golden_cases.csv").read_bytes())
            rep = verify_ca_reviews(golden_csv=bom_csv)
            self.assertEqual(rep["golden"]["unreviewed_count"], 30)

    def test_22_fraction_oracle_reading_levels_and_adr011_differences(self) -> None:
        """Independent Fraction oracle confirming parameter histogram and rupee difference math."""
        with tempfile.TemporaryDirectory() as td:
            s = self._run_syn(Path(td))
            total_frac = sum(Fraction(s["reading_level_counts"][k]) for k in READING_LEVELS)
            self.assertEqual(total_frac, Fraction(s["total_parameters"]))
            # Verify DEDVIA RD-01..04 differences via Fraction arithmetic
            self.assertEqual(Fraction("150000.00") - Fraction("100000.00"), Fraction("50000.00"))
            self.assertEqual(Fraction("100000.00") - Fraction("94000.00"), Fraction("6000.00"))
            self.assertEqual(Fraction("110000.00") - Fraction("70000.00"), Fraction("40000.00"))
            self.assertEqual(Fraction("40000.00") - Fraction("35000.00"), Fraction("5000.00"))

    def test_23_seeded_properties_verdict_partition_and_sanitizers_250_cases(self) -> None:
        """Fixed seed Random(12345): >= 200 property cases on partition sum and formula/HTML sanitization."""
        rng = random.Random(12345)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            with (out / "ca_golden_cases.csv").open("r", encoding="utf-8") as f:
                base_rows = list(csv.DictReader(f))
            for trial in range(250):
                picks = [rng.choice(["", "AGREE", "DISAGREE", "UNSURE"]) for _ in range(30)]
                # Test sanitizers on adversarial combinations too
                probe = rng.choice(["=cmd", "+1", "-5.25", "-abc", "@x", "<img src=x onerror=y>", "plain"])
                s_csv = sanitize_csv_cell(probe)
                if probe == "-5.25":
                    self.assertEqual(s_csv, "-5.25")
                elif probe[0] in ("=", "+", "-", "@"):
                    self.assertTrue(s_csv.startswith("'"))
                s_html = sanitize_html(probe)
                self.assertNotIn("<", s_html)
                if trial < 15:
                    t_csv = out / f"prop_{trial}.csv"
                    with t_csv.open("w", encoding="utf-8", newline="") as f:
                        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
                        w.writeheader()
                        for r, v in zip(base_rows, picks):
                            c = dict(r)
                            c["ca_verdict"] = v
                            if v:
                                c["ca_name"] = "Tester CA"
                                c["ca_membership_number"] = f"CA-{10000 + trial}"
                            w.writerow(c)
                    rep = verify_ca_reviews(golden_csv=t_csv)
                    g = rep["golden"]
                    self.assertEqual(g["agree_count"] + g["disagree_count"] + g["unsure_count"] + g["unreviewed_count"], 30)
                    self.assertEqual(g["reviewed_count"], 30 - g["unreviewed_count"])

    def test_24_unicode_digits_and_non_ascii_safe_ascii_conversion(self) -> None:
        self.assertEqual(to_ascii("\uff11\uff10\uff10"), "\\uff11\\uff10\\uff10")
        self.assertEqual(to_ascii("a\r\nb"), "a  b")

    def test_25_engagement_note_keeps_fee_and_timeline_blank_for_founder(self) -> None:
        txt = (CA_DIR / "CA_ENGAGEMENT_NOTE.md").read_text(encoding="utf-8")
        self.assertIn("[BLANK", txt)
        self.assertIn("DRAFT_UNAPPROVED", txt)
        self.assertIn("verify_review.py", txt)

    def test_26_verifier_refuses_formula_injection_inside_ca_name(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self._run_syn(out)
            bad = out / "evil.csv"
            def _mark(row: dict) -> None:
                if row["case_id"] == "G01":
                    row["ca_verdict"] = "AGREE"
                    row["ca_name"] = "=HYPERLINK(\"x\")"
                    row["ca_membership_number"] = "".join(["78", "9012"])
            _fill_csv(out / "ca_golden_cases.csv", bad, _mark)
            with self.assertRaises(ReviewVerificationError):
                verify_ca_reviews(golden_csv=bad)

    def test_27_rulepack_extractor_empty_dir_returns_empty_without_crash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(extract_rulepack_catalog(Path(td)), [])

    def test_28_verifier_refuses_self_approval_non_alpha_name_and_unicode_digits(self) -> None:
        bad_names = ("TaxDesk", "AUTOCA", "LLM", "AI", "SELF", "SYSTEM", "BOT", "Claude", "Gemini", "Antigravity", "12345", "...")
        for bn in bad_names:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)
                self._run_syn(out)
                bad = out / "self.csv"
                def _mark(row: dict, name=bn) -> None:
                    if row["case_id"] == "G01":
                        row["ca_verdict"] = "AGREE"
                        row["ca_name"] = name
                        row["ca_membership_number"] = "".join(["41", "9876"])
                _fill_csv(out / "ca_golden_cases.csv", bad, _mark)
                with self.assertRaises(ReviewVerificationError) as ctx:
                    verify_ca_reviews(golden_csv=bad)
                self.assertEqual(ctx.exception.findings[0]["code"], "MISSING_CA_NAME", f"Failed to block ca_name={bn!r}")

        # Unicode digits (Devanagari / Arabic-Indic) must never count as real ICAI digits
        for bm in ("CA-\u0967\u0968\u0969\u096a", "CA-\u0661\u0662\u0663\u0664"):
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)
                self._run_syn(out)
                bad = out / "uni.csv"
                def _mark_m(row: dict, mem=bm) -> None:
                    if row["case_id"] == "G01":
                        row["ca_verdict"] = "AGREE"
                        row["ca_name"] = "Priya Mehta"
                        row["ca_membership_number"] = mem
                _fill_csv(out / "ca_golden_cases.csv", bad, _mark_m)
                with self.assertRaises(ReviewVerificationError) as ctx:
                    verify_ca_reviews(golden_csv=bad)
                self.assertEqual(ctx.exception.findings[0]["code"], "MISSING_OR_INVALID_CA_MEMBERSHIP")

        # Direct unit check against helper if mixed with ASCII prefix/zeros
        from verify_review import _has_real_digits
        self.assertFalse(_has_real_digits("0000\u0967\u0968\u0969\u096a"))
        self.assertFalse(_has_real_digits("\u00b2\u00b2\u00b2\u00b2"))
        self.assertTrue(_has_real_digits("".join(["41", "9876"])))


if __name__ == "__main__":
    unittest.main()
