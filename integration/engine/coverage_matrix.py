"""Generate and verify the ASSEMBLER coverage matrix across G01..G30 and F01..F12."""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from orchestrator import Orchestrator  # noqa: E402

BASELINE_GOLDEN_EXPECTATIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "G01": ("CALCULATED_UNAPPROVED", ()),
    "G02": ("CALCULATED_UNAPPROVED", ()),
    "G03": ("CALCULATED_UNAPPROVED", ()),
    "G04": ("CALCULATED_UNAPPROVED", ()),
    "G05": ("CALCULATED_UNAPPROVED", ()),
    "G06": ("CALCULATED_UNAPPROVED", ()),
    "G07": ("CALCULATED_UNAPPROVED", ()),
    "G08": ("CALCULATED_UNAPPROVED", ()),
    "G09": ("CALCULATED_UNAPPROVED", ()),
    "G10": ("CALCULATED_UNAPPROVED", ()),
    "G11": ("CALCULATED_UNAPPROVED", ()),
    "G12": ("CALCULATED_UNAPPROVED", ()),
    "G13": ("CALCULATED_UNAPPROVED", ()),
    "G14": ("CALCULATED_UNAPPROVED", ()),
    "G15": ("CALCULATED_UNAPPROVED", ()),
    "G16": ("CALCULATED_UNAPPROVED", ()),
    "G17": ("CALCULATED_UNAPPROVED", ()),
    "G18": ("CALCULATED_UNAPPROVED", ()),
    "G19": ("CALCULATED_UNAPPROVED", ()),
    "G20": ("CALCULATED_UNAPPROVED", ()),
    "G21": ("CALCULATED_UNAPPROVED", ()),
    "G22": ("CALCULATED_UNAPPROVED", ()),
    "G23": ("CALCULATED_UNAPPROVED", ()),
    "G24": ("CALCULATED_UNAPPROVED", ()),
    "G25": ("SCOPE_BLOCKED", ("SURCHARGE_RANGE_NOT_IN_M1",)),
    "G26": ("SCOPE_BLOCKED", ("RESIDENCY_NOT_SUPPORTED",)),
    "G27": ("SCOPE_BLOCKED", ("PRODUCT_SCOPE_UNSUPPORTED", "PRODUCT_SCOPE_UNSUPPORTED")),
    "G28": ("SCOPE_BLOCKED", ("ITR1_INELIGIBLE",)),
    "G29": ("SCOPE_BLOCKED", ("INFORMATION_REQUIRED",)),
    "G30": ("CALCULATED_UNAPPROVED", ()),
}

BASELINE_ITR_EXPECTATIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "F01": ("CALCULATED_UNAPPROVED", ()),
    "F02": ("CALCULATED_UNAPPROVED", ()),
    "F03": ("SCOPE_BLOCKED", ("PRODUCT_SCOPE_UNSUPPORTED", "PRODUCT_SCOPE_UNSUPPORTED")),
    "F04": ("SCOPE_BLOCKED", ("PRODUCT_SCOPE_UNSUPPORTED",)),
    "F05": ("SCOPE_BLOCKED", ("AGRICULTURAL_INCOME_NOT_IN_M1",)),
    "F06": ("SCOPE_BLOCKED", ("ITR1_INELIGIBLE",)),
    "F07": ("SCOPE_BLOCKED", ("RESIDENCY_NOT_SUPPORTED",)),
    "F08": ("SCOPE_BLOCKED", ("ITR1_INELIGIBLE_OUT_OF_SCOPE", "ITR1_INELIGIBLE_OUT_OF_SCOPE")),
    "F09": ("SCOPE_BLOCKED", ("PRODUCT_SCOPE_UNSUPPORTED",)),
    "F10": ("SCOPE_BLOCKED", ("PRODUCT_SCOPE_UNSUPPORTED", "PRODUCT_SCOPE_UNSUPPORTED", "PRODUCT_SCOPE_UNSUPPORTED")),
    "F11": ("SCOPE_BLOCKED", ("PRODUCT_SCOPE_UNSUPPORTED",)),
    "F12": ("SCOPE_BLOCKED", ("SURCHARGE_RANGE_NOT_IN_M1",)),
}


