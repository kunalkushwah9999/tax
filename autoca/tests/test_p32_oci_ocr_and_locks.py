"""Phase 32 unit tests: OCI Vault KMS fail-closed stub, doc_parser page provenance, and CI workflow YAML validation."""
from __future__ import annotations

from pathlib import Path
import secrets
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.doc_parser import extract_text_from_pdf_bytes  # noqa: E402
from autoca.backend.kms_envelope import KmsError, OciVaultKmsAdapterStub  # noqa: E402


class Phase32HardeningTests(unittest.TestCase):
    def test_01_oci_vault_kms_stub_fails_closed(self) -> None:
        stub = OciVaultKmsAdapterStub()
        desc = stub.describe()
        self.assertEqual(desc["provider"], "OCI_VAULT_KMS_STUB")
        self.assertFalse(desc["cloud_kms_configured"])
        self.assertEqual(desc["status"], "NOT_CONFIGURED")
        with self.assertRaises(KmsError):
            stub.wrap_dek(secrets.token_bytes(32), "ten_demo")
        with self.assertRaises(KmsError):
            stub.unwrap_dek("KMS1:1:AAAA", "ten_demo")

    def test_02_doc_parser_reports_ocr_unavailable_and_page_provenance(self) -> None:
        # Minimal valid PDF with no text layer -> OCR_REQUIRED_SCANNED_PDF + explicit engine availability bool
        empty_pdf = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
        res = extract_text_from_pdf_bytes(empty_pdf)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "OCR_REQUIRED_SCANNED_PDF")
        self.assertIsInstance(res["ocr_engine_available"], bool)

        # Digital PDF containing stream text -> ok + page_count + pages_provenance
        text_pdf = (
            b"%PDF-1.4\n1 0 obj << /Length 48 >> stream\n"
            b"BT /F1 12 Tf (Gross Salary 1800000.00) Tj ET\n"
            b"endstream endobj\n%%EOF\n"
        )
        ok_res = extract_text_from_pdf_bytes(text_pdf)
        self.assertTrue(ok_res["ok"])
        self.assertGreaterEqual(ok_res["page_count"], 1)
        self.assertEqual(len(ok_res["pages_provenance"]), ok_res["page_count"])

    def test_03_ci_workflow_contains_mysql84_and_container_jobs(self) -> None:
        yml = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("mysql-84-integration:", yml)
        self.assertIn("image: mysql:8.4", yml)
        self.assertIn("container-build-smoke:", yml)
        self.assertIn("docker build -f autoca/deploy/Dockerfile", yml)


if __name__ == "__main__":
    unittest.main()
