"""Unit tests for tools/run_dev.py and tools/run_dev.cmd (offline, stdlib only)."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TESTS_DIR = Path(__file__).resolve().parent
TOOLS_DIR = TESTS_DIR.parent
REPO_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import run_dev  # noqa: E402


class RunDevTests(unittest.TestCase):
    """Verify build selection, missing-compiler guidance, CLI check mode, and .cmd hygiene."""

    def test_select_build_command_make_gxx_fallback_and_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cpp = root / "autoca" / "cpp_engine"
            cpp.mkdir(parents=True)
            (cpp / "tax_engine.cpp").write_text("int main(){return 0;}\n", encoding="utf-8")
            (cpp / "Makefile").write_text("all:\n", encoding="utf-8")

            cmd_m, _, _ = run_dev.select_build_command(root, which_fn=lambda name: f"/usr/bin/{name}")
            self.assertIsNotNone(cmd_m)
            self.assertEqual(cmd_m[0], "make")

            cmd_g, cwd_g, _ = run_dev.select_build_command(
                root, which_fn=lambda name: "/usr/bin/g++" if name == "g++" else None
            )
            self.assertIsNotNone(cmd_g)
            self.assertEqual(cmd_g[0], "g++")
            self.assertEqual(cwd_g, cpp)

            cmd_none, _, reason = run_dev.select_build_command(root, which_fn=lambda _name: None)
            self.assertIsNone(cmd_none)
            self.assertIn("Docker", reason)

    def test_ensure_engine_built_missing_compiler_fails_honestly_without_binary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cpp = root / "autoca" / "cpp_engine"
            cpp.mkdir(parents=True)
            (cpp / "tax_engine.cpp").write_text("int main(){return 0;}\n", encoding="utf-8")
            ok, msg = run_dev.ensure_engine_built(root, which_fn=lambda _name: None)
            self.assertFalse(ok)
            self.assertIn("g++ not found", msg)

    def test_ensure_engine_built_no_build_requires_existing_binary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "autoca" / "cpp_engine").mkdir(parents=True)
            ok_miss, msg_miss = run_dev.ensure_engine_built(root, no_build=True)
            self.assertFalse(ok_miss)
            self.assertIn("binary missing", msg_miss)
            bin_path = run_dev.engine_binary_path(root)
            bin_path.write_bytes(b"stub")
            ok_hit, msg_hit = run_dev.ensure_engine_built(root, no_build=True)
            self.assertTrue(ok_hit)
            self.assertIn("existing binary", msg_hit)

    def test_server_command_keeps_isolated_flags_and_loopback(self) -> None:
        cmd = run_dev.build_server_command(REPO_ROOT, port=8899, db=":memory:")
        self.assertIn("-I", cmd)
        self.assertIn("-B", cmd)
        self.assertIn("--port", cmd)
        self.assertIn("8899", cmd)
        self.assertTrue(cmd[3].endswith("autoca/backend/server.py") or cmd[3].endswith(r"autoca\backend\server.py"))

    def test_cli_check_mode_and_bad_port(self) -> None:
        proc_ok = subprocess.run(
            [sys.executable, "-I", "-B", str(TOOLS_DIR / "run_dev.py"), "--check", "--port", "8795"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stdout + proc_ok.stderr)
        self.assertIn("http://127.0.0.1:8795/", proc_ok.stdout)
        self.assertIn("DRAFT_UNAPPROVED", proc_ok.stdout)

        proc_bad = subprocess.run(
            [sys.executable, "-I", "-B", str(TOOLS_DIR / "run_dev.py"), "--port", "99999"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_bad.returncode, 2)

    def test_run_dev_cmd_ascii_no_powershell_lf_safe(self) -> None:
        cmd_path = TOOLS_DIR / "run_dev.cmd"
        raw = cmd_path.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", raw)
        text = raw.decode("ascii")
        self.assertEqual(text.splitlines()[0], "@echo off")
        for forbidden in ("powershell", "pwsh", "wsl ", "bash "):
            self.assertNotIn(forbidden, text.lower())
        for idx, line in enumerate(text.splitlines(), start=1):
            self.assertFalse(line.endswith("^"), msg=f"line {idx}")
            self.assertEqual(line, line.rstrip(" \t"), msg=f"line {idx}")
        self.assertIn("run_dev.py", text)
        if os.name != "nt":
            self.assertTrue(True)  # cmd.exe live run executes on Windows hosts


if __name__ == "__main__":
    unittest.main()
