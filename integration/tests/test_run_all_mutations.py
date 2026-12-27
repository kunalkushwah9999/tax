"""Unit tests for integration/run_all_mutations.py (--list, baseline fail, survivor, formats)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent
REPO_ROOT = INT_DIR.parent
RUNNER = INT_DIR / "run_all_mutations.py"
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

import run_all_mutations  # noqa: E402


class RunAllMutationsUnitTests(unittest.TestCase):
    """Verify mutation discovery, strict output parsing, baseline-fail, and survivor exits."""

    def test_repo_list_matches_all_check_mutations_scripts(self) -> None:
        if not (REPO_ROOT / ".git").exists():
            self.skipTest("Isolated integration copy lacks .git")
        listed_proc = subprocess.run(
            [sys.executable, "-I", "-B", str(RUNNER), "--list"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(listed_proc.returncode, 0, msg=listed_proc.stderr)
        listed = [ln.strip() for ln in listed_proc.stdout.splitlines() if ln.strip()]
        git_proc = subprocess.run(
            ["git", "ls-files"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        expected = sorted(
            ln.strip().replace("\\", "/")
            for ln in git_proc.stdout.splitlines()
            if ln.strip()
            and not ln.startswith(("taxdesk/", "legacy/", "incoming-zips/"))
            and ln.rsplit("/", 1)[-1].startswith("check")
            and "mutations" in ln.rsplit("/", 1)[-1]
            and ln.endswith(".py")
        )
        self.assertEqual(listed, expected)
        self.assertIn("autoca/tests/check_mutations_autoca.py", listed)
        self.assertIn("rulepacks/ASSEMBLER_FY2526/check_mutations.py", listed)

    def test_fake_script_baseline_failure_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "check_mutations.py").write_text(
                "print('BASELINE FAILS - aborting')\nraise SystemExit(0)\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(RUNNER), "--root", str(root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("FAIL", proc.stdout)
            self.assertIn("baseline failed", proc.stdout.lower())

    def test_fake_script_unexplained_survivor_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "check_mutations.py").write_text(
                "print('mutants planted: 5, killed: 4')\nraise SystemExit(0)\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(RUNNER), "--root", str(root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("1 unexplained survivor", proc.stdout)

    def test_fake_script_documented_equivalent_and_clean_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a").mkdir()
            (root / "b").mkdir()
            (root / "a" / "check_mutations.py").write_text(
                "print('mutants planted: 5, killed: 4, documented equivalent: 1')\n",
                encoding="utf-8",
            )
            (root / "b" / "check_mutations.py").write_text(
                "import json\nprint(json.dumps({'planted': 3, 'killed': 3, 'survived': [], 'patch_errors': []}))\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(RUNNER), "--root", str(root), "--jobs", "2"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("2/2 scripts PASSED", proc.stdout)
            self.assertIn("planted=8 killed=7 doc_eq=1 survivors=0", proc.stdout)

    def test_parse_legacy_repo_formats(self) -> None:
        r_pres = run_all_mutations.parse_mutation_output(
            "rulepacks/PRES_FY2526/check_mutations.py",
            "MUTATION REPORT (PRES_FY2526): planted=10, killed=10, survivors=0\n",
            "",
            0,
            120,
        )
        self.assertTrue(r_pres.ok)
        self.assertEqual((r_pres.planted, r_pres.killed, r_pres.survivors), (10, 10, 0))

        r_setoff = run_all_mutations.parse_mutation_output(
            "rulepacks/SETOFF_FY2526/check_mutations.py",
            "MUTATION: planted 12, killed 12, survivors: none\n",
            "",
            0,
            250,
        )
        self.assertTrue(r_setoff.ok)
        self.assertEqual((r_setoff.planted, r_setoff.killed, r_setoff.survivors), (12, 12, 0))

        r_sec = run_all_mutations.parse_mutation_output(
            "docs/security/tests/check_mutations.py",
            "baseline: the unmutated tools pass their tests\nDOCUMENT DEFECTS: planted=4 caught=4 missed_or_invalid=0\nRESULT: ALL CAUGHT\n",
            "",
            0,
            300,
        )
        self.assertTrue(r_sec.ok)
        self.assertEqual((r_sec.planted, r_sec.killed, r_sec.survivors), (4, 4, 0))

        r_unparsed = run_all_mutations.parse_mutation_output(
            "fake/check_mutations.py",
            "everything looks great\n",
            "",
            0,
            50,
        )
        self.assertFalse(r_unparsed.ok)

        r_asm = run_all_mutations.parse_mutation_output(
            "rulepacks/ASSEMBLER_FY2526/check_mutations.py",
            "mutants planted: 42, killed: 41\nEQUIVALENT (documented): M10: unreachable branch\n",
            "",
            0,
            400,
        )
        self.assertTrue(r_asm.ok)
        self.assertEqual((r_asm.planted, r_asm.killed, r_asm.equivalent, r_asm.survivors), (42, 41, 1, 0))

        r_surcharge = run_all_mutations.parse_mutation_output(
            "rulepacks/SURCHARGE_FY2526/check_mutations.py",
            "mutants planted: 12, killed: 10\n",
            "EQUIVALENT MUTANTS (documented in REPORT): ['M02_zero', 'M08_mr']\n",
            0,
            500,
        )
        self.assertTrue(r_surcharge.ok)
        self.assertEqual((r_surcharge.planted, r_surcharge.killed, r_surcharge.equivalent, r_surcharge.survivors), (12, 10, 2, 0))

        r_sec_both = run_all_mutations.parse_mutation_output(
            "docs/security/tests/check_mutations.py",
            (
                "baseline: the unmutated tools pass their tests\n"
                "CODE MUTANTS: planted=10 killed=9 survived=0 survived_equivalent=1 invalid=0 (5 s)\n"
                "DOCUMENT DEFECTS: planted=4 caught=4 missed_or_invalid=0\n"
                "RESULT: ALL CAUGHT\n"
            ),
            "",
            0,
            5000,
        )
        self.assertTrue(r_sec_both.ok)
        self.assertEqual((r_sec_both.planted, r_sec_both.killed, r_sec_both.equivalent, r_sec_both.survivors), (14, 13, 1, 0))


if __name__ == "__main__":
    unittest.main()
