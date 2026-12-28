"""Tests for integration/prepush.py and integration/prepush.cmd (pure stdlib + cmd.exe)."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent
REPO_ROOT = INT_DIR.parent
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

import prepush  # noqa: E402

CMD_PATH = INT_DIR / "prepush.cmd"


def _fake_runner_factory(overrides: dict[str, tuple[int, str, str]] | None = None):
    ov = overrides or {}

    def _run(cmd: list[str], cwd: str = "", capture_output: bool = True, text: bool = True, check: bool = False):
        del cwd, capture_output, text, check
        joined = " ".join(cmd)
        if "git status --porcelain" in joined:
            rc, out, err = ov.get("status", (0, "", ""))
            return subprocess.CompletedProcess(cmd, rc, out, err)
        if "git rev-parse HEAD:taxdesk" in joined:
            rc, out, err = ov.get("seal", (0, prepush.EXPECTED_TAXDESK_SEAL + "\n", ""))
            return subprocess.CompletedProcess(cmd, rc, out, err)
        if "git diff --name-only origin/main...HEAD" in joined:
            rc, out, err = ov.get("diff", (0, "integration/prepush.py\nrulepacks/ASSEMBLER_FY2526/reference_model.py\n", ""))
            return subprocess.CompletedProcess(cmd, rc, out, err)
        if "make_manifest.py" in joined:
            rc, out, err = ov.get("manifest", (0, "manifest OK\n", ""))
            return subprocess.CompletedProcess(cmd, rc, out, err)
        if "scan_repo.py" in joined:
            assert "--all" in cmd, f"scan_repo.py must use --all: {cmd}"
            rc, out, err = ov.get("scan", (0, "scan_repo: CLEAN (0 findings)\n", ""))
            return subprocess.CompletedProcess(cmd, rc, out, err)
        if "run_all_tests.py" in joined:
            rc, out, err = ov.get("tests", (0, "SUMMARY: 16/16 suites PASSED; failed=[]\n", ""))
            return subprocess.CompletedProcess(cmd, rc, out, err)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    return _run


class PrepushGateTests(unittest.TestCase):
    """Verify prepush gate logic, boundary classification, failure paths, and cmd.exe runner."""

    def test_namespace_boundaries_accept_dev11_and_reject_others(self) -> None:
        self.assertTrue(prepush.is_dev11_allowed_path("rulepacks/_contracts/RETURN_INPUT_V1/reference_model.py"))
        self.assertTrue(prepush.is_dev11_allowed_path("rulepacks/ASSEMBLER_FY2526/reference_model.py"))
        self.assertTrue(prepush.is_dev11_allowed_path("integration/prepush.py"))
        self.assertTrue(prepush.is_dev11_allowed_path(r"contrib\DEV-11\PROGRESS.md"))

        for forbidden in (
            "taxdesk/golden_cases_v0.json",
            "legacy/x.py",
            "rulepacks/_contracts/ICI_0_1/reference_model.py",
            "integration/contract_tests/test_ici.py",
            "rulepacks/DEDVIA_FY2526/reference_model.py",
            "rulepacks/HPOS_FY2526/reference_model.py",
            "web/src/main.js",
            "ops/loadtest/load_runner.py",
            "docs/privacy/retention.md",
            "qa/verify_delivery.py",
            ".github/workflows/ci.yml",
            "team/ADR-011.md",
            "README.md",
            "../escape.py",
        ):
            self.assertFalse(prepush.is_dev11_allowed_path(forbidden), msg=f"Should reject {forbidden}")

    def test_prepush_passes_and_fails_on_every_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mock_root = Path(td)
            demo_dir = mock_root / "rulepacks" / "DEMO_PACK"
            demo_dir.mkdir(parents=True)
            (demo_dir / "MANIFEST.sha256").write_text("", encoding="utf-8")
            (demo_dir / "make_manifest.py").write_text("pass\n", encoding="utf-8")

            ok_rep = prepush.run_prepush(mock_root, runner=_fake_runner_factory())
            self.assertTrue(ok_rep["overall_ok"], msg=ok_rep)
            self.assertEqual(ok_rep["status"], "PASS")
            self.assertEqual(len(ok_rep["checks"]), 6)

            for bad_key, overrides in (
                ("git_clean", {"status": (0, " M integration/prepush.py\n", "")}),
                ("taxdesk_seal", {"seal": (0, "0" * 40 + "\n", "")}),
                ("dev11_namespace", {"diff": (0, "rulepacks/HPOS_FY2526/reference_model.py\n", "")}),
                ("manifests", {"manifest": (1, "manifest FAIL: 1 problem(s)\n", "")}),
                ("scan_repo", {"scan": (1, "scan_repo: 1 finding(s)\n", "")}),
                ("run_all_tests", {"tests": (1, "SUMMARY: 15/16 suites PASSED; failed=['ops/tests']\n", "")}),
            ):
                rep = prepush.run_prepush(mock_root, runner=_fake_runner_factory(overrides))
                self.assertFalse(rep["overall_ok"], msg=bad_key)
                self.assertEqual(rep["status"], "FAIL", msg=bad_key)
                by_name = {c["check"]: c["ok"] for c in rep["checks"]}
                self.assertFalse(by_name[bad_key], msg=f"{bad_key} should have failed")

    def test_live_manifests_seal_and_namespace_on_repo(self) -> None:
        if not (REPO_ROOT / "rulepacks").is_dir() or not (REPO_ROOT / ".git").exists():
            self.skipTest("Isolated integration copy lacks rulepacks/.git")
        # Run live non-test checks directly against workspace (--allow-dirty so uncommitted tests are accepted)
        ok_m, msg_m = prepush.check_all_manifests(REPO_ROOT)
        self.assertTrue(ok_m, msg=msg_m)
        ok_s, msg_s = prepush.check_taxdesk_seal(REPO_ROOT)
        self.assertTrue(ok_s, msg=msg_s)

    def test_verify_manifest_fallback_blocks_traversal_and_unicode_size(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sub = root / "sub"
            sub.mkdir()
            (root / "secret.txt").write_bytes(b"outside")
            h_sec = hashlib.sha256(b"outside").hexdigest()
            (sub / "MANIFEST.sha256").write_text(f"{h_sec}  ../secret.txt\n", encoding="utf-8")
            ok_trav, _ = prepush.verify_manifest_fallback(sub, root)
            self.assertFalse(ok_trav)

            data_file = sub / "ok.txt"
            data_file.write_bytes(b"12")
            h_ok = hashlib.sha256(b"12").hexdigest()
            (sub / "MANIFEST.sha256").write_text(f"{h_ok} \u0968 sub/ok.txt\n", encoding="utf-8")
            ok_uni, _ = prepush.verify_manifest_fallback(sub, root)
            self.assertFalse(ok_uni)

            (sub / "MANIFEST.sha256").write_text(f"{h_ok} 2 sub/ok.txt\n", encoding="utf-8")
            ok_valid, msg_valid = prepush.verify_manifest_fallback(sub, root)
            self.assertTrue(ok_valid, msg=msg_valid)

    def test_cmd_file_hygiene_and_live_execution_lf_crlf(self) -> None:
        raw = CMD_PATH.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        text = raw.decode("ascii")
        self.assertNotIn("powershell", text.lower())
        self.assertEqual(text.splitlines()[0], "@echo off")
        for idx, ln in enumerate(text.splitlines(), start=1):
            self.assertFalse(ln.endswith("^"), msg=f"line {idx}")
            self.assertEqual(ln, ln.rstrip(" \t"), msg=f"line {idx}")
        self.assertIn("prepush.py", text)

        if os.name != "nt":
            self.skipTest("cmd.exe check runs on Windows")

        with tempfile.TemporaryDirectory() as td:
            for eol_name, eol in (("lf", "\n"), ("crlf", "\r\n")):
                root = Path(td) / eol_name
                (root / "integration").mkdir(parents=True)
                (root / "integration" / "prepush.cmd").write_bytes((eol.join(text.splitlines()) + eol).encode("ascii"))
                (root / "integration" / "prepush.py").write_text(
                    "import sys\nprint('MOCK_PREPUSH_ARGS:', ' '.join(sys.argv[1:]))\nprint('PREPUSH: PASS')\nsys.exit(0)\n",
                    encoding="utf-8",
                )
                env = dict(os.environ)
                env["TAXDESK_PYTHON"] = sys.executable
                proc = subprocess.run(
                    ["cmd.exe", "/d", "/c", str(root / "integration" / "prepush.cmd"), "--allow-dirty"],
                    cwd=str(root),
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=15,
                )
                self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
                self.assertIn("--allow-dirty", proc.stdout)
                self.assertIn("PREPUSH: PASS", proc.stdout)

                (root / "integration" / "prepush.py").write_text(
                    "import sys\nprint('PREPUSH: FAIL')\nsys.exit(1)\n",
                    encoding="utf-8",
                )
                proc_fail = subprocess.run(
                    ["cmd.exe", "/d", "/c", str(root / "integration" / "prepush.cmd")],
                    cwd=str(root),
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=15,
                )
                self.assertEqual(proc_fail.returncode, 1)
                self.assertIn("PREPUSH: FAIL", proc_fail.stdout)


if __name__ == "__main__":
    unittest.main()
