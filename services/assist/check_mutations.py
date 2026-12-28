"""Mutation checks for WP S02 assist layer (H14)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

SVC_DIR = Path(__file__).resolve().parent
REPO_ROOT = SVC_DIR.parent.parent

MUTANTS = [
    ("NOOP", "def is_prompt_injection(", "def is_prompt_injection(", False),
    ("M01_DISABLE_INJECTION_BLOCK", "if is_prompt_injection(question):", "if False:", True),
    ("M02_DISABLE_PAN_REDACT", "s = RE_PAN.sub(\"[REDACTED_PAN]\", text)", "s = text", True),
    ("M03_DISABLE_DEFAULT_OFF", "if not cfg.llm_enabled or not tenant_llm_opt_in or fake_llm is None:", "if fake_llm is None:", True),
    ("M04_DROP_AI_LABEL", "\"label\": \"AI_GENERATED_UNVERIFIED\",", "\"label\": \"VERIFIED\",", True),
]


def main() -> int:
    svc_file = SVC_DIR / "service.py"
    orig = svc_file.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(SVC_DIR / "test_service.py")], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on S02"
        planted = 0
        killed = 0
        for mid, old, new, must_kill in MUTANTS:
            assert old in orig, f"Missing anchor {mid}"
            svc_file.write_text(orig.replace(old, new, 1), encoding="utf-8")
            ok = _run()
            svc_file.write_text(orig, encoding="utf-8")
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
        svc_file.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
