"""Tests for Smart Import Camera/Photo Upload (JPG/PNG) & Local OCR Pre-Fill Confirm Gate."""
from __future__ import annotations

import base64
import http.client
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import zlib

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.doc_parser import detect_image_format, extract_text_from_image_bytes, parse_form16_text  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402


def _make_png(width: int = 8, height: int = 8) -> bytes:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_scanlines = (b"\x00" + b"\x10\x20\x30" * width) * height
    idat = zlib.compress(raw_scanlines)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _make_min_jpeg() -> bytes:
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


class TestCameraPhotoImport(unittest.TestCase):
    def test_magic_byte_validation_and_dimension_guard(self) -> None:
        self.assertEqual(detect_image_format(_make_png()), "png")
        self.assertEqual(detect_image_format(_make_min_jpeg()), "jpeg")
        self.assertIsNone(detect_image_format(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"))
        self.assertIsNone(detect_image_format(b"<html>fake jpeg</html>"))
        self.assertIsNone(detect_image_format(b"%PDF-1.7"))

        bad_svg = extract_text_from_image_bytes(b"<svg></svg>")
        self.assertFalse(bad_svg["ok"])
        self.assertEqual(bad_svg["code"], "NOT_A_SUPPORTED_IMAGE")

        # Dimension bomb PNG header rejected without running OCR
        huge_png = _make_png(12000, 12000)[:33] + b"\x00" * 16
        huge_res = extract_text_from_image_bytes(huge_png, enable_ocr=True)
        self.assertFalse(huge_res["ok"])
        self.assertEqual(huge_res["code"], "IMAGE_DIMENSIONS_TOO_LARGE")

        # Dimension bomb JPEG SOF0 header rejected without running OCR
        sof0_payload = struct.pack(">BHHB", 8, 12000, 12000, 3) + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
        huge_jpeg = b"\xff\xd8\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload + b"\xff\xd9"
        huge_j_res = extract_text_from_image_bytes(huge_jpeg, enable_ocr=True)
        self.assertFalse(huge_j_res["ok"])
        self.assertEqual(huge_j_res["code"], "IMAGE_DIMENSIONS_TOO_LARGE")

        # Oversize image rejected
        big = _make_min_jpeg() + b"\x00" * (5_242_881)
        big_res = extract_text_from_image_bytes(big, enable_ocr=True)
        self.assertFalse(big_res["ok"])
        self.assertEqual(big_res["code"], "IMAGE_TOO_LARGE")

    def test_mocked_local_ocr_runner_returns_untrusted_prefill_contract(self) -> None:
        sample_ocr = (
            "FORM NO. 16 - PART B\n"
            "Gross Salary    15,00,000.00\n"
            "Total Tax Deducted    1,10,000.00\n"
        )

        def _fake_runner(_img: bytes, fmt: str) -> dict:
            self.assertEqual(fmt, "png")
            return {
                "ok": True,
                "method": "tesseract_local_ocr",
                "chars": len(sample_ocr),
                "text": sample_ocr,
                "ocr_avg_confidence": 92,
                "low_confidence_count": 0,
                "low_confidence_tokens": [],
            }

        res = extract_text_from_image_bytes(_make_png(), enable_ocr=True, ocr_runner=_fake_runner)
        self.assertTrue(res["ok"])
        self.assertTrue(res["untrusted_ocr_data"])
        self.assertTrue(res["human_confirmation_required"])
        self.assertFalse(res["auto_applied_to_tax_engine"])

    def test_http_endpoint_validation_fallback_and_ocr_prefill(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            srv = create_server(host="127.0.0.1", port=0, db_path=os.path.join(td, "img.db"), pool_size=1, pbkdf2_iterations=1000, secure_cookies=False)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            port = srv.server_address[1]
            try:
                def _post(body: dict) -> tuple[int, dict]:
                    raw = json.dumps(body).encode("utf-8")
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    conn.request("POST", "/api/v2/import/document-image", body=raw, headers={"Content-Type": "application/json", "Content-Length": str(len(raw))})
                    r = conn.getresponse()
                    out = json.loads(r.read().decode("utf-8"))
                    conn.close()
                    return r.status, out

                # Reject fake SVG disguised as PNG data URL
                svg_b64 = "data:image/png;base64," + base64.b64encode(b"<svg><script>alert(1)</script></svg>").decode("ascii")
                st_bad, doc_bad = _post({"doc_kind": "FORM16", "image_base64": svg_b64})
                self.assertEqual(st_bad, 422)
                self.assertEqual(doc_bad["error"], "NOT_A_SUPPORTED_IMAGE")

                # Reject invalid doc_kind
                png_b64 = "data:image/png;base64," + base64.b64encode(_make_png()).decode("ascii")
                st_k, _ = _post({"doc_kind": "INVALID", "image_base64": png_b64})
                self.assertEqual(st_k, 422)

                # When OCR disabled, returns clean HTTP 200 manual_photo_review (never faked values!)
                with patch.dict(os.environ, {"AUTOCA_LOCAL_OCR_ENABLED": "false"}, clear=False):
                    st_off, doc_off = _post({"doc_kind": "FORM16", "image_base64": png_b64})
                    self.assertEqual(st_off, 200)
                    self.assertEqual(doc_off["extract_method"], "manual_photo_review")
                    self.assertIsNone(doc_off["imported"]["employer"]["gross_salary"])
                    self.assertTrue(doc_off["human_confirmation_required"])
                    self.assertFalse(doc_off["auto_applied_to_tax_engine"])

                # When local OCR succeeds, pre-fills Form 16 fields automatically for human confirm
                fake_ext = {
                    "ok": True,
                    "method": "tesseract_local_ocr",
                    "format": "jpeg",
                    "text": "Gross Salary 16,50,000.00\nsection 80C 1,50,000.00\nTotal Tax Deducted 1,40,000.00\n",
                    "ocr_avg_confidence": 94,
                    "low_confidence_count": 0,
                    "low_confidence_tokens": [],
                }
                jpg_b64 = "data:image/jpeg;base64," + base64.b64encode(_make_min_jpeg()).decode("ascii")
                with patch("autoca.backend.server.extract_text_from_image_bytes", return_value=fake_ext):
                    st_ok, doc_ok = _post({"doc_kind": "FORM16", "image_base64": jpg_b64})
                    self.assertEqual(st_ok, 200)
                    self.assertEqual(doc_ok["extract_method"], "tesseract_local_ocr")
                    self.assertEqual(doc_ok["imported"]["employer"]["gross_salary"], "1650000.00")
                    self.assertEqual(doc_ok["imported"]["deductions"]["80C"], "150000.00")
                    self.assertEqual(doc_ok["imported"]["credits"]["tds"], "140000.00")
                    self.assertTrue(doc_ok["human_confirmation_required"])
                    self.assertFalse(doc_ok["auto_applied_to_tax_engine"])
            finally:
                srv.shutdown()
                srv.server_close()
                srv.registry.close()
                srv.store.close()

    def test_frontend_contract_and_bilingual_parity(self) -> None:
        html = (REPO_ROOT / "autoca" / "web" / "index.html").read_text(encoding="utf-8")
        js = (REPO_ROOT / "autoca" / "web" / "src" / "app.js").read_text(encoding="utf-8")
        i18n = (REPO_ROOT / "autoca" / "web" / "src" / "i18n.js").read_text(encoding="utf-8")
        for tok in (
            'id="file-photo"',
            'accept="image/jpeg,image/png"',
            'capture="environment"',
            'id="photo-dropzone"',
            'id="btn-photo-rotate"',
            'id="btn-photo-enhance"',
            'id="photo-low-conf-bar"',
            'id="photo-field-stats"',
            'id="btn-extract-photo"',
            'id="photo-review-gate"',
            'id="photo-preview-img"',
            'id="photo-fields-grid"',
            'id="photo-confirm-chk"',
            'id="btn-photo-confirm-apply"',
            'id="btn-photo-discard"',
        ):
            self.assertIn(tok, html)
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)
        en_blk = i18n.split("en: {", 1)[1].split("  },", 1)[0]
        hi_blk = i18n.split("hi: {", 1)[1].split("  },", 1)[0]
        for k in (
            "photoImportTitle", "photoImportSub", "photoFileLbl", "photoKindLbl",
            "photoExtractBtn", "photoReviewBanner", "photoConfirmLbl", "photoConfirmBtn",
            "photoDiscardBtn", "photoRotateBtn", "photoEnhanceBtn", "photoEnhanceOn",
            "photoBadgeOk", "photoBadgeMiss", "photoBadgeBad", "photoMissingHint",
            "photoInvalidHint", "photoLowConfHead", "pfGrossSalary", "pfBasicDa",
            "pfDed80c", "pfTds", "pfStcg111a", "pfDividends",
        ):
            self.assertIn(f"{k}:", en_blk)
            self.assertIn(f"{k}:", hi_blk)

    def test_salary_slip_aliases_extract_cleanly(self) -> None:
        slip = (
            "MONTHLY SALARY SLIP SUMMARY\n"
            "Gross Earnings    18,00,000.00\n"
            "Basic Salary    9,00,000.00\n"
            "HRA Received    3,60,000.00\n"
            "Prof Tax    2,400.00\n"
            "Employee EPF Contribution    1,08,000.00\n"
            "TDS on Salary    1,72,000.00\n"
        )
        parsed = parse_form16_text(slip)
        self.assertEqual(parsed["employer"]["gross_salary"], "1800000.00")
        self.assertEqual(parsed["employer"]["basic_plus_da"], "900000.00")
        self.assertEqual(parsed["employer"]["hra_received"], "360000.00")
        self.assertEqual(parsed["employer"]["professional_tax"], "2400.00")
        self.assertEqual(parsed["deductions"]["80C"], "108000.00")
        self.assertEqual(parsed["credits"]["tds"], "172000.00")


if __name__ == "__main__":
    unittest.main()
