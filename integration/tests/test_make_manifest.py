"""Tests for integration/make_manifest.py (stdlib unittest only)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

import make_manifest as mm  # noqa: E402


class MakeManifestTests(unittest.TestCase):
    def _write_lf(self, root: Path, rel: str, content: bytes) -> Path:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)
        return p

    def test_write_and_check_roundtrip_and_format(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write_lf(root, "b.txt", b"hello\n")
            self._write_lf(root, "sub/a.json", b"{}\n")
            (root / "__pycache__").mkdir()
            (root / "__pycache__" / "junk.pyc").write_bytes(b"00")
            self._write_lf(root, "temp.pyc", b"01")

            self.assertEqual(mm.main(["--dir", str(root)]), 0)
            manifest = root / "MANIFEST.sha256"
            raw = manifest.read_bytes()
            self.assertNotIn(b"\r\n", raw)
            lines = raw.decode("utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            # Two spaces separator, lexicographical order by path
            h0, p0 = lines[0].split("  ")
            h1, p1 = lines[1].split("  ")
            self.assertEqual([p0, p1], ["b.txt", "sub/a.json"])
            self.assertEqual(h0, hashlib.sha256(b"hello\n").hexdigest())
            self.assertEqual(h1, hashlib.sha256(b"{}\n").hexdigest())
            self.assertNotIn("MANIFEST.sha256", raw.decode("utf-8"))

            self.assertEqual(mm.main(["--dir", str(root), "--check"]), 0)

    def test_detects_single_byte_flip_and_crlf_raw_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write_lf(root, "data.txt", b"line1\n")
            self.assertEqual(mm.main(["--dir", str(root)]), 0)
            # CRLF conversion alters raw SHA-256 even though text looks identical
            self._write_lf(root, "data.txt", b"line1\r\n")
            ok, _, problems = mm.check_manifest(root)
            self.assertFalse(ok)
            self.assertTrue(any("sha256 mismatch: data.txt" in p for p in problems))

    def test_detects_missing_and_unlisted_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write_lf(root, "a.txt", b"1\n")
            self._write_lf(root, "b.txt", b"2\n")
            self.assertEqual(mm.main(["--dir", str(root)]), 0)
            (root / "a.txt").unlink()
            self._write_lf(root, "extra.txt", b"3\n")
            ok, _, problems = mm.check_manifest(root)
            self.assertFalse(ok)
            self.assertTrue(any("missing listed file: a.txt" in p for p in problems))
            self.assertTrue(any("unlisted file: extra.txt" in p for p in problems))

    def test_rejects_malformed_manifest_lines_duplicates_crlf_and_unsorted(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write_lf(root, "a.txt", b"a")
            self._write_lf(root, "b.txt", b"b")
            ha = hashlib.sha256(b"a").hexdigest()
            hb = hashlib.sha256(b"b").hexdigest()

            bad_cases = [
                ("not sorted", f"{hb}  b.txt\n{ha}  a.txt\n".encode()),
                ("duplicate entry", f"{ha}  a.txt\n{ha}  a.txt\n{hb}  b.txt\n".encode()),
                ("two-space separator", f"{ha} a.txt\n{hb}  b.txt\n".encode()),
                ("invalid 64-char lowercase hex digest", f"{ha[:-1]}  a.txt\n{hb}  b.txt\n".encode()),
                ("invalid 64-char lowercase hex digest", f"{ha.upper()}  a.txt\n{hb}  b.txt\n".encode()),
                ("CRLF line endings", f"{ha}  a.txt\r\n{hb}  b.txt\r\n".encode()),
                ("empty line", f"{ha}  a.txt\n\n{hb}  b.txt\n".encode()),
                ("missing trailing LF", f"{ha}  a.txt\n{hb}  b.txt".encode()),
            ]
            for expected_msg, payload in bad_cases:
                (root / "MANIFEST.sha256").write_bytes(payload)
                ok, _, problems = mm.check_manifest(root)
                self.assertFalse(ok, f"{expected_msg} unexpectedly passed")
                self.assertTrue(any(expected_msg in p for p in problems), f"expected {expected_msg!r} in {problems}")

    def test_rejects_unsafe_paths_and_self_listing(self):
        unsafe = [
            "",
            "../escape.txt",
            "a/../b.txt",
            "a/./b.txt",
            "/abs/file.txt",
            "C:/win/file.txt",
            "sub\\win.txt",
            " lead.txt",
            "trail.txt ",
            "bad\x00name.txt",
            "MANIFEST.sha256",
        ]
        for raw in unsafe:
            self.assertIsNotNone(mm.validate_rel_path(raw), f"expected error for {raw!r}")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write_lf(root, "ok.txt", b"1")
            fake_sha = "0" * 64
            (root / "MANIFEST.sha256").write_bytes(f"{fake_sha}  ../evil.txt\n".encode())
            ok, _, problems = mm.check_manifest(root)
            self.assertFalse(ok)
            self.assertTrue(any("not allowed" in p for p in problems))

    def test_empty_dir_and_missing_dir_exit_codes(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(mm.main(["--dir", str(root)]), 0)
                self.assertEqual(mm.main(["--dir", str(root), "--check"]), 0)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(mm.main(["--dir", str(root / "does_not_exist")]), 2)

    def test_json_output_and_missing_manifest_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ok, _, problems = mm.check_manifest(root)
            self.assertFalse(ok)
            self.assertIn("missing MANIFEST.sha256", problems)
            self._write_lf(root, "f.txt", b"ok\n")
            self.assertEqual(mm.main(["--dir", str(root)]), 0)
            import io
            from contextlib import redirect_stdout
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = mm.main(["--dir", str(root), "--check", "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertTrue(parsed["ok"])
            self.assertEqual(parsed["files"], 1)

    def test_refuses_symlinks_mocked_and_real_if_permitted(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write_lf(root, "real.txt", b"x")
            with mock.patch.object(mm, "_is_symlink_path", side_effect=lambda p: p.name == "real.txt"):
                ok, _, errors = mm.write_manifest(root)
                self.assertFalse(ok)
                self.assertTrue(any("symlink" in e for e in errors))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            outside = root / "outside.txt"
            outside.write_bytes(b"secret")
            pack = root / "pack"
            pack.mkdir()
            link = pack / "leak.txt"
            try:
                os.symlink(outside, link)
            except (OSError, NotImplementedError):
                return
            ok, _, errors = mm.write_manifest(pack)
            self.assertFalse(ok)
            self.assertTrue(any("symlink" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
