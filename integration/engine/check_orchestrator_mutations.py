"""Mutation checks for integration/engine/autoca_orchestrator.py (H14)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

ENG_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENG_DIR.parent.parent
TARGET = ENG_DIR / "autoca_orchestrator.py"

MUTANTS = [
    ("NOOP", "def _d(raw: Any)", "def _d(raw: Any)", False),
    ("M01_DROP_BELATED_GUARD", "is_belated = (filing_type == \"BELATED\")", "is_belated = False", True),
    ("M02_DROP_PERIOD_BLOCK", "if not period_ok:", "if False:", True),
    ("M03_DROP_44AB_ESCALATION", "if bp[\"results\"].get(\"tax_audit_44ab_required\"):", "if False:", True),
    ("M04_DROP_AIS_MISMATCH", "if rc.get(\"status\") == \"CALCULATED_UNAPPROVED\" and int(rc[\"results\"].get(\"mismatch_count\", 0)) > 0:", "if False:", True),
    ("M05_DROP_NOTICE_ESCALATION", "ca_reasons.append(f\"INCOME_TAX_NOTICE_EXPERT_REVIEW:{case['notice_input'].get('section', 'UNKNOWN')}\")", "pass", True),
    ("M06_DROP_F05_DIVIDEND_FLAG", "if _d(case.get(\"dividend_income\")) > ZERO and _d(case.get(\"total_income_est\")) > SURCHARGE_2CR and not case.get(\"explicit_capped_15_income\"):", "if False:", True),
    ("M07_FLIP_CA_CLAIM_TRUE", "\"ca_reviewed\": False,", "\"ca_reviewed\": True,", True),
    ("M08_DROP_ARREARS_BLOCK", "needs_info.append(\"ARREARS_NEEDS_FORM10E_OR_VERIFIED_PY\")", "pass", True),
]


def main() -> int:
    orig = TARGET.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(ENG_DIR / "test_autoca_orchestrator.py")], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on autoca_orchestrator"
        planted = 0
        killed = 0
        for mid, old, new, must_kill in MUTANTS:
            assert old in orig, f"Missing anchor {mid}"
            TARGET.write_text(orig.replace(old, new, 1), encoding="utf-8")
            ok = _run()
            TARGET.write_text(orig, encoding="utf-8")
            if must_kill:
                planted += 1
                if not ok:
                    killed += 1
                    print(f"  KILLED   {mid}")
                else:
                    print(f"  SURVIVED {mid}")
                    return 1
            else:
                if not ok:
                    print(f"  BAD_NOOP {mid}")
                    return 1
                print(f"  NOOP_OK  {mid}")
        print(f"mutants planted: {planted}, killed: {killed}")
        return 0
    finally:
        TARGET.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
