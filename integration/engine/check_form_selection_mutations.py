"""H14-compliant mutation checker for WP A08 form_selection_hook.py."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent

MUTANTS = [
    ("FS01_drop_total_income_from_engine", "form_selection_hook.py", 'if "total_income" not in ctx:', "if False:"),
    ("FS02_draft_only_false", "form_selection_hook.py", '"draft_only": True,', '"draft_only": False,'),
    ("FS03_fake_filing_ready", "form_selection_hook.py", '"filing_ready": False', '"filing_ready": True'),
    ("FS04_use_min_not_max_ti", "form_selection_hook.py", "return max(vals) if vals else None", "return min(vals) if vals else None"),
    ("FS05_hide_order_dependent", "form_selection_hook.py", '"order_dependent": bool(results.get("order_dependent", False)),', '"order_dependent": False,'),
]
FIRST_FAIL_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.MULTILINE)


def _run(root: Path) -> tuple[bool, str]:
    p = subprocess.run([sys.executable, "-I", "-B", str(root / "integration" / "engine" / "test_form_selection_hook.py"), "-v"], cwd=str(root), capture_output=True, text=True, timeout=30)
    return p.returncode == 0, (p.stderr or "") + "\n" + (p.stdout or "")


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "repo"
        (base / "integration").mkdir(parents=True)
        for nm in ("rulepacks", "taxdesk"):
            (base / nm).symlink_to(REPO_ROOT / nm)
        for p in (REPO_ROOT / "integration").iterdir():
            if p.name == "engine":
                continue
            (base / "integration" / p.name).symlink_to(p)
        shutil.copytree(ENGINE_DIR, base / "integration" / "engine")
        ok_b, out_b = _run(base)
        if not ok_b:
            print("BASELINE FAILED:\n" + out_b, file=sys.stderr)
            return 2
        print("BASELINE: PASS")
        cp = base / "integration" / "engine" / "form_selection_hook.py"
        orig_c = cp.read_text(encoding="utf-8")
        cp.write_text(orig_c + "\n# noop\n", encoding="utf-8")
        if not _run(base)[0]:
            print("NOOP FAILED", file=sys.stderr)
            return 2
        print("NOOP: SURVIVED (expected)")
        killed = 0
        for mid, rel, tgt, repl in MUTANTS:
            fp = base / "integration" / "engine" / rel
            orig = fp.read_text(encoding="utf-8")
            if tgt not in orig:
                print(f"PATCH_ERROR {mid}")
                continue
            fp.write_text(orig.replace(tgt, repl, 1), encoding="utf-8")
            try:
                ok, out = _run(base)
                if ok:
                    print(f"SURVIVED {mid}")
                else:
                    killed += 1
                    m = FIRST_FAIL_RE.search(out)
                    print(f"KILLED {mid} by {m.group(1) if m else 'exit_nonzero'}")
            finally:
                fp.write_text(orig, encoding="utf-8")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