def map_itr_case_to_return_input(case: dict[str, Any]) -> dict[str, Any]:
    """Deterministically convert an ITR-form reviewer persona into a RETURN_INPUT_V1 probe."""
    if not isinstance(case, dict) or not isinstance(case.get("facts"), dict):
        raise ValueError("Malformed ITR reviewer case: missing facts object")
    facts = case["facts"]
    residency = str(facts.get("residency", "ROR"))
    if residency not in ("ROR", "RNOR", "NON_RESIDENT"):
        residency = "NON_RESIDENT"

    gross_sal = "5500000.00" if facts.get("income_above_50_lakh") == "YES" else "1000000.00"
    hp_list: list[dict[str, Any]] = []
    hp_flag = False
    if facts.get("house_property") == "TWO":
        hp_flag = True
        for idx, intr in (("SOP_1", "150000.00"), ("SOP_2", "120000.00")):
            hp_list.append(
                {
                    "property_id": idx,
                    "type": "SELF_OCCUPIED",
                    "ownership_share_percent": "100",
                    "rent_received_or_receivable": "0.00",
                    "municipal_value": "0.00",
                    "fair_rent": "0.00",
                    "standard_rent": "0.00",
                    "vacancy_months": 0,
                    "municipal_taxes_paid": "0.00",
                    "unrealised_rent": "0.00",
                    "arrears_received": "0.00",
                    "interest_paid_current_year": intr,
                    "pre_construction_interest_total": "0.00",
                    "construction_year_end": "2022-23",
                    "loan_purpose": "ACQUISITION_OR_CONSTRUCTION",
                    "capital_borrowed_fy": "2020-21",
                    "lender_certificate_available": True,
                }
            )
    elif facts.get("house_property") not in ("NONE", None):
        hp_flag = True

    ag_val = facts.get("agricultural_income", "NONE")
    ag_amt = "5000.00" if ag_val == "UP_TO_5000" else "0.00"
    ag_flag = ag_val not in ("NONE", "UP_TO_5000", None)

    cg_val = facts.get("capital_gains", "NONE")
    biz_val = facts.get("business_profession", "NONE")

    screening = {
        "business_income": biz_val not in ("NONE", None),
        "capital_gains": cg_val not in ("NONE", None),
        "house_property_income": hp_flag,
        "family_pension": False,
        "foreign_income": facts.get("foreign_income") == "YES",
        "foreign_assets": facts.get("foreign_assets") == "YES",
        "foreign_signing_authority": False,
        "company_director": facts.get("director") == "YES",
        "unlisted_equity": facts.get("unlisted_equity") == "YES",
        "deferred_esop_tax": facts.get("esop_deferred_tax") == "YES",
        "tds_194N": facts.get("tds_194n") == "YES",
        "brought_forward_losses": facts.get("losses_carried") == "YES",
        "carry_forward_losses": facts.get("losses_carried") == "YES",
        "vda_income": facts.get("virtual_digital_assets") == "YES",
        "lottery_or_special_rate_income": facts.get("winnings") == "YES",
        "agricultural_income": ag_flag,
        "salary_exemptions_or_professional_tax": False,
        "employer_nps_deduction": False,
        "other_unmodelled_income_or_deduction": False,
    }
    doc: dict[str, Any] = {
        "return_input_version": "1.0",
        "period": {
            "act": "ITA_1961",
            "income_fy": "2025-26",
            "assessment_year": "2026-27",
            "tax_year": None,
        },
        "taxpayer": {
            "type": "INDIVIDUAL",
            "residency": residency,
            "dob": "1990-01-01",
        },
        "regime": "BOTH",
        "filing": {
            "return_type": "ORIGINAL",
            "filing_date": "2026-07-15",
            "due_date": "2026-07-31",
        },
        "salary_by_employer": [
            {
                "id": "EMP_1",
                "gross_salary_before_standard_deduction": gross_sal,
            }
        ],
        "interest": {
            "eligible_savings": "5000.00",
            "eligible_bank_fd": "0.00",
            "nonqualifying_deposit": "0.00",
        },
        "house_properties": hp_list,
        "other_sources": {
            "interest_savings": "5000.00",
            "interest_deposits": "0.00",
            "interest_refund": "0.00",
            "dividends": "0.00",
            "family_pension": "0.00",
            "gifts_non_relative_total": "0.00",
            "winnings": "0.00",
        },
        "deductions": {
            "80C": "0.00",
            "80D": "0.00",
            "80CCD_1B": "0.00",
        },
        "exempt_income_for_rate": {
            "agricultural": ag_amt,
        },
        "credits": {
            "tds": "0.00",
            "tcs": "0.00",
            "advance_tax": "0.00",
            "self_assessment_tax": "0.00",
        },
        "fact_status": {
            "salary": "CONFIRMED",
            "interest": "CONFIRMED",
            "house_property": "CONFIRMED",
            "other_sources": "CONFIRMED",
            "deductions": "CONFIRMED",
            "credits": "CONFIRMED",
        },
        "completeness": {
            "income_completeness": "CONFIRMED",
            "deduction_inventory_complete": True,
        },
        "screening": screening,
    }
    if cg_val == "LTCG_112A_WITHIN_LIMIT":
        doc["unmodelled_income"] = {"type": "LTCG_112A", "amount": "50000.00"}
    return doc


