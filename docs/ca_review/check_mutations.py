"""Mutation testing script for docs/ca_review/ (plants >= 25 mutants in a temp copy)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CA_DIR = Path(__file__).resolve().parent
TEST_FILE = CA_DIR / "test_ca_review.py"

MUTATIONS: list[tuple[str, str, str, str]] = [
    ("M01_drop_csv_eq", "generate_packet.py", 'if text[0] in ("=", "+", "-", "@", "\\t", "\\r"):', 'if text[0] in ("+", "-", "@", "\\t", "\\r"):'),
    ("M02_drop_neg_money_preserve", "generate_packet.py", "if SIGNED_DECIMAL_RE.fullmatch(text):\n        return text", "if False:" + chr(10) + "        return text"),
    ("M03_drop_html_escape", "generate_packet.py", "return html.escape(to_ascii(value), quote=True)", "return to_ascii(value)"),
    ("M04_drop_a4_css", "generate_packet.py", '@page {{ size: {page_size}; margin: 10mm; }}', '/* page disabled */'),
    ("M05_drop_draft_banner", "generate_packet.py", "DRAFT - NOT REVIEWED BY A CA - NOT FOR FILING", "REVIEW SHEET READY"),
    ("M06_flip_claim_approved", "generate_packet.py", '"approved": False,', '"approved": True,'),
    ("M07_flip_claim_ca_reviewed", "generate_packet.py", '"ca_reviewed": False,', '"ca_reviewed": True,'),
    ("M08_drop_priority_levels", "generate_packet.py", 'PRIORITY_REVIEW_LEVELS = frozenset({"MEMORY_ONLY", "NEEDS_VERIFICATION"})', 'PRIORITY_REVIEW_LEVELS = frozenset({"EXCERPT"})'),
    ("M09_drop_case_sort", "generate_packet.py", 'for case in sorted(golden_doc["cases"], key=lambda c: str(c["case_id"])):', 'for case in reversed(golden_doc["cases"]):'),
    ("M10_drop_itr_sort", "generate_packet.py", 'for case in sorted(itr_doc["cases"], key=lambda c: str(c["case_id"])):', 'for case in reversed(itr_doc["cases"]):'),
    ("M11_prefill_verdict", "generate_packet.py", '"ca_verdict": "",', '"ca_verdict": "AGREE",'),
    ("M12_drop_scope_blocked_mask", "generate_packet.py", 'if not isinstance(new_obj, dict):\n                new_tax = "SCOPE_BLOCKED"', 'if not isinstance(new_obj, dict):\n                new_tax = "0.00"'),
    ("M13_drop_lineterminator", "generate_packet.py", 'writer = csv.writer(handle, lineterminator="\\n")', 'writer = csv.writer(handle, lineterminator="\\r\\n")'),
    ("M14_allow_cr_ascii", "generate_packet.py", 'collapsed = raw.replace("\\r", " ").replace("\\n", " ")', 'collapsed = raw'),
    ("M15_skip_feb30_date", "generate_packet.py", "date.fromisoformat(date_text)", "pass"),
    ("M16_drop_missing_name_check", "verify_review.py", "if _is_invalid_ca_name(ca_name):", "if False:"),
    ("M17_drop_membership_check", "verify_review.py", "if not ca_mem or _is_placeholder(ca_mem) or not CA_MEMBERSHIP_RE.fullmatch(ca_mem) or not _has_real_digits(ca_mem):", "if False:"),
    ("M18_allow_all_zero_membership", "verify_review.py", 'return len(digits) >= 4 and (len(set(digits)) > 1 or digits[0] != "0")', "return len(digits) >= 4"),
    ("M29_allow_unicode_digits", "verify_review.py", "digits = [ch for ch in val if ch.isascii() and ch.isdigit()]", "digits = [ch for ch in val if ch.isdigit()]"),
    ("M30_allow_self_approval_tokens", "verify_review.py", "return bool(tokens & SELF_APPROVAL_TOKENS)", "return False"),
    ("M19_allow_invalid_verdict", "verify_review.py", "if verdict not in ALLOWED_VERDICTS:", "if False:"),
    ("M20_flip_verifier_claim_flag", "verify_review.py", '"ca_flags_mutated": False,', '"ca_flags_mutated": True,'),
    ("M21_drop_duplicate_id_check", "verify_review.py", "if cid in seen_ids:", "if False:"),
    ("M22_drop_missing_id_check", "verify_review.py", "for m_id in missing_ids:", "for m_id in []:"),
    ("M23_drop_header_check", "verify_review.py", "if reader.fieldnames != CSV_COLUMNS:", "if False:"),
    ("M24_drop_nul_check", "verify_review.py", 'if b"\\x00" in raw_bytes:', "if False:"),
    ("M25_drop_bom_support", "verify_review.py", 'text = raw_bytes.decode("utf-8-sig")', 'text = raw_bytes.decode("ascii")'),
    ("M26_drop_ca_date_check", "verify_review.py", "date.fromisoformat(ca_dt)", "pass"),
    ("M27_corrupt_statement_text", "verify_review.py", "approvals are the CA's, not ours", "approvals are TaxDesk verified"),
    ("M28_drop_name_formula_guard", "verify_review.py", 'if not cleaned or _is_placeholder(cleaned) or len(cleaned) < 3 or cleaned[0] in ("=", "+", "@", "-"):', 'if not cleaned or _is_placeholder(cleaned) or len(cleaned) < 3:'),
]


def main() -> int:
    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        tmp_root = Path(td) / "ca_review"
        shutil.copytree(CA_DIR, tmp_root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        test_copy = tmp_root / "test_ca_review.py"

        for mid, rel_file, old, new in MUTATIONS:
            target = tmp_root / rel_file
            orig = target.read_text(encoding="utf-8")
            assert old in orig, f"{mid}: target snippet not found in {rel_file}"
            target.write_text(orig.replace(old, new, 1), encoding="utf-8", newline="\n")
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", "-B", str(test_copy)],
                    cwd=str(tmp_root),
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode != 0:
                    killed += 1
                else:
                    survived.append(mid)
            finally:
                target.write_text(orig, encoding="utf-8", newline="\n")

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print("SURVIVED:", ", ".join(survived))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
