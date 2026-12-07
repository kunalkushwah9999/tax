#!/usr/bin/env python3
"""Reviewer workflow for the ITR form-applicability cases. It never creates an approval.

  packet  --out DIR     write a blank reviewer packet (Markdown + CSV). It contains inputs only, no engine output.
  import  CSV --out F   merge a filled CSV into a NEW json file. The original is never overwritten.
  check   [--cases F]   validate a cases file, count approvals strictly and compare approved references with the engine.

An approval needs a human reviewer's name, date, evidence id, reference version, a statement that the expectations
were written without looking at TaxDesk output, and a complete set of expected values. The tool only counts what a
person wrote. Disagreement between a reviewer and the engine is reported as a finding, never repaired.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verifier  # noqa: E402

DEFAULT_CASES = HERE / "reviewer_cases_v1.json"
FORMS = verifier.FORMS
CSV_COLUMNS = ["case_id", *FORMS, "form_to_file", "notes", "reviewer", "reviewed_on", "evidence_id", "reference_version",
               "independent_of_engine_output", "decision"]
EXPECTED_CASES = 12


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def date_ok(value) -> bool:
    try:
        datetime.date.fromisoformat(value)
        return isinstance(value, str) and len(value) == 10
    except (TypeError, ValueError):
        return False


def structure_problems(doc: dict) -> list[str]:
    problems = []
    cases = doc.get("cases")
    allowed = doc.get("allowed_expected_values", {})
    if not isinstance(cases, list) or doc.get("case_count") != len(cases) or len(cases) != EXPECTED_CASES:
        problems.append("CASE_COUNT_MISMATCH")
        return problems
    ids = [c.get("case_id") for c in cases]
    if ids != [f"F{n:02d}" for n in range(1, EXPECTED_CASES + 1)]:
        problems.append("CASE_IDS_NOT_F01_TO_F12")
    for case in cases:
        try:
            verifier.validate(case.get("facts"))
        except verifier.Rejected as error:
            problems.append(f"{case.get('case_id')}:FACTS:{error.code}")
        if case.get("synthetic") is not True:
            problems.append(f"{case.get('case_id')}:NOT_MARKED_SYNTHETIC")
        if set(case.get("expected", {})) != {*FORMS, "form_to_file", "notes"}:
            problems.append(f"{case.get('case_id')}:EXPECTED_FIELDS")
        for form in FORMS:
            value = case.get("expected", {}).get(form)
            if value is not None and value not in allowed.get("per_form", []):
                problems.append(f"{case.get('case_id')}:EXPECTED_VALUE:{form}")
        value = case.get("expected", {}).get("form_to_file")
        if value is not None and value not in allowed.get("form_to_file", []):
            problems.append(f"{case.get('case_id')}:EXPECTED_VALUE:form_to_file")
        if case.get("review", {}).get("decision") not in allowed.get("decision", []):
            problems.append(f"{case.get('case_id')}:DECISION")
    return problems


def approval_gaps(case: dict, allowed: dict) -> list[str]:
    """Empty list means the human-written record is complete enough to count as an approved reference."""
    gaps = []
    review, expected = case["review"], case["expected"]
    if review.get("decision") != "APPROVED":
        return ["DECISION_NOT_APPROVED"]
    for key in ("method", "evidence_id", "reference_version", "reviewer"):
        if not isinstance(review.get(key), str) or not review[key].strip():
            gaps.append("MISSING_" + key.upper())
    if not date_ok(review.get("reviewed_on")):
        gaps.append("MISSING_REVIEWED_ON")
    if review.get("independent_of_engine_output") is not True:
        gaps.append("INDEPENDENCE_NOT_ATTESTED")
    for form in FORMS:
        if expected.get(form) not in allowed["per_form"]:
            gaps.append("MISSING_EXPECTED_" + form)
    if expected.get("form_to_file") not in allowed["form_to_file"]:
        gaps.append("MISSING_EXPECTED_FORM_TO_FILE")
    return gaps


def engine_rows(cases: list[dict], java: bool) -> tuple[dict, str]:
    """Evaluate each case with the Java service logic when its classes exist, otherwise with the Python verifier."""
    rows = {}
    classpath = os.environ.get("ITR_FORMS_CLASSPATH")
    if java and classpath:
        lines = "".join(json.dumps(c["facts"]) + "\n" for c in cases)
        done = subprocess.run(["java", "--add-modules", "jdk.httpserver", "-cp", classpath, "com.taxplatform.startup.FormEligibilityCli"],
                              input=lines, text=True, capture_output=True, check=True, encoding="utf-8")
        for case, line in zip(cases, done.stdout.splitlines()):
            reply = json.loads(line)
            rows[case["case_id"]] = verifier.normalise_service_output(reply["result"])
        return rows, "JAVA_SERVICE_LOGIC"
    for case in cases:
        rows[case["case_id"]] = verifier.evaluate(case["facts"])
    return rows, "PYTHON_VERIFIER_ONLY"


def command_check(args) -> int:
    doc = load(args.cases)
    problems = structure_problems(doc)
    allowed = doc.get("allowed_expected_values", {})
    approved, incomplete, disagreements, agreed = [], [], [], 0
    if not problems:
        rows, source = engine_rows(doc["cases"], not args.no_java)
        for case in doc["cases"]:
            decision = case["review"]["decision"]
            gaps = approval_gaps(case, allowed)
            if decision == "APPROVED" and gaps:
                incomplete.append((case["case_id"], gaps))
            if decision == "APPROVED" and not gaps:
                approved.append(case["case_id"])
                engine = rows[case["case_id"]]
                differences = [f"{form}: reviewer {case['expected'][form]} / engine {engine['forms'][form]['status']}"
                               for form in FORMS if case["expected"][form] != engine["forms"][form]["status"]
                               and not (case["expected"][form] == "CANNOT_DETERMINE" and engine["forms"][form]["status"] == "UNDETERMINED")]
                chosen = engine["suggestion"]["form"] or "CANNOT_DETERMINE"
                if case["expected"]["form_to_file"] != chosen:
                    differences.append(f"form_to_file: reviewer {case['expected']['form_to_file']} / engine {chosen}")
                if differences:
                    disagreements.append((case["case_id"], differences))
                else:
                    agreed += 1
        if doc.get("approved_case_count") != len(approved):
            problems.append(f"APPROVED_COUNT_MISMATCH:file={doc.get('approved_case_count')}:computed={len(approved)}")
        if incomplete:
            problems.append("INCOMPLETE_APPROVAL")
    else:
        source = "NOT_RUN"
    report = {
        "cases_file": str(args.cases), "case_count": doc.get("case_count"), "approved_references": len(approved),
        "engine_agrees_on_approved": agreed, "engine_disagreements": [{"case": c, "differences": d} for c, d in disagreements],
        "incomplete_approvals": [{"case": c, "gaps": g} for c, g in incomplete], "engine_source": source,
        "problems": problems, "independent_review_complete": len(approved) == EXPECTED_CASES and agreed == EXPECTED_CASES and not problems,
        "note": "Approvals are counted only from complete human-written records. This tool never creates one.",
    }
    print(json.dumps(report, indent=2))
    return 1 if problems else 0


def command_packet(args) -> int:
    doc = load(args.cases)
    problems = structure_problems(doc)
    if problems:
        print(json.dumps({"problems": problems}, indent=2))
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    catalog = {k: v for k, v in verifier.DOMAIN.items()}
    lines = [
        "# ITR form applicability: independent reviewer packet (AY 2026-27, income year 2025-26)", "",
        "This packet has inputs only. It contains no TaxDesk output on purpose.",
        "Please decide each case from the official instructions for the AY 2026-27 ITR-1, ITR-2, ITR-3 and ITR-4 forms,",
        "without looking at TaxDesk. All people are synthetic.", "",
        "For each form write ELIGIBLE (legally usable for this person), NOT_ELIGIBLE, or CANNOT_DETERMINE (with a note).",
        "Also write the one form you would file (ITR-1, ITR-2, ITR-3, ITR-4, NONE_OF_THESE or CANNOT_DETERMINE).",
        "Then fill reviewer, reviewed_on (YYYY-MM-DD), evidence_id (for example the instruction page or paragraph you used),",
        "reference_version, and independent_of_engine_output (TRUE only if you did not see TaxDesk output).", "",
        "## Baseline for facts not listed in a persona", "",
        "Resident and ordinarily resident individual, no business income, no capital gains, no losses, no house property,",
        "no agricultural income, no winnings, no crypto, nothing foreign, no directorship, no unlisted shares, no deferred ESOP tax,",
        "no section 194N deduction, total income at most 50 lakh.", "",
        "## Cases", ""]
    for case in doc["cases"]:
        lines += [f"### {case['case_id']}: {case['title']}", "", case["persona"], "",
                  f"Rule area: {case['topic']}"]
        if case.get("reviewer_question"):
            lines.append(f"Question for the reviewer: {case['reviewer_question']}")
        lines += ["", "Declared facts:", ""]
        for key in catalog:
            lines.append(f"- {key}: {case['facts'][key]}")
        lines += ["", "| ITR-1 | ITR-2 | ITR-3 | ITR-4 | Form to file |", "|---|---|---|---|---|", "|  |  |  |  |  |", ""]
    (out / "reviewer_packet.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with (out / "reviewer_expectations.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        for case in doc["cases"]:
            writer.writerow([case["case_id"]] + [""] * (len(CSV_COLUMNS) - 2) + ["PENDING"])
    print(json.dumps({"written": [str(out / "reviewer_packet.md"), str(out / "reviewer_expectations.csv")], "contains_engine_output": False}, indent=2))
    return 0


def command_import(args) -> int:
    doc = load(args.cases)
    target = Path(args.out)
    if target.resolve() == Path(args.cases).resolve() or target.exists() and not args.replace:
        print(json.dumps({"problems": ["REFUSING_TO_OVERWRITE"]}))
        return 1
    by_id = {c["case_id"]: c for c in doc["cases"]}
    with Path(args.csv).open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if [r.get("case_id") for r in rows] != list(by_id):
        print(json.dumps({"problems": ["CSV_CASES_DO_NOT_MATCH"]}))
        return 1
    for row in rows:
        case = by_id[row["case_id"]]
        for form in (*FORMS, "form_to_file", "notes"):
            case["expected"][form] = row.get(form, "").strip() or None
        for key in ("reviewer", "reviewed_on", "evidence_id", "reference_version"):
            case["review"][key] = row.get(key, "").strip() or None
        case["review"]["method"] = "REVIEWER_CSV_IMPORT" if case["review"]["reviewer"] else None
        flag = row.get("independent_of_engine_output", "").strip().upper()
        case["review"]["independent_of_engine_output"] = True if flag == "TRUE" else False if flag == "FALSE" else None
        case["review"]["decision"] = row.get("decision", "").strip().upper() or "PENDING"
    doc["approved_case_count"] = sum(1 for c in doc["cases"] if c["review"]["decision"] == "APPROVED" and not approval_gaps(c, doc["allowed_expected_values"]))
    target.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"written": str(target), "approved_case_count": doc["approved_case_count"], "note": "Run check next. Counts come from the reviewer's complete rows only."}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("--cases", default=DEFAULT_CASES, type=Path)
    check.add_argument("--no-java", action="store_true", help="Use only the Python verifier as the engine.")
    check.set_defaults(run=command_check)
    packet = sub.add_parser("packet")
    packet.add_argument("--cases", default=DEFAULT_CASES, type=Path)
    packet.add_argument("--out", required=True)
    packet.set_defaults(run=command_packet)
    imp = sub.add_parser("import")
    imp.add_argument("csv")
    imp.add_argument("--cases", default=DEFAULT_CASES, type=Path)
    imp.add_argument("--out", required=True)
    imp.add_argument("--replace", action="store_true", help="Allow replacing an earlier imported copy (never the original).")
    imp.set_defaults(run=command_import)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
