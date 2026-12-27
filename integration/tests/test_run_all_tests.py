"""Unit tests for integration/run_all_tests.py (discovery, skip honesty, non-zero exit, services)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent
REPO_ROOT = INT_DIR.parent
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

import run_all_tests  # noqa: E402


class RunAllTestsUnitTests(unittest.TestCase):
    """Verify full dynamic test discovery and honest PASS/FAIL/SKIPPED_NOT_RUN accounting."""

    def test_repo_has_no_uncovered_test_dirs(self) -> None:
        if not (REPO_ROOT / "rulepacks").is_dir():
            self.skipTest("Isolated integration copy lacks full monorepo tree")
        specs = run_all_tests.build_suite_specs(REPO_ROOT)
        uncovered = run_all_tests.find_uncovered_test_dirs(REPO_ROOT, specs)
        self.assertEqual(uncovered, [], msg=f"Uncovered test directories: {uncovered}")
        names = {s.name for s in specs}
        for must_have in (
            "contract/ICI_0_1",
            "rulepacks/SURCHARGE_FY2526",
            "rulepacks/DEDVIA_FY2526",
            "rulepacks/CG_FY2526",
            "qa/tests",
            "team",
            "docs/ca_review",
            "docs/security/tests",
            "ops/loadtest",
            "autoca/tests",
            "autoca/manifest",
            "web/node_tests",
            "web/check_mutations",
            "app/tests",
        ):
            self.assertIn(must_have, names, msg=f"Missing suite {must_have}")
        # Ensure all unittest commands keep isolated -I -B flags
        for spec in specs:
            if spec.kind == "unittest" and spec.cmd:
                self.assertIn("-I", spec.cmd, msg=spec.name)
                self.assertIn("-B", spec.cmd, msg=spec.name)

    def test_uncovered_dir_detection_catches_new_folder(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            extra = root / "new_pkg"
            extra.mkdir()
            (extra / "test_extra.py").write_text("import unittest\n", encoding="utf-8")
            # Pretend suite list omitted new_pkg
            uncovered = run_all_tests.find_uncovered_test_dirs(root, specs=[], known_skipped={})
            self.assertEqual(uncovered, ["new_pkg"])

    def test_nonzero_exit_printing_ok_fails_suite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            spec = run_all_tests.SuiteSpec(
                name="fake/prints_ok_exits_1",
                cmd=[sys.executable, "-I", "-B", "-c", "print('Ran 1 test\\nOK'); raise SystemExit(1)"],
                kind="unittest",
            )
            rc, summary = run_all_tests.run_suites(root, [spec])
            self.assertEqual(rc, 1)
            self.assertEqual(summary["passed"], [])
            self.assertEqual(summary["failed"], ["fake/prints_ok_exits_1"])

    def test_missing_toolchain_is_skipped_not_run_never_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            svc = root / "services" / "demo_rs"
            svc.mkdir(parents=True)
            (svc / "suite.json").write_text(
                json.dumps({"command": ["definitely_missing_tool_xyz"], "requires": ["definitely_missing_tool_xyz"]}),
                encoding="utf-8",
            )
            specs = run_all_tests.build_suite_specs(root)
            rc, summary = run_all_tests.run_suites(root, specs)
            self.assertEqual(rc, 0)
            self.assertEqual(summary["passed"], [])
            self.assertEqual(summary["failed"], [])
            skipped = summary["skipped_not_run"]
            self.assertEqual(len(skipped), 1)
            self.assertEqual(skipped[0]["name"], "services/demo_rs")

    def test_empty_unittest_dir_exiting_zero_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            spec = run_all_tests.SuiteSpec(
                name="fake/zero_tests",
                cmd=[sys.executable, "-I", "-B", "-c", "print('Ran 0 tests in 0.000s\\nOK')"],
                kind="unittest",
            )
            rc, summary = run_all_tests.run_suites(root, [spec])
            self.assertEqual(rc, 1)
            self.assertEqual(summary["failed"], ["fake/zero_tests"])

    def test_outer_nonzero_unittest_count_beats_earlier_nested_zero_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            spec = run_all_tests.SuiteSpec(
                name="fake/nested_zero_then_real",
                cmd=[
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    "import sys; print('Ran 0 tests in 0.000s'); print('Ran 40 tests in 0.500s', file=sys.stderr)",
                ],
                kind="unittest",
            )
            rc, summary = run_all_tests.run_suites(root, [spec])
            self.assertEqual(rc, 0)
            self.assertEqual(summary["passed"], ["fake/nested_zero_then_real"])

    def test_invalid_service_suite_json_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            svc = root / "services" / "bad_svc"
            svc.mkdir(parents=True)
            (svc / "suite.json").write_text("{not json", encoding="utf-8")
            specs = run_all_tests.build_suite_specs(root)
            rc, summary = run_all_tests.run_suites(root, specs)
            self.assertEqual(rc, 1)
            self.assertEqual(summary["failed"], ["services/bad_svc"])

    def test_service_suite_passes_and_runs_in_service_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            svc = root / "services" / "good_svc"
            svc.mkdir(parents=True)
            (svc / "marker.txt").write_text("ok", encoding="utf-8")
            (svc / "suite.json").write_text(
                json.dumps(
                    {
                        "command": [
                            sys.executable,
                            "-I",
                            "-B",
                            "-c",
                            "from pathlib import Path; assert Path('marker.txt').is_file()",
                        ],
                        "requires": [],
                    }
                ),
                encoding="utf-8",
            )
            specs = run_all_tests.build_suite_specs(root)
            rc, summary = run_all_tests.run_suites(root, specs)
            self.assertEqual(rc, 0)
            self.assertEqual(summary["passed"], ["services/good_svc"])


if __name__ == "__main__":
    unittest.main()
