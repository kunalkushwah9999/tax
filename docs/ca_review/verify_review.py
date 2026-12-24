"""Fail-closed verifier for CA-filled review CSVs (never sets any approval claim flag)."""
from __future__ import annotations

import argparse
import csv
from datetime import date
import json
from pathlib import Path
import re
import sys
from typing import Any

CA_REVIEW_DIR = Path(__file__).resolve().parent
if str(CA_REVIEW_DIR) not in sys.path:
    sys.path.insert(0, str(CA_REVIEW_DIR))

from generate_packet import CSV_COLUMNS, DATE_ISO_RE  # noqa: E402

ALLOWED_VERDICTS = ("AGREE", "DISAGREE", "UNSURE")
PLACEHOLDER_IDENTITIES = frozenset(
    {
        "NA",
        "N/A",
        "NONE",
        "NULL",
        "NIL",
        "TBD",
        "TO" + "DO",
        "UNKNOWN",
        "TEST",
        "ADMIN",
        "-",
        "--",
        "0",
        "0000",
        "000000",
    }
)
SELF_APPROVAL_TOKENS = frozenset(
    {
        "TAXDESK",
        "AUTOCA",
        "SELF",
        "SYSTEM",
        "BOT",
        "LLM",
        "AI",
        "GPT",
        "CLAUDE",
        "GEMINI",
        "ANTIGRAVITY",
    }
)
CA_MEMBERSHIP_RE = re.compile(r"^(?=.*[0-9]{4,})[A-Za-z0-9/-]{4,24}$")


class ReviewVerificationError(ValueError):
    """Structured fail-closed error emitted on invalid or incomplete CA CSV rows."""

    def __init__(self, findings: list[dict[str, str]]) -> None:
        self.findings = findings
        summary = "; ".join(f"{f['code']}({f['case_id']}): {f['message']}" for f in findings[:5])
        super().__init__(summary)


def _is_placeholder(val: str) -> bool:
    return val.strip().upper() in PLACEHOLDER_IDENTITIES


def _is_invalid_ca_name(val: str) -> bool:
    cleaned = val.strip()
    if not cleaned or _is_placeholder(cleaned) or len(cleaned) < 3 or cleaned[0] in ("=", "+", "@", "-"):
        return True
    if not any(ch.isalpha() for ch in cleaned):
        return True
    tokens = {tok for tok in re.split(r"[^A-Za-z0-9]+", cleaned.upper()) if tok}
    return bool(tokens & SELF_APPROVAL_TOKENS)


def _has_real_digits(val: str) -> bool:
    digits = [ch for ch in val if ch.isascii() and ch.isdigit()]
    return len(digits) >= 4 and (len(set(digits)) > 1 or digits[0] != "0")


