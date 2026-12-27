"""Generate WP F02/F03/F04 parameter audits from live rulepack JSON (zero fabricated citations)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent

GROUPS = {
    "PARAM_AUDIT_A.md": (
        "WP F02 — Parameter Audit A: Core Packs",
        ["SALEXEMP_FY2526", "SALPERQ_FY2526", "HPOS_FY2526", "SETOFF_FY2526", "DEDVIA_FY2526", "LIABILITY_FY2526", "SURCHARGE_FY2526", "ASSEMBLER_FY2526"],
    ),
    "PARAM_AUDIT_B.md": (
        "WP F03 — Parameter Audit B: Capital-Gains Family",
        ["LOTMATCH_FY2526", "CG_FY2526", "CG_PROPERTY_FY2526", "BFCL_FY2526", "CG_EXEMPT_FY2526", "VDA_FY2526", "ESOP_RSU_FY2526"],
    ),
    "PARAM_AUDIT_C.md": (
        "WP F04 — Parameter Audit C: Business, Compliance, Form Selection, Complex & Assurance",
        ["PRES_FY2526", "TRADER_FY2526", "COMPLIANCE_FY2526", "ITRFORM_SELECT_FY2526", "WHATIF_FY2526", "RESIDENCY_FY2526", "OSRC_FY2526", "FOREIGN_FY2526", "AGRI_FY2526"],
    ),
}


def _collect(obj: Any, prefix: str = "") -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    if isinstance(obj, dict):
        rl = obj.get("reading_level") or obj.get("reading")
        if isinstance(rl, str):
            pid = str(obj.get("id") or prefix or "root")
            cit = str(obj.get("citation_1961") or obj.get("citation") or "-")
            val = json.dumps(obj.get("value"), ensure_ascii=True)[:60] if "value" in obj else "-"
            rows.append((pid, rl, cit.replace("|", "/"), val.replace("|", "/")))
            return rows
        for k, v in sorted(obj.items()):
            rows.extend(_collect(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, it in enumerate(obj):
            rows.extend(_collect(it, f"{prefix}[{i}]"))
    return rows


def main() -> int:
    for fname, (title, packs) in GROUPS.items():
        lines = [
            f"# {title}",
            "",
            "Generated offline from live `params/FY2025-26.json` files by `docs/research/make_param_audits.py`.",
            "Status: `DRAFT_UNAPPROVED` | Independent CA sign-offs: `0/30` golden & `0/12` ITR | Bare Gazette PDFs `NOT_RUN`.",
            "",
            "| Pack | Param ID | Reading Level | Citation (1961) | Value (truncated) |",
            "|---|---|---|---|---|",
        ]
        total = 0
        for p in packs:
            pdir = REPO_ROOT / "rulepacks" / p / "params"
            if not pdir.is_dir():
                continue
            for pf in sorted(pdir.glob("*.json")):
                for pid, rl, cit, val in _collect(json.loads(pf.read_text(encoding="utf-8"))):
                    lines.append(f"| `{p}` | `{pid}` | `{rl}` | {cit} | `{val}` |")
                    total += 1
        if fname == "PARAM_AUDIT_C.md":
            ap = REPO_ROOT / "integration" / "assurance" / "params" / "fy2526.json"
            if ap.is_file():
                for pid, rl, cit, val in _collect(json.loads(ap.read_text(encoding="utf-8"))):
                    lines.append(f"| `integration/assurance` | `{pid}` | `{rl}` | {cit} | `{val}` |")
                    total += 1
        lines.append(f"\nTotal audited entries: **{total}**\n")
        (OUT_DIR / fname).write_text("\n".join(lines), encoding="utf-8")
        print(f"wrote {fname}: {total} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
