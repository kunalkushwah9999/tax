"""Tests for integration/run_taxdesk.cmd (CRLF-safe content, zero PowerShell, cmd.exe execution)."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent
REPO_ROOT = INT_DIR.parent
CMD_PATH = INT_DIR / "run_taxdesk.cmd"


class RunTaxdeskCmdTests(unittest.TestCase):
    """Verify run_taxdesk.cmd safety invariants and real cmd.exe behavior under LF and CRLF."""

    def test_static_crlf_safe_ascii_and_no_powershell(self) -> None:
        self.assertTrue(CMD_PATH.is_file(), msg="missing integration/run_taxdesk.cmd")
        raw = CMD_PATH.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), msg="UTF-8 BOM forbidden in .cmd")
        text = raw.decode("ascii")  # pure 7-bit ASCII avoids Windows codepage mismatch across LF/CRLF
        low = text.lower()

        for bad in ("powershell", "pwsh", "invoke-webrequest", "invoke-restmethod", "get-ciminstance", "wsl ", "bash "):
            self.assertNotIn(bad, low, msg=f"Forbidden shell reference {bad!r} in run_taxdesk.cmd")

        lines = text.splitlines()
        self.assertGreaterEqual(len(lines), 10)
        self.assertEqual(lines[0], "@echo off")
        for idx, ln in enumerate(lines, start=1):
            self.assertFalse(ln.endswith("^"), msg=f"Line {idx} ends with line-continuation '^' (unsafe under LF/CRLF)")
            self.assertEqual(ln, ln.rstrip(" \t"), msg=f"Line {idx} has trailing whitespace")

        self.assertIn("run_all_tests.py", text)
        self.assertIn("server.py", text)
        self.assertIn("http://127.0.0.1:", text)
        self.assertIn(r"\tmp\taxdesk_local.db", text)
        self.assertNotIn(r"\integration\taxdesk_local.db", text)

    def test_cmd_exe_executes_lf_and_crlf_copies_with_test_and_server_url(self) -> None:
        if os.name != "nt":
            self.skipTest("cmd.exe live check runs on Windows")

        cmd_text = CMD_PATH.read_text(encoding="ascii")
        with tempfile.TemporaryDirectory() as td:
            for eol_name, eol_seq in (("lf", "\n"), ("crlf", "\r\n")):
                root = Path(td) / eol_name
                (root / "integration" / "platform").mkdir(parents=True)
                shutil.copy2(CMD_PATH, root / "integration" / "run_taxdesk.cmd")
                # Normalize line endings deliberately for each case
                body = eol_seq.join(cmd_text.splitlines()) + eol_seq
                (root / "integration" / "run_taxdesk.cmd").write_bytes(body.encode("ascii"))

                # Stub run_all_tests.py and server.py so we test cmd.exe script flow in milliseconds
                (root / "integration" / "run_all_tests.py").write_text(
                    "import sys\nprint('MOCK_RUN_ALL_TESTS_OK')\nsys.exit(0)\n",
                    encoding="utf-8",
                )
                (root / "integration" / "platform" / "server.py").write_text(
                    "import sys\nprint('MOCK_SERVER_ARGS:', ' '.join(sys.argv[1:]))\nsys.exit(0)\n",
                    encoding="utf-8",
                )

                env = dict(os.environ)
                env.pop("TAXDESK_DB", None)
                env.pop("TAXDESK_PYTHON", None)
                env["TAXDESK_PYTHON"] = sys.executable
                env["TAXDESK_PORT"] = "8799"
                proc = subprocess.run(
                    ["cmd.exe", "/d", "/c", str(root / "integration" / "run_taxdesk.cmd")],
                    cwd=str(root),
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=15,
                )
                self.assertEqual(proc.returncode, 0, msg=f"{eol_name} stderr={proc.stderr} stdout={proc.stdout}")
                self.assertIn("MOCK_RUN_ALL_TESTS_OK", proc.stdout, msg=eol_name)
                self.assertIn("http://127.0.0.1:8799/", proc.stdout, msg=eol_name)
                self.assertIn("--host 127.0.0.1 --port 8799", proc.stdout, msg=eol_name)
                self.assertTrue((root / "tmp").is_dir(), msg=f"{eol_name} did not create gitignored tmp dir for default db")
                self.assertIn(str(root / "tmp" / "taxdesk_local.db"), proc.stdout, msg=eol_name)

                # Failing tests must abort BEFORE starting server
                (root / "integration" / "run_all_tests.py").write_text(
                    "import sys\nprint('MOCK_TEST_FAIL')\nsys.exit(1)\n",
                    encoding="utf-8",
                )
                proc_fail = subprocess.run(
                    ["cmd.exe", "/d", "/c", str(root / "integration" / "run_taxdesk.cmd")],
                    cwd=str(root),
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=15,
                )
                self.assertNotEqual(proc_fail.returncode, 0, msg=f"{eol_name} failed tests should abort")
                self.assertNotIn("MOCK_SERVER_ARGS:", proc_fail.stdout, msg=f"{eol_name} started server after failed tests")


if __name__ == "__main__":
    unittest.main()
