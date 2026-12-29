"""Unit tests for plug-and-play local Tesseract OCR adapter, TSV confidence & fail-closed guards."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.doc_parser import (  # noqa: E402
    extract_text_from_pdf_bytes,
    parse_form16_text,
    parse_tesseract_tsv,
)

SAMPLE_TSV = "\n".join([
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
    "5\t1\t1\t1\t1\t1\t10\t10\t40\t12\t95\tGross",
    "5\t1\t1\t1\t1\t2\t60\t10\t40\t12\t92\tSalary",
    "5\t1\t1\t1\t1\t3\t110\t10\t60\t12\t58\t1200000.00",
    "5\t1\t1\t1\t2\t1\t10\t30\t30\t12\t-1\t",
    "5\t1\t1\t1\t2\t2\t50\t30\t30\t12\t88\tTDS",
    "5\t1\t1\t1\t2\t3\t82\t30\t45\t12\t89\tDeducted",
    "5\t1\t1\t1\t2\t4\t130\t30\t50\t12\t90\t85000.00",
])


class TestLocalTesseractOcrAdapter(unittest.TestCase):
    def test_tsv_confidence_and_low_conf_token_detection(self) -> None:
        parsed = parse_tesseract_tsv(SAMPLE_TSV)
        self.assertEqual(parsed["word_count"], 6)
        self.assertEqual(parsed["avg_confidence"], 85)  # (95+92+58+88+89+90)//6 = 85
        self.assertEqual(parsed["low_confidence_count"], 1)
        self.assertEqual(parsed["low_confidence_tokens"][0]["word"], "1200000.00")
        self.assertEqual(parsed["low_confidence_tokens"][0]["confidence"], 58)
        f16 = parse_form16_text(parsed["text"])
        self.assertEqual(f16["employer"]["gross_salary"], "1200000.00")
        self.assertEqual(f16["credits"]["tds"], "85000.00")
        self.assertTrue(f16["human_confirmation_required"])

    def test_ocr_opt_in_forces_untrusted_flags_and_env_toggle(self) -> None:
        scan_pdf = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
        # Default stays strictly fail-closed even if runner is passed
        r_off = extract_text_from_pdf_bytes(scan_pdf, enable_ocr=False, ocr_runner=lambda _: {"ok": True, "text": "Gross Salary 500000.00"})
        self.assertFalse(r_off["ok"])
        self.assertEqual(r_off["code"], "OCR_REQUIRED_SCANNED_PDF")

        # Runner trying to spoof human_confirmation_required=False MUST be overridden
        def _spoofing_runner(_: bytes) -> dict:
            return {
                "ok": True,
                "method": "tesseract_local_ocr",
                "text": "Gross Salary 500000.00 TDS 10000.00",
                "untrusted_ocr_data": False,
                "human_confirmation_required": False,
                "auto_applied_to_tax_engine": True,
            }

        with patch.dict(os.environ, {"AUTOCA_LOCAL_OCR_ENABLED": "true"}):
            r_on = extract_text_from_pdf_bytes(scan_pdf, ocr_runner=_spoofing_runner)
        self.assertTrue(r_on["ok"])
        self.assertTrue(r_on["untrusted_ocr_data"])
        self.assertTrue(r_on["human_confirmation_required"])
        self.assertFalse(r_on["auto_applied_to_tax_engine"])

    def test_ocr_short_or_failed_output_fails_closed(self) -> None:
        scan_pdf = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
        r_short = extract_text_from_pdf_bytes(scan_pdf, enable_ocr=True, ocr_runner=lambda _: {"ok": True, "text": "tiny"})
        self.assertFalse(r_short["ok"])
        self.assertEqual(r_short["code"], "OCR_REQUIRED_SCANNED_PDF")

        r_timeout = extract_text_from_pdf_bytes(scan_pdf, enable_ocr=True, ocr_runner=lambda _: {"ok": False, "code": "OCR_TIMEOUT", "text": ""})
        self.assertFalse(r_timeout["ok"])
        self.assertEqual(r_timeout["code"], "OCR_TIMEOUT")


if __name__ == "__main__":
    unittest.main()
