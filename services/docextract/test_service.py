"""Unit tests and 200-doc synthetic benchmark (NOT_REPRESENTATIVE) for WP S01 docextract."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time
import unittest
import zlib

SVC_DIR = Path(__file__).resolve().parent
REPO_ROOT = SVC_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.docextract.service import (  # noqa: E402
    MAX_INPUT_BYTES,
    apply_human_review,
    extract_broker_csv,
    extract_pdf_document,
    extract_structured_json,
)


def _tiny_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf ({text}) Tj ET".encode("latin-1")
    comp = zlib.compress(stream)
    return b"%PDF-1.4\n1 0 obj\n<< /Length " + str(len(comp)).encode() + b" >>\nstream\n" + comp + b"\nendstream\nendobj\n%%EOF\n"


class DocExtractTests(unittest.TestCase):
    def test_structured_json_extract_and_validation_gate(self) -> None:
        raw = json.dumps({"pan": "AAAAA0000A", "tan": "BADTAN", "gross_salary": "1200000.00"}).encode("utf-8")
        out = extract_structured_json(raw)
        self.assertTrue(out["ok"])
        self.assertFalse(out["ocr_enabled"])
        self.assertFalse(out["auto_applied_to_return"])
        self.assertEqual(out["status"], "PENDING_HUMAN_REVIEW")
        self.assertEqual(len(out["review_queue"]), 3)
        by_name = {f["field_name"]: f for f in out["fields"]}
        self.assertEqual(by_name["pan"]["validation_status"], "VALID")
        self.assertEqual(by_name["tan"]["validation_status"], "FAILED_VALIDATION")
        self.assertTrue(by_name["pan"]["source_locator"].startswith("$."))

        reviewed = apply_human_review(out, approved_by="ca_synth", approved_fields=["pan", "tan"])
        self.assertEqual([f["field_name"] for f in reviewed["accepted"]], ["pan"])
        self.assertIn("tan", [f["field_name"] for f in reviewed["still_pending_or_failed"]])

    def test_hostile_inputs_rejected_cleanly(self) -> None:
        self.assertEqual(extract_structured_json(b"[" * 1)["code"], "INVALID_JSON")
        self.assertEqual(extract_structured_json(b"[]")["code"], "UNRECOGNISED_LAYOUT")
        self.assertEqual(extract_structured_json(b'{"pan":"AAAAA0000A","pan":"ZZZZZ9999Z"}')["code"], "DUPLICATE_JSON_KEY")
        self.assertEqual(extract_structured_json(b"x" * (MAX_INPUT_BYTES + 1))["code"], "FILE_TOO_LARGE")
        self.assertEqual(extract_broker_csv(b"a,b\n\x00,1\n")["code"], "HOSTILE_BINARY_CONTENT")
        self.assertEqual(extract_pdf_document(b"NOTPDF")["code"], "NOT_A_PDF")

    def test_csv_formula_injection_flagged_for_review(self) -> None:
        for payload in (b"symbol,qty\n=cmd|' /C calc'!A0,10\n", b"symbol,qty\n =SUM(1,2),10\n", b"symbol,qty\n\t@cmd,10\n"):
            out = extract_broker_csv(payload)
            self.assertTrue(out["ok"])
            self.assertEqual(out["fields"][0]["validation_status"], "FAILED_VALIDATION")

    def test_pdf_text_pattern_and_200_doc_timing_not_representative(self) -> None:
        pdf = _tiny_pdf("PAN AAAAA0000A FY 2025-26 Gross Salary 12,00,000.00 Total TDS 50,000.00")
        out = extract_pdf_document(pdf)
        self.assertTrue(out["ok"])
        self.assertFalse(out["ocr_enabled"])
        self.assertFalse(out["auto_applied_to_return"])
        self.assertGreaterEqual(len(out["fields"]), 1)
        self.assertTrue(all(f["confidence"] == "PATTERN" for f in out["fields"]))

        t0 = time.monotonic()
        for i in range(200):
            extract_structured_json(json.dumps({"pan": "AAAAA0000A", "idx": i}).encode("utf-8"))
        ms = (time.monotonic() - t0) * 1000
        self.assertLess(ms, 5000.0)  # not money


if __name__ == "__main__":
    unittest.main()
