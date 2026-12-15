"""Unified offline verification runner across all DEV-11 deliverables (Python stdlib only)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent

SUITES = [
    ("integration/tests", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "integration/tests", "-p", "test*.py"]),
    ("contract/RETURN_INPUT_V1", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/_contracts/RETURN_INPUT_V1", "-p", "test*.py"]),
    ("contract/COMPUTE_RESULT_V1", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/_contracts/COMPUTE_RESULT_V1", "-p", "test*.py"]),
    ("contract/ICI_0_1_1", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/_contracts/ICI_0_1_1", "-p", "test*.py"]),
    ("contract/PACK_MANIFEST_V1", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/_contracts/PACK_MANIFEST_V1", "-p", "test*.py"]),
    ("contract/ENGINE_PROTOCOL_V1", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/_contracts/ENGINE_PROTOCOL_V1", "-p", "test*.py"]),
    ("rulepacks/HPOS_FY2526", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/HPOS_FY2526", "-p", "test*.py"]),
    ("rulepacks/SALEXEMP_FY2526", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/SALEXEMP_FY2526", "-p", "test*.py"]),
    ("rulepacks/SETOFF_FY2526", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/SETOFF_FY2526", "-p", "test*.py"]),
    ("rulepacks/LIABILITY_FY2526", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/LIABILITY_FY2526", "-p", "test*.py"]),
    ("rulepacks/ASSEMBLER_FY2526", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/ASSEMBLER_FY2526", "-p", "test*.py"]),
    ("integration/engine", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "integration/engine", "-p", "test*.py"]),
    ("integration/platform", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "integration/platform", "-p", "test*.py"]),
    ("integration/contract_tests", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "integration/contract_tests", "-p", "test*.py"]),
    ("web/tests", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "web/tests", "-p", "test*.py"]),
    ("ops/tests", [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "ops/tests", "-p", "test*.py"]),
]


def main() -> int:
    failed: list[str] = []
    for name, cmd in SUITES:
        print(f"=== RUN {name} ===", flush=True)
        res = subprocess.run(cmd, cwd=str(ROOT), capture_output=False)
        if res.returncode != 0:
            failed.append(name)
    print(f"\nSUMMARY: {len(SUITES) - len(failed)}/{len(SUITES)} suites PASSED; failed={failed}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
