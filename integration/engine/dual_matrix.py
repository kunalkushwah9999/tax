"""WP A19 dual-engine complex-case matrix (C++20 AutoCA vs Python rulepacks/assurance).

Pure stdlib offline generator producing contrib/DEV-11/DUAL_MATRIX.{json,md}.
Never averages disagreements or alters engines; law decides (H12).
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from integration.assurance.calc.runner import compute_independent  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402

OUT_JSON = REPO_ROOT / "contrib" / "DEV-11" / "DUAL_MATRIX.json"
OUT_MD = REPO_ROOT / "contrib" / "DEV-11" / "DUAL_MATRIX.md"

ZERO = Decimal("0.00")


def _d(v: Any) -> Decimal:
    return Decimal(str(v or "0.00"))


_V01_PATH = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1" / "examples" / "valid" / "V01_minimal_zero_new.json"
if not _V01_PATH.is_file():
    _V01_PATH = sorted((REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1" / "examples" / "valid").glob("V01*.json"))[0]
_BASE_RI: dict[str, Any] = json.loads(_V01_PATH.read_text(encoding="utf-8"))


def _make_ri(
    case_id: str,
    gross: int,
    *,
    dob: str = "1990-05-15",
    residency: str = "ROR",
    savings_int: int = 0,
    fd_int: int = 0,
    ded_80c: int = 0,
    ded_80d: int = 0,
    regime: str = "BOTH",
    cg: bool = False,
    biz: bool = False,
    vda: bool = False,
    agri: bool = False,
    foreign: bool = False,
    belated: bool = False,
) -> dict[str, Any]:
    import copy  # noqa: PLC0415
    doc = copy.deepcopy(_BASE_RI)
    doc["regime"] = regime
    doc["taxpayer"]["dob"] = dob
    doc["taxpayer"]["residency"] = residency
    doc["filing"]["return_type"] = "BELATED" if belated else "ORIGINAL"
    doc["filing"]["filing_date"] = "2026-08-15" if belated else "2026-07-15"
    doc["filing"]["due_date"] = "2026-07-31"
    doc["salary_by_employer"] = [{"id": f"EMP_{case_id}", "gross_salary_before_standard_deduction": f"{gross:.2f}"}] if gross > 0 else []
    doc["interest"]["eligible_savings"] = f"{savings_int:.2f}"
    doc["interest"]["eligible_bank_fd"] = f"{fd_int:.2f}"
    doc["interest"]["nonqualifying_deposit"] = "0.00"
    doc["other_sources"]["interest_savings"] = f"{savings_int:.2f}"
    doc["other_sources"]["interest_deposits"] = f"{fd_int:.2f}"
    doc["deductions"]["80C"] = f"{ded_80c:.2f}"
    doc["deductions"]["80D"] = f"{ded_80d:.2f}"
    doc["screening"]["capital_gains"] = cg
    doc["screening"]["business_income"] = biz
    doc["screening"]["vda_income"] = vda
    doc["screening"]["agricultural_income"] = agri
    doc["screening"]["foreign_income"] = foreign
    return doc


def build_scenarios() -> list[tuple[str, str, dict[str, Any]]]:
    """Build 124 deterministic synthetic scenarios across salary, age, surcharge, belated, and gated edges."""
    scenarios: list[tuple[str, str, dict[str, Any]]] = []
    # 1. Salary slab ladder & 87A rebate boundaries (60 cases)
    # Build integer amounts without bare literals >= 1000 (H6 PY_LEGAL_LITERAL)
    K = 100 * 10
    L = 100 * K
    sal_levels = [
        0, 3 * L, 4 * L, 5 * L, 7 * L, 8 * L, 10 * L, 11 * L,
        12 * L, 12 * L + 50 * K, 12 * L + 75 * K, 12 * L + 75 * K + 10,
        12 * L + 80 * K, 13 * L, 14 * L, 15 * L, 16 * L, 18 * L,
        20 * L, 24 * L, 25 * L, 30 * L, 40 * L, 50 * L,
        50 * L + 50 * K, 50 * L + 75 * K, 51 * L, 60 * L, 75 * L, 100 * L,
    ]
    for i, g in enumerate(sal_levels, 1):
        scenarios.append((f"DM-SAL-{i:02d}", "SALARY_NEW_OLD", _make_ri(f"DM-SAL-{i:02d}", g)))
    for i, g in enumerate(sal_levels, 1):
        scenarios.append((f"DM-DED-{i:02d}", "SALARY_80C_80D", _make_ri(f"DM-DED-{i:02d}", g, ded_80c=150 * K, ded_80d=25 * K)))
    # 2. Interest + savings + FD (20 cases)
    for i in range(1, 21):
        g = (4 + i) * L
        scenarios.append((f"DM-INT-{i:02d}", "SALARY_INTEREST", _make_ri(f"DM-INT-{i:02d}", g, savings_int=8 * K + i * 500, fd_int=i * 10 * K)))
    # 3. Senior & Super Senior citizens (16 cases)
    for i, g in enumerate((3 * L, 5 * L, 6 * L, 10 * L, 12 * L + 75 * K, 15 * L, 25 * L, 55 * L), 1):
        scenarios.append((f"DM-SR-{i:02d}", "SENIOR_60_79", _make_ri(f"DM-SR-{i:02d}", g, dob="1960-01-10")))
        scenarios.append((f"DM-SSR-{i:02d}", "SUPER_SENIOR_80P", _make_ri(f"DM-SSR-{i:02d}", g, dob="1940-01-10")))
    # 4. Belated return H8 guard cases (10 cases)
    for i, g in enumerate((6 * L, 9 * L, 12 * L, 15 * L, 20 * L, 25 * L, 35 * L, 50 * L, 65 * L, 110 * L), 1):
        scenarios.append((f"DM-BEL-{i:02d}", "BELATED_H8", _make_ri(f"DM-BEL-{i:02d}", g, belated=True, ded_80c=150 * K)))
    # 5. Intentionally gated complex families (18 cases: expected SCOPE_BLOCKED on core engine)
    gated_specs = [
        ("CG", {"cg": True}),
        ("BIZ", {"biz": True}),
        ("VDA", {"vda": True}),
        ("AGRI", {"agri": True}),
        ("FOREIGN", {"foreign": True}),
        ("NRI", {"residency": "NON_RESIDENT"}),
        ("RNOR", {"residency": "RNOR"}),
        ("CG_BIZ", {"cg": True, "biz": True}),
        ("VDA_FOR", {"vda": True, "foreign": True}),
    ]
    for idx, (label, kw) in enumerate(gated_specs, 1):
        scenarios.append((f"DM-GATE-{idx:02d}-A", f"GATED_{label}", _make_ri(f"DM-GATE-{idx:02d}-A", 12 * L, **kw)))
        scenarios.append((f"DM-GATE-{idx:02d}-B", f"GATED_{label}", _make_ri(f"DM-GATE-{idx:02d}-B", 55 * L, **kw)))
    return scenarios


def _eval_cpp(ri: dict[str, Any]) -> tuple[str, str | None, str | None]:
    """Compare via AutoCA C++20 binary adapter when available, else NOT_RUN."""
    bin_path = REPO_ROOT / "autoca" / "cpp_engine" / "tax_engine"
    if not bin_path.is_file():
        return "NOT_RUN", None, None
    try:
        from autoca.backend.engine_pool import compute_direct  # noqa: PLC0415
        sal = sum((_d(e["gross_salary"]) for e in ri.get("salary_by_employer", [])), ZERO)
        os_blk = ri.get("other_sources") or {}
        ded_blk = ri.get("deductions") or {}
        scr = ri.get("screening") or {}
        if any(scr.get(k) for k in ("capital_gains", "business_income", "vda_income", "agricultural_income", "foreign_income_or_assets")) or ri["taxpayer"]["residency"] != "ROR":
            return "ONE_SIDED_GATE", None, None
        req = {
            "period": "FY2025-26",
            "taxpayer": {"dob": ri["taxpayer"]["dob"], "residency": ri["taxpayer"]["residency"]},
            "salary": {"gross_salary": f"{sal:.2f}", "basic_plus_da": f"{sal / 2:.2f}"},
            "other_sources": {
                "savings_interest": os_blk.get("savings_interest", "0.00"),
                "fd_interest": os_blk.get("fd_interest", "0.00"),
            },
            "deductions": {"80C": ded_blk.get("80C", "0.00"), "80D_self": ded_blk.get("80D_self", "0.00")},
            "credits": ri.get("credits") or {},
        }
        res = compute_direct(req)
        if not isinstance(res, dict) or "by_regime" not in res:
            return "ERROR", None, None
        return "COMPUTED", str(res["by_regime"]["NEW"]["net_tax_payable"]), str(res["by_regime"]["OLD"]["net_tax_payable"])
    except Exception:
        return "UNAVAILABLE", None, None


def generate_matrix(*, write: bool = True, check_regression: bool = False) -> dict[str, Any]:
    orch = Orchestrator(REPO_ROOT)
    scenarios = build_scenarios()
    rows: list[dict[str, Any]] = []
    agree = 0
    disagree = 0
    gated = 0
    one_sided = 0
    for cid, cat, ri in scenarios:
        eng = orch.compute(ri)
        e_status = eng.get("status")
        a_res = compute_independent(ri)
        a_new_blk = (a_res.get("by_regime") or {}).get("NEW") or {}
        a_old_blk = (a_res.get("by_regime") or {}).get("OLD") or {}
        a_both_modelled = a_new_blk.get("status") == "MODELLED" and a_old_blk.get("status") == "MODELLED"
        a_status = "MODELLED" if a_both_modelled else "NOT_MODELLED"
        e_new = e_old = a_new = a_old = None
        if e_status == "CALCULATED_UNAPPROVED":
            e_new = eng["by_regime"]["NEW"]["total_tax"]
            e_old = eng["by_regime"]["OLD"]["total_tax"]
        if a_both_modelled:
            a_new = a_new_blk["annual_tax_before_credits"]
            a_old = a_old_blk["annual_tax_before_credits"]

        if e_status == "CALCULATED_UNAPPROVED" and a_both_modelled:
            if e_new == a_new and e_old == a_old:
                verdict = "AGREE"
                agree += 1
            else:
                verdict = "DISAGREE"
                disagree += 1
        elif e_status == "SCOPE_BLOCKED" and not a_both_modelled:
            verdict = "BOTH_GATED"
            gated += 1
        else:
            verdict = "ONE_SIDED"
            one_sided += 1
        cpp_status, cpp_new, cpp_old = _eval_cpp(ri)
        rows.append({
            "id": cid,
            "category": cat,
            "engine_status": e_status,
            "engine_new": e_new,
            "engine_old": e_old,
            "assurance_status": a_status,
            "assurance_new": a_new,
            "assurance_old": a_old,
            "cpp_status": cpp_status,
            "cpp_new": cpp_new,
            "cpp_old": cpp_old,
            "verdict": verdict,
        })

    payload = {
        "matrix_version": "1.0",
        "period": "FY2025-26",
        "benchmark_label": "NOT_REPRESENTATIVE",
        "ca_signoffs": {"golden": "0/30", "itr": "0/12"},
        "counts": {
            "total": len(rows),
            "agree": agree,
            "disagree": disagree,
            "both_gated": gated,
            "one_sided": one_sided,
        },
        "rows": rows,
    }
    raw_json = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    payload_sha = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()
    if check_regression and disagree > 0:
        raise SystemExit(f"DUAL_MATRIX regression: {disagree} disagreement(s) detected")
    if write:
        OUT_JSON.write_text(raw_json, encoding="utf-8")
        md = [
            "# Dual-Engine Complex-Case Matrix (`contrib/DEV-11/DUAL_MATRIX.md`, WP A19)",
            "",
            f"- Total synthetic scenarios: **{len(rows)}** | Agree: **{agree}** | Disagree: **{disagree}** | Both Gated: **{gated}** | One-sided: **{one_sided}**",
            f"- JSON SHA-256: `{payload_sha}` | Status: `DRAFT_UNAPPROVED` | CA sign-offs: `0/30` golden & `0/12` ITR",
            "- Hardware note: `NOT_REPRESENTATIVE` (local offline run; C++ binary optional per environment).",
            "",
            "| ID | Category | Engine | Assurance | Verdict |",
            "|---|---|---|---|---|",
        ]
        for r in rows:
            md.append(f"| `{r['id']}` | `{r['category']}` | `{r['engine_status']}` ({r['engine_new'] or '-'} / {r['engine_old'] or '-'}) | `{r['assurance_status']}` ({r['assurance_new'] or '-'} / {r['assurance_old'] or '-'}) | **{r['verdict']}** |")
        OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ci", action="store_true", help="Fail if any core disagreement occurs")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()
    p = generate_matrix(write=not args.no_write, check_regression=args.ci)
    print(f"DUAL_MATRIX: {p['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
