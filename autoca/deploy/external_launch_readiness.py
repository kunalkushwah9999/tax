"""One-command owner launch readiness report for ReduceTaxPe (zero secrets printed)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.external_adapters import integrations_readiness  # noqa: E402
from autoca.deploy.env_check import parse_env_text, validate_env  # noqa: E402


def build_report(env_path: Path | None) -> dict:
    env = parse_env_text(env_path.read_text(encoding="utf-8")) if (env_path and env_path.is_file()) else {}
    env_issues = validate_env(env) if env else ["ENV_FILE_NOT_SUPPLIED"]
    adapters = integrations_readiness(env)
    return {
        "product": "ReduceTaxPe",
        "env_file_checked": str(env_path) if env_path else None,
        "env_ok": len(env_issues) == 0,
        "env_issues": env_issues,
        "adapters": adapters,
        "human_gates_status": {
            "H-1_CA_SIGN_OFF": "PENDING (0/30 golden & 0/12 ITR)",
            "H-2_CBDT_GSP_TRACES": "PENDING",
            "H-3_HUMAN_PENTEST": "PENDING",
            "H-4_LEGAL_DPDP_GRIEVANCE": "PENDING",
            "H-7_HINDI_LINGUIST": "PENDING",
            "H-15_IP_TRADEMARK_REDUCETAXPE": "PENDING (check vs reducetax.in)",
            "CMP-22_HOST_TESSERACT_OCR": "PENDING",
        },
        "production_ready": False,
        "verdict": "GATE_CLOSED_DRAFT_ONLY",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Inspect ReduceTaxPe env + 7 external adapter slots (zero secrets printed).")
    ap.add_argument("env_file", nargs="?", type=Path, help="Optional path to /etc/autoca/autoca.env")
    args = ap.parse_args(argv)
    rep = build_report(args.env_file)
    print(json.dumps(rep, indent=2))
    return 0 if rep["env_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