def _row_from_cr(
    case_id: str,
    title: str,
    regime: str,
    res: dict[str, Any],
    *,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    packs_run = [str(p["pack_id"]) for p in res.get("packs", [])]
    sb_list = res.get("scope_blocked", [])
    sb_codes = [str(b["code"]) for b in sb_list]
    sb_packs = [str(b["pack_id"]) for b in sb_list]
    new_tax = res["by_regime"]["NEW"]["total_tax"] if res.get("by_regime", {}).get("NEW") else None
    old_tax = res["by_regime"]["OLD"]["total_tax"] if res.get("by_regime", {}).get("OLD") else None
    row: dict[str, Any] = {
        "case_id": case_id,
        "title": title,
        "regime": regime,
        "status": res["status"],
        "inputs_complete": res["inputs_complete"],
        "packs_run": packs_run,
        "blocking_packs": sb_packs,
        "scope_blocked_codes": sb_codes,
        "new_total_tax_snapshot": new_tax,
        "old_total_tax_snapshot": old_tax,
        "snapshot_label": "SNAPSHOT_NOT_EXPECTED_VALUE",
    }
    if extra:
        row.update(extra)
    return row


def build_coverage_matrix(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run ASSEMBLER across all 30 golden cases and 12 ITR cases and build coverage tables."""
    orch = Orchestrator(repo_root=repo_root)
    golden_raw = json.loads((repo_root / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"), parse_float=Decimal)
    itr_raw = json.loads((repo_root / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").read_text(encoding="utf-8"), parse_float=Decimal)

    golden_rows: list[dict[str, Any]] = []
    for case in golden_raw["cases"]:
        res = orch.asm_mod.run_golden_case(case)
        golden_rows.append(_row_from_cr(case["case_id"], case["title"], case["regime"], res))

    itr_rows: list[dict[str, Any]] = []
    for case in itr_raw["cases"]:
        probe_ri = map_itr_case_to_return_input(case)
        res = orch.asm_mod.run(probe_ri)
        itr_rows.append(
            _row_from_cr(
                case["case_id"],
                case["title"],
                "BOTH",
                res,
                extra={
                    "review_decision": case["review"]["decision"],
                    "reviewer_question": case["reviewer_question"],
                },
            )
        )

    golden_calc = sum(1 for r in golden_rows if r["status"] == "CALCULATED_UNAPPROVED")
    golden_sb = sum(1 for r in golden_rows if r["status"] == "SCOPE_BLOCKED")
    itr_calc = sum(1 for r in itr_rows if r["status"] == "CALCULATED_UNAPPROVED")
    itr_sb = sum(1 for r in itr_rows if r["status"] == "SCOPE_BLOCKED")

    return {
        "schema_version": "coverage-matrix-v1",
        "status": "DRAFT_UNAPPROVED",
        "bundle_sha256": orch.bundle_sha256,
        "approved_golden_cases": int(golden_raw["approved_case_count"]),
        "total_golden_cases": len(golden_rows),
        "golden_calculated_unapproved": golden_calc,
        "golden_scope_blocked": golden_sb,
        "approved_itr_cases": int(itr_raw["approved_case_count"]),
        "total_itr_cases": len(itr_rows),
        "itr_calculated_unapproved": itr_calc,
        "itr_scope_blocked": itr_sb,
        "claims": {k: False for k in orch.asm_mod.CLAIMS_KEYS},
        "golden_cases": golden_rows,
        "itr_cases": itr_rows,
    }


def verify_no_silent_status_drift(
    report: dict[str, Any],
    golden_expected: dict[str, tuple[str, tuple[str, ...]]] | None = None,
    itr_expected: dict[str, tuple[str, tuple[str, ...]]] | None = None,
) -> list[str]:
    """Fail closed if any G01..G30 or F01..F12 case drifts from pinned status/scope codes."""
    g_exp = BASELINE_GOLDEN_EXPECTATIONS if golden_expected is None else golden_expected
    f_exp = BASELINE_ITR_EXPECTATIONS if itr_expected is None else itr_expected
    drifts: list[str] = []

    g_seen: set[str] = set()
    for row in report.get("golden_cases", []):
        cid = row.get("case_id")
        if not isinstance(cid, str):
            drifts.append("golden row missing string case_id")
            continue
        g_seen.add(cid)
        if cid not in g_exp:
            drifts.append(f"unexpected golden case {cid}")
            continue
        exp_st, exp_codes = g_exp[cid]
        got_codes = tuple(row.get("scope_blocked_codes", []))
        if row.get("status") != exp_st or got_codes != exp_codes:
            drifts.append(f"golden {cid}: expected {(exp_st, exp_codes)}, got {(row.get('status'), got_codes)}")
    for missing in sorted(set(g_exp) - g_seen):
        drifts.append(f"missing golden case {missing}")

    f_seen: set[str] = set()
    for row in report.get("itr_cases", []):
        cid = row.get("case_id")
        if not isinstance(cid, str):
            drifts.append("itr row missing string case_id")
            continue
        f_seen.add(cid)
        if cid not in f_exp:
            drifts.append(f"unexpected itr case {cid}")
            continue
        exp_st, exp_codes = f_exp[cid]
        got_codes = tuple(row.get("scope_blocked_codes", []))
        if row.get("status") != exp_st or got_codes != exp_codes:
            drifts.append(f"itr {cid}: expected {(exp_st, exp_codes)}, got {(row.get('status'), got_codes)}")
    for missing in sorted(set(f_exp) - f_seen):
        drifts.append(f"missing itr case {missing}")

    return drifts


def _esc_md(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def render_markdown(report: dict[str, Any]) -> str:
    """Render deterministic ASCII Markdown coverage table from machine-generated matrix."""
    lines: list[str] = [
        "# ASSEMBLER_FY2526 Coverage Matrix (`G01..G30` & `F01..F12`)",
        "",
        "Status: **DRAFT_UNAPPROVED** (generated by `integration/engine/coverage_matrix.py`; never hand-edited).",
        f"Bundle SHA-256: `{report['bundle_sha256']}`",
        "",
        "## Summary",
        "",
        f"- **Golden Corpus (`G01..G30`):** `{report['golden_calculated_unapproved']} / {report['total_golden_cases']}` `CALCULATED_UNAPPROVED`, `{report['golden_scope_blocked']} / {report['total_golden_cases']}` `SCOPE_BLOCKED` (`approved_golden_cases = {report['approved_golden_cases']}`).",
        f"- **ITR Reviewer Corpus (`F01..F12`):** `{report['itr_calculated_unapproved']} / {report['total_itr_cases']}` `CALCULATED_UNAPPROVED`, `{report['itr_scope_blocked']} / {report['total_itr_cases']}` `SCOPE_BLOCKED` (`approved_itr_cases = {report['approved_itr_cases']}`; all `decision = PENDING`).",
        "- **Snapshot Disclaimer:** Tax values below are **`SNAPSHOT_NOT_EXPECTED_VALUE`** (unapproved engine outputs, not independent CA expectations). All claim flags are strictly `false`.",
        "",
        "## Golden Cases (`G01..G30`)",
        "",
        "| Case | Regime | Status | Complete | Packs Run | Blocking Pack(s) | Scope Codes | NEW Tax (`SNAPSHOT_NOT_EXPECTED_VALUE`) | OLD Tax (`SNAPSHOT_NOT_EXPECTED_VALUE`) | Title |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in report["golden_cases"]:
        packs_str = ", ".join(row["packs_run"])
        bpacks_str = ", ".join(row["blocking_packs"]) if row["blocking_packs"] else "-"
        sc_str = ", ".join(row["scope_blocked_codes"]) if row["scope_blocked_codes"] else "-"
        nt = row["new_total_tax_snapshot"] if row["new_total_tax_snapshot"] is not None else "-"
        ot = row["old_total_tax_snapshot"] if row["old_total_tax_snapshot"] is not None else "-"
        lines.append(
            f"| {row['case_id']} | {row['regime']} | {row['status']} | {str(row['inputs_complete']).lower()} | {_esc_md(packs_str)} | {_esc_md(bpacks_str)} | {_esc_md(sc_str)} | {nt} | {ot} | {_esc_md(row['title'])} |"
        )

    lines.extend(
        [
            "",
            "## ITR-Form Reviewer Cases (`F01..F12`)",
            "",
            "Synthetic `RETURN_INPUT_V1` probes derived strictly from `facts` in `taxdesk/itr_forms/reviewer_cases_v1.json`:",
            "",
            "| Case | Review | Status | Packs Run | Blocking Pack(s) | Scope Codes | NEW Tax (`SNAPSHOT_NOT_EXPECTED_VALUE`) | OLD Tax (`SNAPSHOT_NOT_EXPECTED_VALUE`) | Title |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for row in report["itr_cases"]:
        packs_str = ", ".join(row["packs_run"])
        bpacks_str = ", ".join(row["blocking_packs"]) if row["blocking_packs"] else "-"
        sc_str = ", ".join(row["scope_blocked_codes"]) if row["scope_blocked_codes"] else "-"
        nt = row["new_total_tax_snapshot"] if row["new_total_tax_snapshot"] is not None else "-"
        ot = row["old_total_tax_snapshot"] if row["old_total_tax_snapshot"] is not None else "-"
        lines.append(
            f"| {row['case_id']} | {row['review_decision']} | {row['status']} | {_esc_md(packs_str)} | {_esc_md(bpacks_str)} | {_esc_md(sc_str)} | {nt} | {ot} | {_esc_md(row['title'])} |"
        )

    lines.append("")
    return "\n".join(lines)


def write_outputs(repo_root: Path = REPO_ROOT) -> tuple[Path, Path, dict[str, Any]]:
    report = build_coverage_matrix(repo_root)
    drifts = verify_no_silent_status_drift(report)
    if drifts:
        raise AssertionError("Silent coverage status drift detected: " + "; ".join(drifts))
    out_dir = repo_root / "contrib" / "DEV-11"
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "COVERAGE_MATRIX.md"
    json_path = out_dir / "COVERAGE_MATRIX.json"
    md_path.write_bytes(render_markdown(report).encode("ascii"))
    json_text = json.dumps(report, indent=2) + "\n"
    json_path.write_bytes(json_text.encode("ascii"))
    return md_path, json_path, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify ASSEMBLER coverage matrix.")
    parser.add_argument("--write", action="store_true", help="Write COVERAGE_MATRIX.md and .json")
    parser.add_argument("--check", action="store_true", help="Verify committed artifacts match live output and pinned statuses")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON matrix to stdout")
    args = parser.parse_args(argv)

    if args.write:
        md_p, js_p, rep = write_outputs(REPO_ROOT)
        if not args.as_json:
            print(f"WROTE {md_p.name} ({rep['golden_calculated_unapproved']}/{rep['total_golden_cases']} golden, {rep['itr_calculated_unapproved']}/{rep['total_itr_cases']} itr)")
            print(f"WROTE {js_p.name}")
        else:
            print(json.dumps(rep, indent=2))
        return 0

    rep = build_coverage_matrix(REPO_ROOT)
    drifts = verify_no_silent_status_drift(rep)
    if drifts:
        print("COVERAGE DRIFT FAIL: " + "; ".join(drifts), file=sys.stderr)
        return 1

    if args.check:
        md_path = REPO_ROOT / "contrib" / "DEV-11" / "COVERAGE_MATRIX.md"
        json_path = REPO_ROOT / "contrib" / "DEV-11" / "COVERAGE_MATRIX.json"
        if not md_path.is_file() or not json_path.is_file():
            print("COVERAGE CHECK FAIL: missing generated files", file=sys.stderr)
            return 1
        exp_md = render_markdown(rep).encode("ascii")
        exp_js = (json.dumps(rep, indent=2) + "\n").encode("ascii")
        if md_path.read_bytes() != exp_md or json_path.read_bytes() != exp_js:
            print("COVERAGE CHECK FAIL: generated matrix differs from disk", file=sys.stderr)
            return 1
        print(f"coverage_matrix OK: golden={rep['golden_calculated_unapproved']}/{rep['total_golden_cases']} calc, itr={rep['itr_calculated_unapproved']}/{rep['total_itr_cases']} calc")
        return 0

    if args.as_json:
        print(json.dumps(rep, indent=2))
    else:
        sys.stdout.write(render_markdown(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
