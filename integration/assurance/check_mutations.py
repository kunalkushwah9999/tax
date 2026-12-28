"""H14-compliant mutation checker for integration/assurance (WP A04/A05/A06)."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ASSURANCE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ASSURANCE_DIR.parent.parent

MUTANTS: list[tuple[str, str, str, str]] = [
    ("ASR01_forbidden_import", "calc/common.py", "from typing import Any", "from typing import Any\nimport rulepacks"),
    ("ASR02_round_half_up_off", "calc/common.py", "if rem >= half:", "if rem > half:"),
    ("ASR03_87a_mr_off", "calc/new_regime.py", "if slab_tax > excess:", "if False:"),
    ("ASR04_surcharge_mr_off", "calc/common.py", "if raw_total > max_allowed:", "if False:"),
    ("ASR05_senior_age_edge_off", "calc/common.py", "effective_ref = fy_end + timedelta(days=1)", "effective_ref = fy_end"),
    ("ASR06_belated_h8_leak", "routing.py", 'if highest == "AUTO_CLEARED" and filing.get("return_type") != "BELATED" and req_regime == "BOTH":', 'if highest == "AUTO_CLEARED" and req_regime == "BOTH":'),
    ("ASR07_precedence_broken", "routing.py", "if ROUTE_PRECEDENCE[route] > ROUTE_PRECEDENCE[highest]:", "if True:"),
    ("ASR08_fake_ca_approved", "routing.py", '"ca_approved": False,', '"ca_approved": True,'),
]

FIRST_FAIL_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.MULTILINE)


def _run_tests(work_root: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(work_root / "integration" / "assurance" / "tests"), "-p", "test_*.py", "-v"],
        cwd=str(work_root),
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode == 0, (proc.stderr or "") + "\n" + (proc.stdout or "")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        (base / "integration").mkdir(parents=True)
        for name in ("rulepacks", "taxdesk"):
            (base / name).symlink_to(REPO_ROOT / name)
        for p in (REPO_ROOT / "integration").iterdir():
            if p.name == "assurance":
                continue
            (base / "integration" / p.name).symlink_to(p)
        shutil.copytree(ASSURANCE_DIR, base / "integration" / "assurance")

        ok_base, out_base = _run_tests(base)
        if not ok_base:
            print("BASELINE FAILED:\n" + out_base[-1500:], file=sys.stderr)
            return 2
        print("BASELINE: PASS")

        cp = base / "integration" / "assurance" / "calc" / "common.py"
        orig_c = cp.read_text(encoding="utf-8")
        cp.write_text(orig_c + "\n# noop\n", encoding="utf-8")
        ok_noop, _ = _run_tests(base)
        cp.write_text(orig_c, encoding="utf-8")
        if not ok_noop:
            print("NOOP FAILED — harness broken", file=sys.stderr)
            return 2
        print("NOOP: SURVIVED (expected)")

        killed = 0
        survived: list[str] = []
        patch_errors: list[str] = []
        for mid, rel, target, repl in MUTANTS:
            fp = base / "integration" / "assurance" / rel
            orig = fp.read_text(encoding="utf-8")
            if target not in orig:
                patch_errors.append(mid)
                print(f"PATCH_ERROR {mid}")
                continue
            fp.write_text(orig.replace(target, repl, 1), encoding="utf-8")
            try:
                ok, out = _run_tests(base)
                if ok:
                    survived.append(mid)
                    print(f"SURVIVED {mid}")
                else:
                    killed += 1
                    m = FIRST_FAIL_RE.search(out)
                    print(f"KILLED {mid} by {m.group(1) if m else 'exit_nonzero'}")
            finally:
                fp.write_text(orig, encoding="utf-8")

        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if (killed == len(MUTANTS) and not survived and not patch_errors) else 1


if __name__ == "__main__":
    raise SystemExit(main())
