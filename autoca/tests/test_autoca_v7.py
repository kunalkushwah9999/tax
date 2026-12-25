"""AutoCA v7 verification: KMS envelope encryption + rotation, Postgres RLS SQL, PDF/CAS parser, ERI pre-flight & CA sign-off workbench."""
from __future__ import annotations

import base64
import http.client
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
AUTOCA_DIR = TESTS_DIR.parent
REPO_ROOT = AUTOCA_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.doc_parser import extract_text_from_pdf_bytes, parse_cas_text, parse_form16_text  # noqa: E402
from autoca.backend.kms_envelope import AwsKmsAdapterStub, KmsError, LocalEnvKekProvider  # noqa: E402
from autoca.backend.presets import PRESETS  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402


def _make_minimal_pdf(text_line: str) -> bytes:
    """Create a minimal valid uncompressed PDF-1.4 with selectable text."""
    esc = text_line.replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 50 700 Td ({esc}) Tj ET\n".encode("latin-1")
    body = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
        + f"4 0 obj << /Length {len(stream)} >>\nstream\n".encode("ascii")
        + stream
        + b"endstream\nendobj\n"
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n"
        b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n0\n%%EOF\n"
    )
    return body


class AutoCAv7Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=1000)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        hdrs = {"Content-Type": "application/json", "Content-Length": str(len(raw))} if body is not None else {}
        conn.request(method, path, body=raw if body is not None else None, headers=hdrs)
        r = conn.getresponse()
        data = json.loads(r.read().decode("utf-8"))
        conn.close()
        return r.status, data

    def test_kms_envelope_wrapping_tamper_and_zero_downtime_rotation(self) -> None:
        kek1 = secrets.token_bytes(32)
        kek2 = secrets.token_bytes(32)
        kms = LocalEnvKekProvider({1: kek1}, active_version=1)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "kms.db"
            st = AutoCAStoreV3(str(db), pbkdf2_iterations=1000, kms_provider=kms)
            u = st.register("kms@example.invalid", "Test_Kms_Synth!99", "KMS User", "FIRM")
            tid, uid = u["user"]["tenant_id"], u["user"]["id"]
            saved = st.save_return(tid, uid, "Wrapped Draft", {"engine_result": {"period": "FY2025-26", "itr_form": "ITR-1", "comparison": {"cheaper_regime": "NEW"}}, "ca_escalation": {"tier": "AUTO_SOLVED"}, "optimizer": {"total_identified_potential": "0.00"}})
            rid = saved["id"]

            raw_conn = sqlite3.connect(str(db))
            dek_row = raw_conn.execute("SELECT dek_b64 FROM tenant_keys WHERE tenant_id = ?", (tid,)).fetchone()[0]
            raw_conn.close()
            self.assertTrue(dek_row.startswith("KMS1:1:"))

            # Tamper check on wrapped DEK fails HMAC
            with self.assertRaises(KmsError):
                kms.unwrap_dek(dek_row[:-2] + ("AA" if dek_row[-2:] != "AA" else "BB"), tid)

            # Rotate KEK v1 -> v2 (zero-downtime re-wrap of DEK, return row untouched!)
            kms.add_version(2, kek2, activate=True)
            rot = st.rotate_tenant_deks()
            self.assertEqual(rot["active_kek_version"], 2)
            self.assertEqual(rot["rotated_tenants"], 1)

            raw_conn2 = sqlite3.connect(str(db))
            dek_row2 = raw_conn2.execute("SELECT dek_b64 FROM tenant_keys WHERE tenant_id = ?", (tid,)).fetchone()[0]
            raw_conn2.close()
            self.assertTrue(dek_row2.startswith("KMS1:2:"))
            self.assertEqual(st.get_return(tid, rid)["label"], "Wrapped Draft")
            st.close()

        stub = AwsKmsAdapterStub()
        self.assertFalse(stub.describe()["cloud_kms_configured"])
        with self.assertRaises(KmsError):
            stub.wrap_dek(secrets.token_bytes(32), "ten_x")

    def test_postgres_rls_schema_hygiene(self) -> None:
        sql = (AUTOCA_DIR / "deploy" / "postgres_schema.sql").read_text(encoding="utf-8")
        self.assertIn("NUMERIC(20, 2)", sql)
        self.assertIn("FORCE ROW LEVEL SECURITY", sql)
        self.assertIn("prevent_audit_mutation", sql)
        code_sql = "\n".join(ln for ln in sql.splitlines() if not ln.strip().startswith("--")).upper()
        self.assertNotIn("DOUBLE PRECISION", code_sql)
        self.assertNotIn(" FLOAT", code_sql)

    def test_local_pdf_form16_and_cas_parsers(self) -> None:
        pdf_bytes = _make_minimal_pdf("Gross Salary 1800000.00 Total Tax Deducted 145000.00")
        ext = extract_text_from_pdf_bytes(pdf_bytes)
        self.assertTrue(ext["ok"], ext)
        f16 = parse_form16_text(ext["text"])
        self.assertEqual(f16["employer"]["gross_salary"], "1800000.00")
        self.assertEqual(f16["credits"]["tds"], "145000.00")

        # Encrypted PDF & non-PDF detection
        self.assertEqual(extract_text_from_pdf_bytes(b"%PDF-1.4 /Encrypt true")["code"], "PDF_ENCRYPTED_DECRYPT_REQUIRED")
        self.assertEqual(extract_text_from_pdf_bytes(b"not a pdf")["code"], "NOT_A_PDF")
        self.assertEqual(extract_text_from_pdf_bytes(_make_minimal_pdf(""))["code"], "OCR_REQUIRED_SCANNED_PDF")

        # HTTP endpoint with base64 PDF
        st, resp = self._req("POST", "/api/v2/import/document-pdf", {
            "doc_kind": "FORM16",
            "pdf_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        })
        self.assertEqual(st, 200)
        self.assertEqual(resp["imported"]["employer"]["gross_salary"], "1800000.00")

        # CAS text parser
        cas = parse_cas_text("Equity STCG 111A gain 25000.00\nEquity LTCG 112A gain 180000.00\nDividend payout 4500.00\nTDS deducted 450.00\n")
        self.assertEqual(cas["capital_gains"]["stcg_111a"], "25000.00")
        self.assertEqual(cas["capital_gains"]["ltcg_112a"], "180000.00")
        self.assertEqual(cas["other_sources"]["dividends"], "4500.00")
        self.assertEqual(cas["credits"]["tds"], "450.00")

    def test_eri_preflight_validator_and_mock_sandbox(self) -> None:
        st, h = self._req("GET", "/health")
        self.assertEqual(st, 200)
        self.assertTrue(h["service"].startswith("autoca-"))

        # Missing PAN/Aadhaar/IFSC -> blocked
        st, blk = self._req("POST", "/api/v2/eri/preflight", {
            "period": "FY2025-26",
            "return_data": PRESETS["salaried_tech_18l"]["payload"],
            "filing_meta": {},
            "sandbox_submit": True,
        })
        self.assertEqual(st, 200)
        self.assertFalse(blk["preflight"]["preflight_ok_for_sandbox"])
        self.assertFalse(blk["preflight"]["claims"]["filing_ready"])
        self.assertEqual(blk["sandbox_receipt"]["status"], "PREFLIGHT_BLOCKED")

        # Valid synthetic metadata -> accepted in offline sandbox ONLY (official_filing: False!)
        st, ok_r = self._req("POST", "/api/v2/eri/preflight", {
            "period": "FY2025-26",
            "return_data": PRESETS["salaried_tech_18l"]["payload"],
            "filing_meta": {"pan": "ABCDE1234F", "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "123456789012"},
            "sandbox_submit": True,
        })
        self.assertEqual(st, 200)
        self.assertTrue(ok_r["preflight"]["preflight_ok_for_sandbox"])
        self.assertFalse(ok_r["sandbox_receipt"]["official_filing"])
        self.assertEqual(ok_r["sandbox_receipt"]["mode"], "SANDBOX_NOT_OFFICIAL_CBDT")
        self.assertTrue(ok_r["sandbox_receipt"]["ack_ref"].startswith("MOCK-ERI-"))

        # Strict non-sandbox mode rejects synthetic placeholder PAN ABCDE1234F (4th char 'D' invalid entity code!)
        st, strict_blk = self._req("POST", "/api/v2/eri/preflight", {
            "period": "FY2025-26",
            "return_data": PRESETS["salaried_tech_18l"]["payload"],
            "filing_meta": {"pan": "ABCDE1234F", "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "123456789012"},
            "sandbox_submit": False,
        })
        self.assertEqual(st, 200)
        self.assertFalse(strict_blk["preflight"]["preflight_ok_for_sandbox"])
        self.assertTrue(any(b["code"] == "INVALID_PAN" for b in strict_blk["preflight"]["blockers"]))

    def test_ca_signoff_workbench_never_fakes_approval(self) -> None:
        st, res = self._req("GET", "/api/v2/ca/signoff-packet?period=FY2025-26")
        self.assertEqual(st, 200)
        pkt = res["packet"]
        self.assertEqual(pkt["status"], "DRAFT_UNAPPROVED")
        self.assertEqual(pkt["ca_signed_off_count"], 0)
        self.assertFalse(pkt["claims"]["ca_verified"])
        self.assertEqual(pkt["total_cases"], 30)

        first = next(c for c in pkt["cases"] if c["output_sha256"])
        # Matching format & SHA-256 validates structurally, but icai_portal_udin_verified stays False!
        st, val = self._req("POST", "/api/v2/ca/signoff-validate", {
            "ca_membership_no": "123456",
            "udin": "26123456ABCDEF1234",
            "verdict": "PASS",
            "reviewed_output_sha256": first["output_sha256"],
            "expected_output_sha256": first["output_sha256"],
        })
        self.assertEqual(st, 200)
        self.assertTrue(val["validation"]["format_and_hash_valid"])
        self.assertFalse(val["validation"]["icai_portal_udin_verified"])

        # Mismatched hash or UDIN rejected
        st, bad = self._req("POST", "/api/v2/ca/signoff-validate", {
            "ca_membership_no": "123456",
            "udin": "BAD_UDIN",
            "verdict": "PASS",
            "reviewed_output_sha256": "0" * 64,
            "expected_output_sha256": first["output_sha256"],
        })
        self.assertFalse(bad["validation"]["format_and_hash_valid"])

        # Blocker 1 hardening: all-zero membership, self-approval ca_name, and non-scalar payloads rejected
        st, zero_mem = self._req("POST", "/api/v2/ca/signoff-validate", {
            "ca_membership_no": "000000",
            "udin": "26000000ABCDEF1234",
            "verdict": "PASS",
            "reviewed_output_sha256": first["output_sha256"],
            "expected_output_sha256": first["output_sha256"],
        })
        self.assertEqual(st, 200)
        self.assertFalse(zero_mem["validation"]["format_and_hash_valid"])
        self.assertEqual(zero_mem["validation"]["claims"], {"approved": False, "ca_verified": False, "filing_ready": False, "icai_portal_udin_verified": False})

        for bad_name in ("TaxDesk", "AutoCA", "LLM", "AI", "SELF", "SYSTEM", "123456"):
            st, self_res = self._req("POST", "/api/v2/ca/signoff-validate", {
                "ca_name": bad_name,
                "ca_membership_no": "123456",
                "udin": "26123456ABCDEF1234",
                "verdict": "PASS",
                "reviewed_output_sha256": first["output_sha256"],
                "expected_output_sha256": first["output_sha256"],
            })
            self.assertEqual(st, 200)
            self.assertFalse(self_res["validation"]["format_and_hash_valid"], f"Failed to reject ca_name={bad_name!r}")

        st_ns, _ = self._req("POST", "/api/v2/ca/signoff-validate", {"case_id": ["G01"]})
        self.assertEqual(st_ns, 422)


if __name__ == "__main__":
    unittest.main()
