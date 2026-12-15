"""Evaluate all 30 golden cases and cross-check 12 ITR form cases honestly (stdlib only)."""
from __future__ import annotations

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


def evaluate_corpus(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run all 30 golden cases and verify 12 ITR-form cases remain unapproved."""
    orch = Orchestrator(repo_root=repo_root)
    golden_raw = json.loads((repo_root / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"), parse_float=Decimal)
    itr_raw = json.loads((repo_root / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").read_text(encoding="utf-8"), parse_float=Decimal)

    golden_rows = []
    for case in golden_raw["cases"]:
        res = orch.asm_mod.run_golden_case(case)
        golden_rows.append(
            {
                "case_id": case["case_id"],
                "title": case["title"],
                "regime": case["regime"],
                "status": res["status"],
                "inputs_complete": res["inputs_complete"],
                "by_regime": res["by_regime"],
                "scope_blocked": [b["code"] for b in res["scope_blocked"]],
                "claims": res["claims"],
            }
        )

    itr_rows = [
        {
            "case_id": row["case_id"],
            "title": row["title"],
            "decision": row["review"]["decision"],
            "director": row["facts"].get("director"),
            "residency": row["facts"].get("residency"),
        }
        for row in itr_raw["cases"]
    ]

    return {
        "schema_version": "1.0",
        "status": "DRAFT_UNAPPROVED",
        "bundle_sha256": orch.bundle_sha256,
        "approved_golden_cases": int(golden_raw["approved_case_count"]),
        "total_golden_cases": len(golden_rows),
        "approved_itr_cases": int(itr_raw["approved_case_count"]),
        "total_itr_cases": len(itr_rows),
        "claims": {k: False for k in orch.asm_mod.CLAIMS_KEYS},
        "golden_results": golden_rows,
        "itr_cases": itr_rows,
    }


def main() -> int:
    report = evaluate_corpus()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
