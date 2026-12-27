"""H14-compliant mutation checker for WP A07 contract_version.py."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("CV01_flag_default_on", "contract_version.py", 'os.environ.get("ENGINE_ACCEPT_V1_1", "0")', 'os.environ.get("ENGINE_ACCEPT_V1_1", "1")'),
    ("CV02_skip_v11_gate", "contract_version.py", "if not flag:", "if False:"),
    ("CV03_accept_v10_wrong", "contract_version.py", "return SUPPORTED_BASE_VERSION", 'return "1.1"'),
    ("CV04_accept_unknown", "contract_version.py", 'raise ContractVersionError(\n        "UNSUPPORTED_CONTRACT_VERSION",', 'return "1.0"\n    raise ContractVersionError(\n        "UNSUPPORTED_CONTRACT_VERSION",'),
]
FIRST_FAIL_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.MULTILINE)


def _run(d: Path) -> tuple[bool, str]:
    p = subprocess.run([sys.executable, "-I", "-B", str(d / "test_contract_v11.py"), "-v"], cwd=str(d), capture_output=True, text=True, timeout=20)
    return p.returncode == 0, (p.stderr or "") + "\n" + (p.stdout or "")


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / "engine"
        shutil.copytree(ENGINE_DIR, work)
        ok_b, out_b = _run(work)
        if not ok_b:
            print("BASELINE FAILED:\n" + out_b, file=sys.stderr)
            return 2
        print("BASELINE: PASS")
        cp = work / "contract_version.py"
        orig_c = cp.read_text(encoding="utf-8")
        cp.write_text(orig_c + "\n# noop\n", encoding="utf-8")
        if not _run(work)[0]:
            print("NOOP FAILED", file=sys.stderr)
            return 2
        print("NOOP: SURVIVED (expected)")
        killed = 0
        for mid, rel, tgt, repl in MUTANTS:
            fp = work / rel
            orig = fp.read_text(encoding="utf-8")
            if tgt not in orig:
                print(f"PATCH_ERROR {mid}")
                continue
            fp.write_text(orig.replace(tgt, repl, 1), encoding="utf-8")
            try:
                ok, out = _run(work)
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
