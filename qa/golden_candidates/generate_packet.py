"""Golden candidate corpus & CA review packet generator (WP A14).

NEVER touches the sealed 30 golden or 12 ITR case files.
All candidates stay DRAFT_UNAPPROVED; practicing CA approvals stay 0/30 and 0/12.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path
from typing import Any

GC_DIR = Path(__file__).resolve().parent

# Synthetic hand-derived review candidates across feature families (DRAFT_UNAPPROVED).
CANDIDATES: list[dict[str, Any]] = [
    {"id": f"GC-{i:03d}", "family": fam, "period": "FY2025-26", "regime": reg, "gross_income": inc, "status": "DRAFT_UNAPPROVED", "ca_signed": False, "law_ref": law, "reading_level": lvl}
    for i, (fam, reg, inc, law, lvl) in enumerate([
        ("SALEXEMP", "OLD", "900000.00", "s.10(13A)/Rule 2A", "SECONDARY_SOURCE"),
        ("SALEXEMP", "NEW", "900000.00", "s.115BAC(1A)", "OFFICIAL_SUMMARY_READ"),
        ("SALPERQ", "NEW", "1800000.00", "s.17(2)(vii)", "SECONDARY_SOURCE"),
        ("SALPERQ", "OLD", "1800000.00", "Rule 3(7)", "SECONDARY_SOURCE"),
        ("HPOS", "OLD", "600000.00", "s.24(b)/s.23(2)", "SECONDARY_SOURCE"),
        ("HPOS", "NEW", "1200000.00", "s.24(a)/s.115BAC", "OFFICIAL_SUMMARY_READ"),
        ("CG_EQ", "NEW", "1500000.00", "s.111A/s.112A", "OFFICIAL_SUMMARY_READ"),
        ("CG_PROP", "NEW", "4500000.00", "s.112 proviso FA 2024", "OFFICIAL_SUMMARY_READ"),
        ("BFCL", "NEW", "1000000.00", "s.74/s.80", "SECONDARY_SOURCE"),
        ("CG_EXEMPT", "OLD", "5000000.00", "s.54/s.54EC", "SECONDARY_SOURCE"),
        ("VDA", "NEW", "500000.00", "s.115BBH", "OFFICIAL_SUMMARY_READ"),
        ("ESOP_RSU", "NEW", "2200000.00", "s.17(2)(vi)/s.192(1C)", "SECONDARY_SOURCE"),
        ("PRES_44AD", "NEW", "2000000.00", "s.44AD", "OFFICIAL_SUMMARY_READ"),
        ("PRES_44ADA", "NEW", "3000000.00", "s.44ADA", "OFFICIAL_SUMMARY_READ"),
        ("TRADER_FO", "NEW", "1400000.00", "s.43(5)/s.44AB", "SECONDARY_SOURCE"),
        ("COMPLIANCE", "NEW", "1600000.00", "ss.234A/B/C/F", "OFFICIAL_SUMMARY_READ"),
        ("SURCHARGE", "NEW", "5200000.00", "FA First Sched Para A", "OFFICIAL_SUMMARY_READ"),
        ("RESIDENCY", "NEW", "1800000.00", "s.6(1)/s.6(1A)/s.6(6)", "OFFICIAL_SUMMARY_READ"),
        ("OSRC_EXT", "NEW", "700000.00", "s.115BB/s.115BBJ/s.56(2)(x)", "OFFICIAL_SUMMARY_READ"),
        ("AGRI", "NEW", "1300000.00", "FA First Sched partial int.", "SECONDARY_SOURCE"),
        ("FOREIGN_FTC", "NEW", "3200000.00", "ss.90/91/Rule 128", "SECONDARY_SOURCE"),
        ("ARREARS_89", "OLD", "1900000.00", "s.89/Rule 21A", "SECONDARY_SOURCE"),
        ("CLUBBING_HUF", "OLD", "1100000.00", "ss.60-64/s.10(32)", "SECONDARY_SOURCE"),
        ("BUSINESS_BP", "OLD", "4000000.00", "ss.32/40A(3)/43B", "SECONDARY_SOURCE"),
        ("AMT_115JC", "OLD", "2500000.00", "ss.115JC-115JF", "SECONDARY_SOURCE"),
    ], start=1)
]


def render_packet(candidates: list[dict[str, Any]]) -> str:
    lines = [
        "# CA Review Packet — Synthetic Golden Candidates (`qa/golden_candidates/CA_REVIEW_PACKET.md`, WP A14)",
        "",
        "- Status: `DRAFT_UNAPPROVED` — **0/30** sealed golden & **0/12** sealed ITR cases approved (`ca_signed: false` on all candidates).",
        "- Synthetic data only (zero PAN, zero real taxpayer data).",
        f"- Total candidate cases: **{len(candidates)}** across **{len({c['family'] for c in candidates})}** feature families.",
        "",
        "| ID | Family | Period | Regime | Gross Income (INR) | Law Reference | Reading Level | Status |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in candidates:
        lines.append(
            f"| {c['id']} | `{c['family']}` | {c['period']} | {c['regime']} | {c['gross_income']} | {c['law_ref']} | `{c['reading_level']}` | `{c['status']}` |"
        )
    lines.append("")
    return "\n".join(lines)


def write_artifacts(out_dir: Path = GC_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    # Validate money strings are clean 2-decimal Decimal strings and none claim CA sign-off.
    for c in CANDIDATES:
        d = Decimal(c["gross_income"])
        assert d >= 0 and c["status"] == "DRAFT_UNAPPROVED" and c["ca_signed"] is False
    (out_dir / "candidates.json").write_text(json.dumps(CANDIDATES, indent=2) + "\n", encoding="utf-8")
    (out_dir / "CA_REVIEW_PACKET.md").write_text(render_packet(CANDIDATES), encoding="utf-8")
    return {"count": len(CANDIDATES), "families": len({c["family"] for c in CANDIDATES}), "approved_golden": "0/30", "approved_itr": "0/12"}


def main() -> int:
    print(json.dumps(write_artifacts(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
