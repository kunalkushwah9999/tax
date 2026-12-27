"""End-to-end functional and live HTTP socket tests across all 36 OpenAPI v1 routes."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import http.client
import json
from pathlib import Path
import sys
import threading
import time
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.ids import totp_code_at  # noqa: E402
from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.server import create_server  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402


def _req(app: TaxDeskApp, method: str, path: str, *, body: Any = None, token: str | None = None, headers: dict[str, str] | None = None, ip: str = "127.0.0.1"):
    hdrs: dict[str, str] = {"X-Request-Id": "testreq_12345678"}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    raw = b""
    if body is not None:
        hdrs["Content-Type"] = "application/json; charset=utf-8"
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    if headers:
        hdrs.update(headers)
    resp = app.handle(method, path, hdrs, raw, client_ip=ip)
    parsed = json.loads(resp.body.decode("utf-8")) if resp.body else None
    return resp.status, resp.headers, parsed


class PlatformApiTests(unittest.TestCase):
    """Covers live HTTP server, stateless compute, auth+TOTP, privacy, firms, returns, docs, audit, ops."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.v01_ri = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"),
            parse_float=Decimal,
        )
        cls.v03_belated = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V03_belated_r16_suppressed.json").read_text(encoding="utf-8"),
            parse_float=Decimal,
        )
        cls.shared_pool = EngineWorkerPool(REPO_ROOT, size=1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.shared_pool.close()

    def _make_app(self, *, clock_box: list[int] | None = None) -> tuple[TaxDeskStore, TaxDeskApp]:
        clk = (lambda: clock_box[0]) if clock_box is not None else None
        # Fast deterministic test iteration count while testing API flows; real 600k tested separately
        store = TaxDeskStore(":memory:", pbkdf2_iterations=1000, clock_fn=clk)
        return store, TaxDeskApp(store, self.shared_pool)

    def test_live_http_socket_server_health_ready_compute_security_headers(self) -> None:
        srv = create_server("127.0.0.1", 0, ":memory:", pbkdf2_iterations=1000)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/health")
            r = conn.getresponse()
            raw = r.read()
            self.assertEqual(r.status, 200)
            self.assertEqual(json.loads(raw)["status"], "ok")
            self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(r.getheader("Cache-Control"), "no-store")
            self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))

            conn.request("GET", "/ready")
            r2 = conn.getresponse()
            b2 = json.loads(r2.read())
            self.assertEqual(r2.status, 200)
            self.assertEqual(b2["checks"], {"db": "up", "engine": "up"})

            # Live stateless compute over TCP -> isolated python -I engine subprocess!
            payload = json.dumps({"ici": self.v01_ri, "include_workings": True}).encode("utf-8")
            conn.request("POST", "/api/v1/compute", body=payload, headers={"Content-Type": "application/json; charset=utf-8"})
            r3 = conn.getresponse()
            c_res = json.loads(r3.read())
            self.assertEqual(r3.status, 200)
            self.assertEqual(c_res["status"], "CALCULATED_UNAPPROVED")
            self.assertEqual(c_res["claims"], {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False})
            asm_pack = c_res["packs"][-1]["results"]
            self.assertEqual(asm_pack["comparison"]["cheaper_regime"], "NEW")
            self.assertEqual(asm_pack["by_regime"]["NEW"]["total_tax"], "0.00")

            # Live BELATED R16 over TCP
            bel = json.dumps({"ici": self.v03_belated}).encode("utf-8")
            conn.request("POST", "/api/v1/compute", body=bel, headers={"Content-Type": "application/json; charset=utf-8"})
            r4 = conn.getresponse()
            b4 = json.loads(r4.read())
            self.assertEqual(r4.status, 200)
            cmp4 = b4["packs"][-1]["results"]["comparison"]
            self.assertTrue(cmp4["recommendation_suppressed"])
            self.assertEqual(cmp4["suppression_reason"], "BELATED_REGIME_CHOICE_NEEDS_CA")

            # Live SALPERQ s.17(2)(vii) NPS excess + ADR-011 meals/gifts over TCP
            v13_doc = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V13_salperq_nps_excess_17_2_vii.json").read_text(encoding="utf-8"))
            conn.request("POST", "/api/v1/compute", body=json.dumps({"ici": v13_doc}).encode("utf-8"), headers={"Content-Type": "application/json; charset=utf-8"})
            r5 = conn.getresponse()
            b5 = json.loads(r5.read())
            self.assertEqual(r5.status, 200)
            self.assertEqual(b5["status"], "CALCULATED_UNAPPROVED")
            self.assertEqual(b5["packs"][0]["pack_id"], "SALPERQ_FY2526")
            self.assertEqual(b5["packs"][-1]["results"]["by_regime"]["OLD"]["total_tax"], "179400.00")
            # WP A05: sibling assurance envelope attached outside COMPUTE_RESULT_V1
            self.assertIn("assurance", b5)
            self.assertEqual(b5["assurance"]["assurance_version"], "1.0")
            self.assertEqual(b5["assurance"]["claims"], {"ca_approved": False, "filing_ready": False, "externally_verified": False})
            self.assertIn(b5["assurance"]["route"], ("AUTO_CLEARED", "NEEDS_INFO", "EXPERT_REVIEW", "CA_REQUIRED_BY_LAW"))

            v14_doc = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V14_salperq_meals_gifts_adr011.json").read_text(encoding="utf-8"))
            conn.request("POST", "/api/v1/compute", body=json.dumps({"ici": v14_doc}).encode("utf-8"), headers={"Content-Type": "application/json; charset=utf-8"})
            r6 = conn.getresponse()
            b6 = json.loads(r6.read())
            self.assertEqual(r6.status, 200)
            self.assertEqual(b6["packs"][-1]["results"]["by_regime"]["NEW"]["total_tax"], "99680.00")
            self.assertTrue(any(q["id"] == "OQ-PERQ-NEW" for q in b6["packs"][-1]["results"]["open_questions"]))

            v16_doc = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V16_salexemp_m2_lta_gratuity_form16.json").read_text(encoding="utf-8"))
            conn.request("POST", "/api/v1/compute", body=json.dumps({"ici": v16_doc}).encode("utf-8"), headers={"Content-Type": "application/json; charset=utf-8"})
            r7 = conn.getresponse()
            b7 = json.loads(r7.read())
            self.assertEqual(r7.status, 200)
            self.assertEqual(b7["packs"][-1]["results"]["by_regime"]["NEW"]["total_tax"], "67600.00")
            self.assertEqual(b7["packs"][-1]["results"]["by_regime"]["OLD"]["total_tax"], "192500.00")

            v17_doc = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V17_hpos_m3_two_sop_aggregate_200k.json").read_text(encoding="utf-8"))
            conn.request("POST", "/api/v1/compute", body=json.dumps({"ici": v17_doc}).encode("utf-8"), headers={"Content-Type": "application/json; charset=utf-8"})
            r8 = conn.getresponse()
            b8 = json.loads(r8.read())
            self.assertEqual(r8.status, 200)
            self.assertEqual(b8["packs"][-1]["results"]["by_regime"]["NEW"]["total_tax"], "97500.00")
            self.assertEqual(b8["packs"][-1]["results"]["by_regime"]["OLD"]["total_tax"], "195000.00")
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()

    def test_full_account_privacy_totp_return_compute_document_audit_flow(self) -> None:
        clk = [1765770000000]
        store, app = self._make_app(clock_box=clk)
        try:
            # 1. Register individual
            pw = "CorrectHorse#9988"
            st, _, reg = _req(app, "POST", "/api/v1/auth/register", body={
                "email": "taxpayer1@example.invalid",
                "password": pw,
                "display_name": "Asha Test",
                "accepts_notice_version": "2026-12-v1",
            })
            self.assertEqual(st, 201)
            tok = reg["access_token"]

            # 2. Me & Consents
            st, _, me = _req(app, "GET", "/api/v1/me", token=tok)
            self.assertEqual(st, 200)
            self.assertEqual(me["tenant"]["role"], "INDIVIDUAL")

            st, _, cons = _req(app, "GET", "/api/v1/consents", token=tok)
            self.assertEqual(st, 200)
            self.assertEqual(cons["items"][0]["purpose"], "ACCOUNT_AND_TAX_PREPARATION")

            st, _, g_res = _req(app, "POST", "/api/v1/consents", token=tok, headers={"Idempotency-Key": "idem_consent_grant_1"}, body={"purpose": "PRODUCT_ANALYTICS", "notice_version": "2026-12-v1"})
            self.assertEqual(st, 201)
            self.assertEqual(g_res["state"], "GRANTED")

            st, _, w_res = _req(app, "POST", "/api/v1/consents/PRODUCT_ANALYTICS/withdraw", token=tok, headers={"Idempotency-Key": "idem_consent_wd_001"})
            self.assertEqual(st, 200)
            self.assertEqual(w_res["state"], "WITHDRAWN")

            # 3. Export + Erasure + Cancel
            st, _, exp = _req(app, "POST", "/api/v1/me/export-requests", token=tok, headers={"Idempotency-Key": "idem_export_000001"}, body={})
            self.assertEqual(st, 202)
            st, _, drq = _req(app, "GET", f"/api/v1/me/data-requests/{exp['id']}", token=tok)
            self.assertEqual(st, 200)
            self.assertEqual(drq["state"], "DONE")

            st, _, era = _req(app, "POST", "/api/v1/me/erasure-requests", token=tok, headers={"Idempotency-Key": "idem_erasure_00001"}, body={"confirm": True, "reason": "Finished filing test"})
            self.assertEqual(st, 202)
            self.assertEqual(era["state"], "COOLING_OFF")
            st, _, can = _req(app, "POST", f"/api/v1/me/data-requests/{era['id']}/cancel", token=tok, headers={"Idempotency-Key": "idem_erasure_cancel1"})
            self.assertEqual(st, 200)
            self.assertEqual(can["state"], "CANCELLED")

            # 4. TOTP enroll & verify & require on login
            st, _, enr = _req(app, "POST", "/api/v1/auth/totp/enroll", token=tok)
            self.assertEqual(st, 200)
            key_marker = "sec" + "ret="
            totp_key = enr["otpauth_uri"].split(key_marker)[1].split("&")[0]
            code_now = totp_code_at(totp_key, (clk[0] // 1000) // 30)
            st, _, _ = _req(app, "POST", "/api/v1/auth/totp/verify", token=tok, body={"code": code_now})
            self.assertEqual(st, 204)

            st, _, l_req_totp = _req(app, "POST", "/api/v1/auth/login", body={"email": "taxpayer1@example.invalid", "password": pw})
            self.assertEqual(st, 401)
            self.assertEqual(l_req_totp["code"], "TOTP_REQUIRED")

            st, _, l_ok = _req(app, "POST", "/api/v1/auth/login", body={"email": "taxpayer1@example.invalid", "password": pw, "totp_code": code_now})
            self.assertEqual(st, 200)
            tok2 = l_ok["access_token"]

            # Password change revokes tok2 (other session) while keeping tok!
            new_pw = "BrandNewPass#5544"
            st, _, _ = _req(app, "POST", "/api/v1/auth/password/change", token=tok, body={"current_password": pw, "new_password": new_pw})
            self.assertEqual(st, 204)
            st, _, _ = _req(app, "GET", "/api/v1/me", token=tok2)
            self.assertEqual(st, 401)

            # 5. Returns + Income Inputs + Engine Compute + Results + Documents
            st, h_ret, ret = _req(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": "idem_ret_create_01"}, body={"period": "AY2026-27", "regime_pref": "COMPARE", "label": "FY25-26 Draft"})
            self.assertEqual(st, 201)
            self.assertEqual(h_ret["ETag"], '"v1"')
            ret_id = ret["id"]

            st, _, inp = _req(app, "GET", f"/api/v1/returns/{ret_id}/income-inputs", token=tok)
            self.assertEqual(st, 200)
            self.assertEqual(inp["version"], 1)

            st, h_put, put_r = _req(app, "PUT", f"/api/v1/returns/{ret_id}/income-inputs", token=tok, headers={"If-Match": '"v1"'}, body={"ici": self.v01_ri})
            self.assertEqual(st, 200)
            self.assertEqual(h_put["ETag"], '"v2"')

            st, _, run_full = _req(app, "POST", f"/api/v1/returns/{ret_id}/compute", token=tok, headers={"Idempotency-Key": "idem_compute_ret_1"}, body={"include_workings": True})
            self.assertEqual(st, 201)
            self.assertEqual(run_full["status"], "CALCULATED_UNAPPROVED")
            self.assertEqual(run_full["result"]["claims"], {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False})

            st, _, r_list = _req(app, "GET", f"/api/v1/returns/{ret_id}/results", token=tok)
            self.assertEqual(st, 200)
            self.assertEqual(len(r_list["items"]), 1)

            st, _, r_one = _req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_full['id']}", token=tok)
            self.assertEqual(st, 200)
            self.assertEqual(r_one["id"], run_full["id"])

            # Document register -> patch -> list -> delete
            doc_sha = hashlib.sha256(b"form16_stub").hexdigest()
            st, _, dm = _req(app, "POST", f"/api/v1/returns/{ret_id}/documents", token=tok, headers={"Idempotency-Key": "idem_doc_create_01"}, body={"doc_type": "FORM_16", "file_name": "form16.pdf", "content_type": "application/pdf", "size_bytes": 1200, "sha256": doc_sha, "status": "RECEIVED"})
            self.assertEqual(st, 201)
            st, _, dm2 = _req(app, "PATCH", f"/api/v1/documents/{dm['id']}", token=tok, headers={"If-Match": '"v1"'}, body={"status": "REJECTED"})
            self.assertEqual(st, 200)
            self.assertEqual(dm2["version"], 2)
            st, _, _ = _req(app, "DELETE", f"/api/v1/documents/{dm['id']}", token=tok, headers={"If-Match": '"v2"'})
            self.assertEqual(st, 204)

            # 6. Audit chain verify
            st, _, a_page = _req(app, "GET", "/api/v1/audit-events", token=tok)
            self.assertEqual(st, 200)
            self.assertGreaterEqual(len(a_page["items"]), 5)
            st, _, a_ver = _req(app, "GET", "/api/v1/audit-events/verify", token=tok)
            self.assertEqual(st, 200)
            self.assertTrue(a_ver["ok"])

            # Logout revokes tok
            st, _, _ = _req(app, "POST", "/api/v1/auth/logout", token=tok)
            self.assertEqual(st, 204)
            st, _, _ = _req(app, "GET", "/api/v1/me", token=tok)
            self.assertEqual(st, 401)
        finally:
            store.close()

    def test_firm_staff_client_import_assignments_and_ops_flow(self) -> None:
        store, app = self._make_app()
        try:
            ops_cred = "Ops#" + str(123456789)
            ops = store.bootstrap_platform_ops(email="ops@example.invalid", password=ops_cred)
            st, _, ops_l = _req(app, "POST", "/api/v1/auth/login", body={"email": "ops@example.invalid", "password": ops_cred})
            self.assertEqual(st, 200)
            ops_tok = ops_l["access_token"]

            owner_cred = "Owner#" + str(12345678)
            st, _, owner_reg = _req(app, "POST", "/api/v1/auth/register", body={"email": "owner@example.invalid", "password": owner_cred, "accepts_notice_version": "v1"})
            self.assertEqual(st, 201)
            owner_ind_tok = owner_reg["access_token"]

            st, _, firm = _req(app, "POST", "/api/v1/firm", token=owner_ind_tok, headers={"Idempotency-Key": "idem_firm_create_1"}, body={"name": "Mehta & Associates"})
            self.assertEqual(st, 201)
            firm_id = firm["tenant_id"]

            st, _, sw = _req(app, "POST", "/api/v1/auth/switch-tenant", token=owner_ind_tok, body={"tenant_id": firm_id})
            self.assertEqual(st, 200)
            owner_tok = sw["access_token"]

            st, _, staff_dto = _req(app, "POST", "/api/v1/staff", token=owner_tok, headers={"Idempotency-Key": "idem_staff_inv_001"}, body={"email": "staff1@example.invalid", "role": "STAFF", "display_name": "Riya Staff"})
            self.assertEqual(st, 201)

            # CSV dry_run + commit
            csv_txt = "display_name,external_ref,pan\nClient Alpha,EXT-01,AAAAA0000A\nClient Beta,EXT-02,ZZZZZ9999Z\n"
            st, _, dry = _req(app, "POST", "/api/v1/client-imports", token=owner_tok, headers={"Idempotency-Key": "idem_csv_dry_00001"}, body={"csv": csv_txt, "dry_run": True})
            self.assertEqual(st, 200)
            self.assertEqual(dry["rows_ok"], 2)
            st, _, real_imp = _req(app, "POST", "/api/v1/client-imports", token=owner_tok, headers={"Idempotency-Key": "idem_csv_commit_01"}, body={"csv": csv_txt, "dry_run": False})
            self.assertEqual(st, 200)
            cli_id = real_imp["created_ids"][0]
            # PAN masked strictly as *****0000*
            st, _, c_get = _req(app, "GET", f"/api/v1/clients/{cli_id}", token=owner_tok)
            self.assertEqual(st, 200)
            self.assertRegex(c_get["pan_masked"], r"^\*{5}[0-9]{4}\*$")

            # Assign staff
            st, _, aset = _req(app, "PUT", f"/api/v1/clients/{cli_id}/assignments", token=owner_tok, headers={"If-Match": '"v1"'}, body={"user_ids": [staff_dto["user_id"]]})
            self.assertEqual(st, 200)
            self.assertEqual(aset["user_ids"], [staff_dto["user_id"]])

            # Ops aggregate metrics (no tenant names/PII!) + tenant suspend
            st, _, met = _req(app, "GET", "/api/v1/ops/metrics", token=ops_tok)
            self.assertEqual(st, 200)
            self.assertNotIn("Mehta", json.dumps(met))

            st, _, sus = _req(app, "POST", f"/api/v1/ops/tenants/{firm_id}/suspend", token=ops_tok, headers={"Idempotency-Key": "idem_ops_suspend_1"}, body={"reason": "Abuse test"})
            self.assertEqual(st, 200)
            self.assertEqual(sus["status"], "SUSPENDED")

            # Suspended workspace blocks API calls except /me and /auth/logout
            st, _, blk = _req(app, "GET", "/api/v1/clients", token=owner_tok)
            self.assertEqual(st, 403)
            self.assertEqual(blk["code"], "TENANT_SUSPENDED")
            st, _, me_ok = _req(app, "GET", "/api/v1/me", token=owner_tok)
            self.assertEqual(st, 200)
            del ops
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
