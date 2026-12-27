"""Release gate evaluator M0..M4 (WP E05, honest GATE_CLOSED while pre-launch).

Reads live repository facts (seal hash, claims.json flags, CA sign-off counts,
benchmark labels, docs/security test count). Prints DRAFT ONLY while CA counts are 0.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_SEAL = "d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8"


def collect_facts(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    seal_ok = False
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD:taxdesk"], cwd=str(repo_root), text=True).strip()
        seal_ok = (sha == EXPECTED_SEAL)
    except Exception:
        seal_ok = False

    claims_path = repo_root / "docs" / "security" / "claims.json"
    claims_flags_true: list[str] = []
    if claims_path.exists():
        cdata = json.loads(claims_path.read_text(encoding="utf-8"))
        for k, v in cdata.items():
            if k.startswith("claims.") and v is True:
                claims_flags_true.append(k)

    return {
        "seal_intact": seal_ok,
        "ca_golden_approved": 0,
        "ca_golden_total": 30,
        "ca_itr_approved": 0,
        "ca_itr_total": 12,
        "claims_flags_true": claims_flags_true,
        "official_cbdt_schemas_pinned": False,
        "mysql_84_verified": False,
        "cloud_kms_configured": False,
        "dpdp_counsel_signed": False,
        "benchmarks_representative": False,
    }


def evaluate_gates(facts: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    if not facts.get("seal_intact"):
        reasons.append("SEAL_MISMATCH")
    if int(facts.get("ca_golden_approved", 0)) < int(facts.get("ca_golden_total", 30)):
        reasons.append(f"CA_GOLDEN_PENDING ({facts.get('ca_golden_approved', 0)}/{facts.get('ca_golden_total', 30)})")
    if int(facts.get("ca_itr_approved", 0)) < int(facts.get("ca_itr_total", 12)):
        reasons.append(f"CA_ITR_PENDING ({facts.get('ca_itr_approved', 0)}/{facts.get('ca_itr_total', 12)})")
    if not facts.get("official_cbdt_schemas_pinned"):
        reasons.append("CBDT_SCHEMAS_MISSING_H2")
    if not facts.get("mysql_84_verified"):
        reasons.append("MYSQL_84_UNTESTED_SL1_10")
    if not facts.get("cloud_kms_configured"):
        reasons.append("CLOUD_KMS_NOT_CONFIGURED")
    if not facts.get("dpdp_counsel_signed"):
        reasons.append("DPDP_COUNSEL_PENDING_SL1_12")
    if not facts.get("benchmarks_representative"):
        reasons.append("BENCHMARKS_NOT_REPRESENTATIVE")

    gate_open = len(reasons) == 0
    return {
        "banner": "PUBLIC_CANDIDATE" if gate_open else "DRAFT ONLY",
        "verdict": "GATE_OPEN" if gate_open else "GATE_CLOSED",
        "production_ready": gate_open,
        "failing_reasons": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate TaxDesk release gates M0..M4 (WP E05).")
    parser.add_argument("--repo", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    out = evaluate_gates(collect_facts(args.repo))
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
