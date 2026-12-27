"""Unit tests for WP C06 upload byte security guard & CSV formula neutralizer."""
from __future__ import annotations

import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

DIR = Path(__file__).resolve().parent
if str(DIR) not in sys.path:
    sys.path.insert(0, str(DIR))

from upload_guard import (  # noqa: E402
    MAX_UPLOAD_BYTES,
    neutralize_csv_cell,
    stage_upload,
)


def _make_zip_bomb() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("huge.txt", b"0" * 25_000_000)
    return buf.getvalue()


class UploadGuardTests(unittest.TestCase):
    def test_valid_pdf_quarantined_with_random_name_and_nosniff(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            qdir = Path(td) / "quarantine"
            out = stage_upload(filename="form16.pdf", data=b"%PDF-1.4\nhello\n", quarantine_dir=qdir)
            self.assertTrue(out["ok"])
            self.assertEqual(out["status"], "QUARANTINE_UNSCANNED")
            self.assertNotIn("form16", out["storage_name"])
            self.assertTrue(out["storage_name"].endswith(".pdf"))
            self.assertEqual(out["download_headers"]["X-Content-Type-Options"], "nosniff")
            self.assertTrue(out["download_headers"]["Content-Disposition"].startswith("attachment;"))

    def test_blocks_traversal_double_ext_svg_polyglot_zipbomb_quota_oversize(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            qdir = Path(td) / "q"
            cases = [
                ("../evil.pdf", b"%PDF-1.4\n", "INVALID_FILENAME"),
                ("doc.pdf.exe", b"%PDF-1.4\n", "DISALLOWED_EXTENSION"),
                ("icon.svg", b"<svg onload=alert(1)>", "DISALLOWED_EXTENSION"),
                ("fake.pdf", b"NOT_A_PDF", "NOT_A_PDF"),
                ("bad.csv", b"<svg><script>alert(1)</script></svg>", "HOSTILE_CSV_CONTENT"),
                ("data.json", b'{"x":"<script>alert(1)</script>"}', "XSS_PAYLOAD_DETECTED"),
                ("bomb.pdf", _make_zip_bomb(), "ZIP_BOMB_OR_POLYGLOT"),
                ("big.pdf", b"%PDF-" + b"x" * MAX_UPLOAD_BYTES, "FILE_TOO_LARGE"),
            ]
            for fname, payload, exp_code in cases:
                res = stage_upload(filename=fname, data=payload, quarantine_dir=qdir)
                self.assertFalse(res["ok"], msg=f"Should reject {fname}")
                self.assertEqual(res["code"], exp_code, msg=f"{fname}: {res}")

            q_res = stage_upload(filename="ok.pdf", data=b"%PDF-1.4\n123", quarantine_dir=qdir, tenant_used_bytes=50, tenant_quota_bytes=55)
            self.assertFalse(q_res["ok"])
            self.assertEqual(q_res["code"], "TENANT_STORAGE_QUOTA_EXCEEDED")

    def test_csv_formula_neutralization(self) -> None:
        for ch in ("=", "+", "-", "@", "\t", "\r"):
            self.assertTrue(neutralize_csv_cell(ch + "CMD").startswith("'"))
        self.assertEqual(neutralize_csv_cell("normal"), "normal")


if __name__ == "__main__":
    unittest.main()
