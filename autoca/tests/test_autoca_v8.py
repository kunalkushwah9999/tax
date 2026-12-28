"""AutoCA v8 verification: GSTIN Mod-36, GSTR-1/2B/3B Rule 88A, TDS FA2025, Idempotency, Optimistic Locking, Jobs, Tasks, Search, Concurrency & 2k-Invoice Perf."""
from __future__ import annotations

import concurrent.futures
from decimal import Decimal
import http.client
import json
from pathlib import Path
import sys
import threading
import time
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.gst_engine import (  # noqa: E402
    DEMO_GST_PAYLOAD,
    DEMO_SUPPLIER_GSTIN,
    apply_rule_88a_itc_setoff,
    compute_tds_compliance,
    gstin_check_digit,
    prepare_gstr1,
    reconcile_gstr2b_and_3b,
    validate_gstin,
)
from autoca.backend.jobs_v8 import DurableJobQueue  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402


class AutoCAv8Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=1000)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        raw = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = dict(headers or {})
        if body is not None:
            hdrs["Content-Type"] = "application/json"
            hdrs["Content-Length"] = str(len(raw))
        conn.request(method, path, body=raw, headers=hdrs)
        r = conn.getresponse()
        txt = r.read().decode("utf-8")
        conn.close()
        data = json.loads(txt) if txt.strip() else {}
        return r.status, {k.lower(): v for k, v in r.getheaders()}, data

    def test_gstin_mod36_gstr1_b2cl_and_rule_88a_no_cross_util(self) -> None:
        self.assertTrue(validate_gstin(DEMO_SUPPLIER_GSTIN)["valid"])
        bad = DEMO_SUPPLIER_GSTIN[:-1] + ("0" if DEMO_SUPPLIER_GSTIN[-1] != "0" else "1")
        self.assertFalse(validate_gstin(bad)["valid"])

        g1 = prepare_gstr1(DEMO_SUPPLIER_GSTIN, DEMO_GST_PAYLOAD["outward_invoices"])
        self.assertEqual(g1["b2cl_threshold_inr"], "100000.00")  # Notif 12/2024
        self.assertEqual(g1["tables"]["b2b_count"], 2)
        self.assertEqual(g1["tables"]["b2cl_count"], 1)  # ₹1.1L + 18% inter-state > ₹1L
        self.assertFalse(g1["claims"]["gstn_filed"])

        # Rule 88A invariant: CGST credit MUST NEVER pay SGST liability!
        so = apply_rule_88a_itc_setoff(Decimal("0"), Decimal("0"), Decimal("10000"), Decimal("0"), Decimal("15000"), Decimal("0"))
        self.assertEqual(so["cash_payable"]["sgst"], "10000.00")
        self.assertEqual(so["closing_itc_balance"]["cgst"], "15000.00")

        # Full IGST-first Rule 88A optimality check
        so2 = apply_rule_88a_itc_setoff(Decimal("10000"), Decimal("10000"), Decimal("10000"), Decimal("20000"), Decimal("10000"), Decimal("0"))
        self.assertEqual(so2["cash_payable"]["total"], "0.00")

    def test_gstr2b_recon_and_2000_invoice_perf(self) -> None:
        books = []
        g2b = []
        for i in range(2000):
            sg = f"29ABCDE1234F1Z{gstin_check_digit('29ABCDE1234F1Z')}"
            ino = f"INV-{i:05d}"
            books.append({"supplier_gstin": sg, "invoice_no": ino, "igst": "180.00", "cgst": "0.00", "sgst": "0.00"})
            if i < 1900:
                g2b.append({"supplier_gstin": sg, "invoice_no": ino, "igst": "180.00", "cgst": "0.00", "sgst": "0.00"})
        t0 = time.perf_counter()
        rep = reconcile_gstr2b_and_3b({"output_igst": "500000.00", "output_cgst": "0.00", "output_sgst": "0.00"}, books, g2b)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0  # not money
        self.assertEqual(rep["counts"]["EXACT_MATCH"], 1900)
        self.assertEqual(rep["counts"]["MISSING_IN_2B_HOLD_ITC"], 100)
        self.assertEqual(rep["held_itc_at_risk"], "18000.00")
        self.assertLess(elapsed_ms, 500.0)  # not money

    def test_tds_fa2025_thresholds_206aa_and_234e_cap(self) -> None:
        # 194J raised to ₹50,000 in Finance Act 2025!
        self.assertFalse(compute_tds_compliance("194J_PROF", Decimal("45000.00"))["applicable"])
        j = compute_tds_compliance("194J_PROF", Decimal("100000.00"), months_late_deposit=2, days_late_return_234e=100)
        self.assertEqual(j["tds_payable"], "10000.00")
        self.assertEqual(j["interest_201_1a_late_deposit"], "300.00")
        # s.234E capped at TDS amount (₹10,000 < 100 * ₹200 = ₹20,000)
        self.assertEqual(j["late_fee_234e"], "10000.00")
        # Missing PAN -> 206AA 20%
        nopan = compute_tds_compliance("194H", Decimal("50000.00"), pan_available=False)
        self.assertEqual(nopan["effective_rate_pct"], "20.00")
        self.assertEqual(nopan["tds_payable"], "10000.00")

    def test_idempotency_optimistic_locking_tasks_jobs_and_cross_tenant_isolation(self) -> None:
        _, ha, _ = self._req("POST", "/api/v2/auth/register", {"email": "v8a@example.invalid", "password": "Test_V8A_Synth!12", "display_name": "Firm V8A", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        _, hb, _ = self._req("POST", "/api/v2/auth/register", {"email": "v8b@example.invalid", "password": "Test_V8B_Synth!34", "display_name": "Firm V8B", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        ba = {"Authorization": f"Bearer {ha['x-session-token']}"}
        bb = {"Authorization": f"Bearer {hb['x-session-token']}"}

        # Idempotent client creation under concurrent duplicate replay
        def _create(_: int) -> tuple[int, dict]:
            st, hdr, body = self._req("POST", "/api/v2/clients", {"display_name": "Idem Client", "pan": "ABCDE1234F", "category": "HNI"}, {**ba, "Idempotency-Key": "idem-cli-001"})
            return st, body

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(_create, range(4)))
        ids = {b["client"]["id"] for st, b in results if st == 201}
        self.assertEqual(len(ids), 1)
        cid = next(iter(ids))

        # Optimistic locking: version 1 succeeds -> stale version 1 MUST return 409 Conflict!
        st1, _, u1 = self._req("PATCH", f"/api/v2/clients/{cid}", {"status": "DOCS_PENDING", "expected_version": 1}, ba)
        self.assertEqual(st1, 200)
        self.assertEqual(u1["client"]["version"], 2)
        st2, _, _ = self._req("PATCH", f"/api/v2/clients/{cid}", {"status": "DRAFT_COMPUTED", "expected_version": 1}, ba)
        self.assertEqual(st2, 409)

        # Search + filter + pagination
        self._req("POST", "/api/v2/clients", {"display_name": "Zara Investor", "category": "INVESTOR"}, ba)
        st_l, _, ls = self._req("GET", "/api/v2/clients?q=Idem&status=DOCS_PENDING&limit=10&offset=0", headers=ba)
        self.assertEqual(st_l, 200)
        self.assertEqual(ls["total"], 1)

        # Tasks + cross-tenant block
        st_t, _, tk = self._req("POST", "/api/v2/tasks", {"title": "Collect Form 16", "client_id": cid, "task_type": "DOC_REQUEST", "priority": "HIGH"}, ba)
        self.assertEqual(st_t, 201)
        tid_task = tk["task"]["id"]
        self.assertEqual(self._req("PATCH", f"/api/v2/tasks/{tid_task}", {"status": "DONE"}, bb)[0], 404)
        self.assertEqual(self._req("PATCH", f"/api/v2/tasks/{tid_task}", {"status": "DONE"}, ba)[0], 200)

        # Durable background job queue (enqueue -> runs automatically -> SUCCEEDED!)
        st_j, _, enq = self._req("POST", "/api/v2/firm/bulk-recompute", {}, ba)
        self.assertEqual(st_j, 202)
        jid = enq["job"]["id"]
        for _ in range(20):
            _, _, js = self._req("GET", f"/api/v2/jobs/{jid}", headers=ba)
            if js["job"]["status"] == "SUCCEEDED":
                break
            time.sleep(0.05)  # not money
        self.assertEqual(js["job"]["status"], "SUCCEEDED")
        self.assertEqual(self._req("GET", f"/api/v2/jobs/{jid}", headers=bb)[0], 404)

    def test_job_queue_restart_recovery_and_retry_backoff(self) -> None:
        st = AutoCAStoreV3(":memory:", pbkdf2_iterations=1000)
        calls = {"n": 0}

        def _flaky(_tid: str, _payload: dict) -> dict:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient db blip")
            return {"recovered": True}

        st.jobs.register("FLAKY", _flaky)
        j = st.jobs.enqueue("ten_local_demo", "FLAKY", {}, dedup_key="dk-1", max_attempts=3)
        dup = st.jobs.enqueue("ten_local_demo", "FLAKY", {}, dedup_key="dk-1", max_attempts=3)
        self.assertTrue(dup["deduplicated"])
        self.assertEqual(j["id"], dup["id"])
        st.jobs.process_one()
        self.assertEqual(st.jobs.get("ten_local_demo", j["id"])["status"], "PENDING")
        # Force backoff ready + test restart recovery from RUNNING
        with st._lock:
            st._conn.execute("UPDATE jobs SET status = 'RUNNING' WHERE id = ?", (j["id"],))
            st.jobs._recover_stale_locked()
        st.jobs.process_one()
        self.assertEqual(st.jobs.get("ten_local_demo", j["id"])["status"], "SUCCEEDED")
        st.close()

    def test_red_team_security_regressions(self) -> None:
        from autoca.backend.doc_parser import parse_cas_text
        from autoca.backend.importers import parse_bank_interest_csv

        # C1: DNS rebinding Host guard -> 421
        st_h, _, _ = self._req("GET", "/health", headers={"Host": "evil-rebind.example"})
        self.assertEqual(st_h, 421)

        # H2: Invalid bearer token MUST return 401 (never downgrade to ten_local_demo!)
        st_a, _, _ = self._req("GET", "/api/v2/returns", headers={"Authorization": "Bearer " + "bad_tok"})
        self.assertEqual(st_a, 401)

        # M4: Unicode digit Content-Length MUST return 400 (not crash handler!)
        raw_conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw_conn.putrequest("POST", "/api/v2/compute")
        raw_conn.putheader("Content-Length", "\u00b2")
        raw_conn.endheaders()
        self.assertEqual(raw_conn.getresponse().status, 400)
        raw_conn.close()

        # H3: NaN / Infinity / string-bool rejected -> 422
        self.assertEqual(self._req("POST", "/api/v2/tds/compute", {"section": "194J_PROF", "amount": "NaN"})[0], 422)
        self.assertEqual(self._req("POST", "/api/v2/tds/compute", {"section": "194J_PROF", "amount": "100000.00", "pan_available": "false"})[0], 422)
        self.assertEqual(self._req("POST", "/api/v2/plan/itru", {"additional_tax_payable": "Infinity", "months_after_ay_end": 10})[0], 422)

        # M6: Unknown period -> 422 (no silent fallback)
        self.assertEqual(self._req("POST", "/api/v2/compute", {"period": "FY2099-00", "return_data": {}})[0], 422)

        # M5: Spoofed expected_output_sha256 rejected when case_id provided (server recomputes!)
        fake_sha = "a" * 64
        st_s, _, sv = self._req("POST", "/api/v2/ca/signoff-validate", {
            "case_id": "G01", "period": "FY2025-26", "ca_membership_no": "123456",
            "udin": "26123456ABCDEF1234", "verdict": "PASS",
            "reviewed_output_sha256": fake_sha, "expected_output_sha256": fake_sha,
        })
        self.assertEqual(st_s, 200)
        self.assertFalse(sv["validation"]["format_and_hash_valid"])

        # H7a: GST duplicate purchase_books skipped + head mismatch (IGST vs CGST+SGST) caught!
        sup = f"29ABCDE1234F1Z{gstin_check_digit('29ABCDE1234F1Z')}"
        rep = reconcile_gstr2b_and_3b(
            {"output_igst": "0.00", "output_cgst": "0.00", "output_sgst": "0.00"},
            [
                {"supplier_gstin": sup, "invoice_no": "DUP-1", "igst": "1800.00", "cgst": "0.00", "sgst": "0.00"},
                {"supplier_gstin": sup, "invoice_no": "DUP-1", "igst": "1800.00", "cgst": "0.00", "sgst": "0.00"},
            ],
            [{"supplier_gstin": sup, "invoice_no": "DUP-1", "igst": "0.00", "cgst": "900.00", "sgst": "900.00"}],
        )
        self.assertEqual(rep["counts"]["VALUE_MISMATCH"], 1)
        self.assertEqual(rep["eligible_itc"]["total"], "0.00")
        self.assertEqual(rep["held_itc_at_risk"], "1800.00")

        # H7b: CAS negative loss preserved & bank word boundary avoids MAINTENANCE/INTERNAL false match!
        cas = parse_cas_text("Equity STCG 111A loss -45000.00\n")
        self.assertEqual(cas["capital_gains"]["stcg_111a"], "-45000.00")
        bank = parse_bank_interest_csv("date,description,credit,debit\n2025-07-01,MAINTENANCE REFUND INTERNAL,5000.00,0.00\n2025-07-02,SAVINGS BANK INTEREST,1200.00,0.00\n")
        self.assertEqual(bank["interest_savings"], "1200.00")

        # H4 / C3: Confirm undefined 'p' stray lines removed from app.js & sec-hp summary restored!
        web_dir = REPO_ROOT / "autoca" / "web"
        self.assertIn('id="sec-hp"', (web_dir / "index.html").read_text(encoding="utf-8"))
        app_js = (web_dir / "src" / "app.js").read_text(encoding="utf-8")
        f16_fn = app_js.split("async function runForm16Import()", 1)[1].split("async function runBankImport()", 1)[0]
        self.assertNotIn("p.employers", f16_fn)
        self.assertNotIn("p.brought_forward_losses", f16_fn)


if __name__ == "__main__":
    unittest.main()