def _verify_single_csv(
    csv_path: Path,
    *,
    expected_ids: list[str],
    dataset_label: str,
) -> dict[str, Any]:
    if not csv_path.is_file():
        raise ReviewVerificationError([{"code": "FILE_NOT_FOUND", "case_id": dataset_label, "message": "CSV file not found"}])

    raw_bytes = csv_path.read_bytes()
    if b"\x00" in raw_bytes:
        raise ReviewVerificationError([{"code": "INVALID_ENCODING", "case_id": dataset_label, "message": "NUL byte detected"}])
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ReviewVerificationError([{"code": "INVALID_ENCODING", "case_id": dataset_label, "message": str(exc)}]) from exc

    reader = csv.DictReader(text.splitlines())
    if reader.fieldnames != CSV_COLUMNS:
        raise ReviewVerificationError(
            [
                {
                    "code": "INVALID_HEADERS",
                    "case_id": dataset_label,
                    "message": f"Expected exact columns {CSV_COLUMNS}, got {reader.fieldnames}",
                }
            ]
        )

    rows = list(reader)
    findings: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    counts = {"AGREE": 0, "DISAGREE": 0, "UNSURE": 0, "UNREVIEWED": 0}
    ca_names: set[str] = set()
    disagreed_cases: list[str] = []

    for row_idx, row in enumerate(rows, start=1):
        if None in row:
            findings.append({"code": "EXTRA_COLUMNS", "case_id": f"row_{row_idx}", "message": "Row has extra unmapped columns"})
            continue
        cid = (row.get("case_id") or "").strip()
        if not cid:
            findings.append({"code": "MISSING_CASE_ID", "case_id": f"row_{row_idx}", "message": "Blank case_id"})
            continue
        if cid in seen_ids:
            findings.append({"code": "DUPLICATE_CASE_ID", "case_id": cid, "message": "Duplicate case_id"})
            continue
        seen_ids.add(cid)

        row_bad = False
        verdict = (row.get("ca_verdict") or "").strip()
        ca_name = (row.get("ca_name") or "").strip()
        ca_mem = (row.get("ca_membership_number") or "").strip()
        ca_dt = (row.get("ca_date") or "").strip()

        if ca_dt:
            if not DATE_ISO_RE.fullmatch(ca_dt):
                findings.append({"code": "INVALID_CA_DATE", "case_id": cid, "message": f"Bad date format {ca_dt!r}; expected YYYY-MM-DD"})
                row_bad = True
            else:
                try:
                    date.fromisoformat(ca_dt)
                except ValueError:
                    findings.append({"code": "INVALID_CA_DATE", "case_id": cid, "message": f"Non-existent calendar date {ca_dt!r}"})
                    row_bad = True

        if not verdict:
            if not row_bad:
                counts["UNREVIEWED"] += 1
            continue

        if verdict not in ALLOWED_VERDICTS:
            findings.append(
                {
                    "code": "INVALID_VERDICT",
                    "case_id": cid,
                    "message": f"Verdict {verdict!r} must be one of {ALLOWED_VERDICTS} or blank",
                }
            )
            continue

        if _is_invalid_ca_name(ca_name):
            findings.append(
                {
                    "code": "MISSING_CA_NAME",
                    "case_id": cid,
                    "message": "ca_name is required and non-placeholder whenever ca_verdict is filled",
                }
            )
            row_bad = True
        if not ca_mem or _is_placeholder(ca_mem) or not CA_MEMBERSHIP_RE.fullmatch(ca_mem) or not _has_real_digits(ca_mem):
            findings.append(
                {
                    "code": "MISSING_OR_INVALID_CA_MEMBERSHIP",
                    "case_id": cid,
                    "message": "Valid ca_membership_number (>= 4 digits) is required whenever ca_verdict is filled",
                }
            )
            row_bad = True

        if not row_bad:
            counts[verdict] += 1
            if verdict == "DISAGREE":
                disagreed_cases.append(cid)
            if ca_name:
                ca_names.add(ca_name)

    expected_set = set(expected_ids)
    missing_ids = sorted(expected_set - seen_ids)
    extra_ids = sorted(seen_ids - expected_set)
    for m_id in missing_ids:
        findings.append({"code": "MISSING_EXPECTED_CASE", "case_id": m_id, "message": f"Missing {dataset_label} case_id"})
    for e_id in extra_ids:
        findings.append({"code": "UNKNOWN_CASE_ID", "case_id": e_id, "message": f"Unexpected {dataset_label} case_id"})

    if findings:
        raise ReviewVerificationError(sorted(findings, key=lambda f: (f["case_id"], f["code"])))

    reviewed_total = counts["AGREE"] + counts["DISAGREE"] + counts["UNSURE"]
    names_sorted = sorted(ca_names)
    names_label = ", ".join(names_sorted) if names_sorted else "none"
    statement = f"{reviewed_total} of {len(expected_ids)} reviewed by {names_label}; approvals are the CA's, not ours"

    return {
        "dataset": dataset_label,
        "total_cases": len(expected_ids),
        "reviewed_count": reviewed_total,
        "agree_count": counts["AGREE"],
        "disagree_count": counts["DISAGREE"],
        "unsure_count": counts["UNSURE"],
        "unreviewed_count": counts["UNREVIEWED"],
        "reviewers": names_sorted,
        "disagreed_cases": sorted(disagreed_cases),
        "statement": statement,
    }


def verify_ca_reviews(
    *,
    golden_csv: Path,
    itr_csv: Path | None = None,
    golden_ids: list[str] | None = None,
    itr_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Verify filled CA CSVs strictly without mutating any repo file or claim flag."""
    exp_golden = [f"G{i:02d}" for i in range(1, 31)] if golden_ids is None else sorted(golden_ids)
    golden_res = _verify_single_csv(golden_csv, expected_ids=exp_golden, dataset_label="golden")
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "status": "VERIFIED_COUNTS_ONLY",
        "claims": {
            "approved": False,
            "filing_ready": False,
            "ca_reviewed": False,
            "production_ready": False,
            "independent_ca_approved": False,
            "ca_flags_mutated": False,
        },
        "golden": golden_res,
    }
    if itr_csv is not None:
        exp_itr = [f"F{i:02d}" for i in range(1, 13)] if itr_ids is None else sorted(itr_ids)
        report["itr_forms"] = _verify_single_csv(itr_csv, expected_ids=exp_itr, dataset_label="itr_forms")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify CA-filled review CSVs and emit counts-only report.")
    parser.add_argument("--golden", type=Path, required=True, help="Path to filled ca_golden_cases.csv")
    parser.add_argument("--itr", type=Path, default=None, help="Optional path to filled ca_itr_cases.csv")
    parser.add_argument("--out-json", type=Path, default=None, help="Optional JSON output report file")
    args = parser.parse_args(argv)
    try:
        rep = verify_ca_reviews(golden_csv=args.golden, itr_csv=args.itr)
    except ReviewVerificationError as exc:
        print(json.dumps({"status": "REJECTED", "findings": exc.findings}, indent=2, sort_keys=True))
        return 1

    text = json.dumps(rep, indent=2, ensure_ascii=True, sort_keys=True)
    if args.out_json is not None:
        args.out_json.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(rep["golden"]["statement"])
    if "itr_forms" in rep:
        print(rep["itr_forms"]["statement"])
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
