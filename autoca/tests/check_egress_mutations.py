"""H14-compliant mutation checker for WP C17 egress privacy and session hardening (stdlib only)."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

AUTOCA_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = AUTOCA_DIR.parent

MUTANTS: list[tuple[str, str, str, str]] = [
    ("E01_pan_mask_leaks_full", "backend/egress.py", 'return "******" + s[-4:]', "return s"),
    ("E02_token_allowlist_off", "backend/egress.py", "return {k: v for k, v in data.items() if k in allowed}", "return dict(data)"),
    ("E03_scrub_text_pan_off", "backend/egress.py", 'out = RE_PAN.sub(lambda m: mask_pan(m.group(0)) or "[PAN_REDACTED]", out)', "out = out"),
    ("E04_host_prefix_off", "backend/egress.py", 'name = "__Host-ac_sid" if secure else "ac_sid"', 'name = "ac_sid"'),
    ("E05_step_up_check_off", "backend/store_v3.py", 'elif step_up_ms <= 0 or (now_ms - step_up_ms) > STEP_UP_WINDOW_MS:\n            raise AuthError(403, "STEP_UP_REQUIRED", "Recent password confirmation required within 10 minutes")', 'elif False:\n            pass'),
    ("E06_staff_reveal_allow", "backend/store_v3.py", 'if actor_role == "STAFF":\n            raise AuthError(403, "FORBIDDEN", "STAFF role cannot reveal protected personal fields")', 'if False:\n            pass'),
]

FIRST_FAIL_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.MULTILINE)


def _run_egress_tests(work_root: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", str(work_root / "autoca" / "tests" / "test_egress_privacy.py"), "-v"],
        cwd=str(work_root),
        capture_output=True,
        text=True,
        timeout=45,
    )
    out = (proc.stderr or "") + "\n" + (proc.stdout or "")
    return proc.returncode == 0, out


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        base.mkdir()
        for ro_dir in ("taxdesk", "rulepacks", "integration", "contrib", ".github"):
            if (REPO_ROOT / ro_dir).exists():
                (base / ro_dir).symlink_to(REPO_ROOT / ro_dir)
        shutil.copytree(AUTOCA_DIR, base / "autoca")

        # 1. Baseline must pass on unmutated copy
        ok_base, out_base = _run_egress_tests(base)
        if not ok_base:
            print("BASELINE FAILED:\n" + out_base[-1500:], file=sys.stderr)
            return 2
        print("BASELINE: PASS")

        # 2. NOOP control mutant must survive
        eg_path = base / "autoca" / "backend" / "egress.py"
        eg_orig = eg_path.read_text(encoding="utf-8")
        eg_path.write_text(eg_orig + "\n# noop\n", encoding="utf-8")
        ok_noop, _ = _run_egress_tests(base)
        eg_path.write_text(eg_orig, encoding="utf-8")
        if not ok_noop:
            print("NOOP FAILED — harness is broken", file=sys.stderr)
            return 2
        print("NOOP: SURVIVED (expected)")

        # 3. Plant real mutants and record named failing test
        killed = 0
        survived: list[str] = []
        patch_errors: list[str] = []
        for mid, rel, target, repl in MUTANTS:
            fpath = base / "autoca" / rel
            orig = fpath.read_text(encoding="utf-8")
            if target not in orig:
                patch_errors.append(mid)
                print(f"PATCH_ERROR {mid}")
                continue
            fpath.write_text(orig.replace(target, repl, 1), encoding="utf-8")
            try:
                ok, out = _run_egress_tests(base)
                if ok:
                    survived.append(mid)
                    print(f"SURVIVED {mid}")
                else:
                    killed += 1
                    m = FIRST_FAIL_RE.search(out)
                    killer = m.group(1) if m else "exit_nonzero"
                    print(f"KILLED {mid} by {killer}")
            finally:
                fpath.write_text(orig, encoding="utf-8")

        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if (killed == len(MUTANTS) and not survived and not patch_errors) else 1


if __name__ == "__main__":
    raise SystemExit(main())
