"""Mutation checks for app/db migration runner & parity checker (WP C07, H14)."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

DB_DIR = Path(__file__).resolve().parent

MUTANTS = [
    ("NOOP", "migrate.py", "def _utc_now()", "def _utc_now()", False),
    ("M01_DROP_NEWER_DB_CHECK", "migrate.py", "if db_max > max_code:", "if False:", True),
    ("M02_DROP_CHECKSUM_CHECK", "migrate.py", "if ver in mig_map and mig_map[ver].checksum != row[\"checksum_sha256\"]:", "if False:", True),
    ("M03_DROP_BEGIN_TXN", "migrate.py", "conn.execute(\"BEGIN IMMEDIATE\")", "pass", True),
    ("M04_SKIP_BACKUP", "migrate.py", "if pending and existed:", "if False:", True),
    ("M05_PARITY_IGNORE_NULL", "check_schema_parity.py", "if st.columns[c] != mt.columns[c]", "if False", True),
    ("M06_PARITY_ALWAYS_TRUE", "check_schema_parity.py", "\"parity_exact\": not (only_sqlite or only_mysql or column_diffs or pk_diffs),", "\"parity_exact\": True,", True),
]


def _run_tests(work: Path) -> bool:
    env = dict(os.environ)
    env["TAXDESK_REPO_ROOT"] = str(DB_DIR.parent.parent)
    res = subprocess.run(
        [sys.executable, "-I", "-B", "test_migrations_and_parity.py"],
        cwd=str(work),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return res.returncode == 0


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="c07_mut_") as td:
        work = Path(td) / "db"
        shutil.copytree(DB_DIR, work)
        assert _run_tests(work), "BASELINE_FAILED on unmutated app/db"
        planted = 0
        killed = 0
        for mid, fname, old, new, must_kill in MUTANTS:
            fp = work / fname
            orig = fp.read_text(encoding="utf-8")
            assert old in orig, f"Anchor missing for {mid} in {fname}"
            fp.write_text(orig.replace(old, new, 1), encoding="utf-8")
            ok = _run_tests(work)
            fp.write_text(orig, encoding="utf-8")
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


if __name__ == "__main__":
    raise SystemExit(main())
