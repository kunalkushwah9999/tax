"""Complete Route x Role x Own/Other/Anon AuthZ matrix and input-type attack tests for AutoCA (DR-013)."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import re
import secrets
import sys
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.gst_engine import DEMO_SUPPLIER_GSTIN  # noqa: E402
from autoca.backend.presets import list_presets  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402

SERVER_PY = REPO_ROOT / "autoca" / "backend" / "server.py"

# Every /api/v2/ path literal in autoca/backend/server.py classified by auth requirement.
DECLARED_API_PATHS: dict[str, str] = {
    "/api/v2/advisor/critical-check": "public_stateless",
    "/api/v2/advisor/demo": "public_stateless",
    "/api/v2/ais/reconcile": "public_stateless",
    "/api/v2/audit/verify": "auth_any",
    "/api/v2/auth/login": "public_auth",
    "/api/v2/auth/logout": "public_auth",
    "/api/v2/auth/me": "public_auth_probe",
    "/api/v2/auth/register": "public_auth",
    "/api/v2/auth/totp/disable": "auth_any",
    "/api/v2/auth/totp/enable": "auth_any",
    "/api/v2/auth/totp/setup": "auth_any",
    "/api/v2/auth/totp/status": "auth_any",
    "/api/v2/ca/signoff-packet": "public_stateless",
    "/api/v2/ca/signoff-validate": "public_stateless",
    "/api/v2/clients": "auth_any",
    "/api/v2/clients/": "auth_owner_delete",
    "/api/v2/clients/bulk-status": "auth_any",
    "/api/v2/compliance/calendar": "public_stateless",
    "/api/v2/complex/demo": "public_stateless",
    "/api/v2/complex/solve": "public_stateless",
    "/api/v2/compute": "public_stateless",
    "/api/v2/compute/verified": "public_stateless",
    "/api/v2/dag/execute": "public_stateless",
    "/api/v2/eri/preflight": "public_stateless",
    "/api/v2/export/itr-draft": "public_stateless",
    "/api/v2/export/preview": "public_stateless",
    "/api/v2/firm/bulk-recompute": "auth_any",
    "/api/v2/firm/dashboard": "auth_any",
    "/api/v2/firm/staff": "auth_owner_only",
    "/api/v2/firm/triage-batch": "auth_any",
    "/api/v2/gst/demo": "public_stateless",
    "/api/v2/gst/dukaan-monthly": "public_stateless",
    "/api/v2/gst/einvoice-validate": "public_stateless",
    "/api/v2/gst/gstr9-draft": "public_stateless",
    "/api/v2/gst/prepare-and-reconcile": "public_stateless",
    "/api/v2/gst/validate-gstin": "public_stateless",
    "/api/v2/import/ais": "public_stateless",
    "/api/v2/import/bank-interest": "public_stateless",
    "/api/v2/import/broker-csv": "public_stateless",
    "/api/v2/import/corporate-actions": "public_stateless",
    "/api/v2/import/demos": "public_stateless",
    "/api/v2/import/document-image": "public_stateless",
    "/api/v2/import/document-pdf": "public_stateless",
    "/api/v2/import/foreign-rsu-ttbr": "public_stateless",
    "/api/v2/import/form16": "public_stateless",
    "/api/v2/jobs/": "auth_any",
    "/api/v2/losses": "tenant_or_demo",
    "/api/v2/losses/": "tenant_or_demo_owner_delete",
    "/api/v2/me/erase": "auth_owner_only",
    "/api/v2/me/export": "auth_owner_only",
    "/api/v2/notice/draft-reply": "public_stateless",
    "/api/v2/notice/triage": "public_stateless",
    "/api/v2/orchestrate/deep-check": "public_stateless",
    "/api/v2/plan/advance-tax": "public_stateless",
    "/api/v2/plan/ctc": "public_stateless",
    "/api/v2/plan/itru": "public_stateless",
    "/api/v2/presets": "public_stateless",
    "/api/v2/auth/password-reset/request": "public_stateless",
    "/api/v2/auth/password-reset/confirm": "public_stateless",
    "/api/v2/auth/email-verify/request": "public_stateless",
    "/api/v2/auth/email-verify/confirm": "public_stateless",
    "/api/v2/returns": "tenant_or_demo",
    "/api/v2/returns/": "tenant_or_demo_owner_delete",
    "/api/v2/reveal": "auth_owner_only",
    "/api/v2/rules/catalog": "public_stateless",
    "/api/v2/stats": "public_stateless",
    "/api/v2/saas/plans": "public_stateless",
    "/api/v2/saas/invoice-preview": "public_stateless",
    "/api/v2/saas/entitlement-check": "public_stateless",
    "/api/v2/saas/metrics": "auth_owner_only",
    "/api/v2/saas/orders": "auth_owner_or_individual",
    "/api/v2/saas/verify-payment": "auth_owner_or_individual",
    "/api/v2/saas/webhook": "hmac_webhook_signed",
    "/api/v2/admin/budget-status": "auth_owner_only",
    "/api/v2/integrations/readiness": "auth_owner_only",
    "/api/v2/tasks": "auth_any",
    "/api/v2/tasks/": "auth_any",
    "/api/v2/tcs/compute": "public_stateless",
    "/api/v2/tds/compute": "public_stateless",
    "/api/v2/tds/fvu-precheck": "public_stateless",
    "/api/v2/tds/draft-statement-text": "public_stateless",
    "/api/v2/tds/quarterly-draft": "public_stateless",
    "/api/v2/verifier/metrics": "public_stateless",
}

PRESETS = {p["id"]: p for p in list_presets()}


class AutoCAAuthZMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict | str, http.client.HTTPResponse]:
        hdrs = dict(headers or {})
        raw = b""
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
            hdrs["Content-Length"] = str(len(raw))
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, body=raw if body is not None else None, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        ctype = resp.getheader("Content-Type") or ""
        if "json" in ctype and data:
            return resp.status, json.loads(data.decode("utf-8")), resp
        return resp.status, data.decode("utf-8", errors="replace"), resp

    def test_01_all_server_routes_registered_in_authz_matrix(self) -> None:
        src = SERVER_PY.read_text(encoding="utf-8")
        found = set(re.findall(r'"(/api/v2/[^"]*)"', src))
        declared = set(DECLARED_API_PATHS.keys())
        self.assertEqual(found - declared, set(), msg=f"Unregistered routes in server.py: {sorted(found - declared)}")
        self.assertEqual(declared - found, set(), msg=f"Stale routes in matrix: {sorted(declared - found)}")

    def test_02_anon_staff_cross_tenant_csrf_and_type_guards(self) -> None:
        # 0. /api/v2/auth/me anonymous probe returns 200 authenticated=false
        st_me, me_obj, _ = self._req("GET", "/api/v2/auth/me")
        self.assertEqual(st_me, 200)
        self.assertFalse(me_obj["authenticated"])
        self.assertIsNone(me_obj["user"])

        # 1. ANON blocked (401) on every protected firm/account endpoint
        for method, path, body in (
            ("GET", "/api/v2/clients", None),
            ("POST", "/api/v2/clients", {"display_name": "Anon"}),
            ("POST", "/api/v2/clients/bulk-status", {"client_ids": [], "status": "INTAKE"}),
            ("PATCH", "/api/v2/clients/cli_nope", {"status": "DOCS_PENDING"}),
            ("DELETE", "/api/v2/clients/cli_nope", None),
            ("GET", "/api/v2/tasks", None),
            ("POST", "/api/v2/tasks", {"title": "Anon task"}),
            ("PATCH", "/api/v2/tasks/tsk_nope", {"status": "DONE"}),
            ("POST", "/api/v2/firm/bulk-recompute", {}),
            ("GET", "/api/v2/jobs/job_nope", None),
            ("GET", "/api/v2/firm/dashboard", None),
            ("POST", "/api/v2/firm/staff", {"email": "s@example.invalid", "password": "Pw#" + secrets.token_hex(6)}),
            ("GET", "/api/v2/audit/verify", None),
            ("GET", "/api/v2/me/export", None),
            ("DELETE", "/api/v2/me/erase", None),
            ("POST", "/api/v2/reveal", {"field_class": "email", "record_id": "me"}),
        ):
            st, _, _ = self._req(method, path, body)
            self.assertEqual(st, 401, msg=f"ANON {method} {path} returned {st}")

        # 2. Provision Firm A (Owner + Staff) and Tenant B (Owner)
        pw_a = "A#" + secrets.token_hex(6)
        pw_s = "S#" + secrets.token_hex(6)
        pw_b = "B#" + secrets.token_hex(6)
        st_a, reg_a, resp_a = self._req("POST", "/api/v2/auth/register", {
            "email": "m_a@example.invalid", "password": pw_a, "display_name": "Firm A",
            "account_kind": "FIRM", "workspace_name": "Firm A LLP",
        }, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st_a, 201)
        self.assertNotIn("access_token", reg_a)
        ba = {"Authorization": f"Bearer {resp_a.getheader('X-Session-Token')}"}
        cookie_a = (resp_a.getheader("Set-Cookie") or "").split(";", 1)[0]

        st_inv, _, _ = self._req("POST", "/api/v2/firm/staff", {
            "email": "m_s@example.invalid", "password": pw_s, "display_name": "Junior",
        }, ba)
        self.assertEqual(st_inv, 201)
        st_sl, log_s, resp_s = self._req("POST", "/api/v2/auth/login", {"email": "m_s@example.invalid", "password": pw_s}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st_sl, 200)
        self.assertNotIn("access_token", log_s)
        bs = {"Authorization": f"Bearer {resp_s.getheader('X-Session-Token')}"}

        st_b, reg_b, resp_b = self._req("POST", "/api/v2/auth/register", {
            "email": "m_b@example.invalid", "password": pw_b, "display_name": "Firm B",
            "account_kind": "FIRM", "workspace_name": "Firm B LLP",
        }, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st_b, 201)
        self.assertNotIn("access_token", reg_b)
        bb = {"Authorization": f"Bearer {resp_b.getheader('X-Session-Token')}"}

        # Seed Firm A client, return, task, and job
        st_c, cli_a, _ = self._req("POST", "/api/v2/clients", {"display_name": "Alpha Client", "category": "SALARIED"}, ba)
        self.assertEqual(st_c, 201)
        cid_a = cli_a["client"]["id"]

        st_r, ret_a, _ = self._req("POST", "/api/v2/returns", {
            "label": "Alpha Return", "client_id": cid_a, "return_data": PRESETS["salaried_tech_18l"]["payload"],
        }, ba)
        self.assertEqual(st_r, 201)
        rid_a = ret_a["saved"]["id"]

        st_t, tsk_a, _ = self._req("POST", "/api/v2/tasks", {"title": "Verify Form 16", "client_id": cid_a}, ba)
        self.assertEqual(st_t, 201)
        tid_a = tsk_a["task"]["id"]

        st_j, job_a, _ = self._req("POST", "/api/v2/firm/bulk-recompute", {}, ba)
        self.assertEqual(st_j, 202)
        jid_a = job_a["job"]["id"]

        # 3. STAFF BFLA checks: destructive deletes, export, erase, staff invite -> 403
        for method, path, body in (
            ("DELETE", f"/api/v2/clients/{cid_a}", None),
            ("DELETE", f"/api/v2/returns/{rid_a}", None),
            ("GET", "/api/v2/me/export", None),
            ("DELETE", "/api/v2/me/erase", None),
            ("POST", "/api/v2/firm/staff", {"email": "s2@example.invalid", "password": "X#" + secrets.token_hex(6)}),
            ("POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid_a, "password": pw_s}),
        ):
            st, _, _ = self._req(method, path, body, bs)
            self.assertEqual(st, 403, msg=f"STAFF {method} {path} returned {st} (expected 403)")

        # 4. Cross-tenant BOLA checks (Tenant B -> Tenant A resources = 404, no existence oracle)
        for method, path, body in (
            ("GET", f"/api/v2/returns/{rid_a}", None),
            ("GET", f"/api/v2/returns/{rid_a}/export?format=json", None),
            ("DELETE", f"/api/v2/returns/{rid_a}", None),
            ("PATCH", f"/api/v2/clients/{cid_a}", {"status": "DOCS_PENDING"}),
            ("DELETE", f"/api/v2/clients/{cid_a}", None),
            ("PATCH", f"/api/v2/tasks/{tid_a}", {"status": "DONE"}),
            ("GET", f"/api/v2/jobs/{jid_a}", None),
            ("POST", "/api/v2/returns", {"label": "Spoof", "client_id": cid_a, "return_data": PRESETS["salaried_tech_18l"]["payload"]}),
            ("POST", "/api/v2/tasks", {"title": "Spoof Task", "client_id": cid_a}),
            ("POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid_a, "password": pw_b}),
        ):
            st, _, _ = self._req(method, path, body, bb)
            self.assertEqual(st, 404, msg=f"Tenant B {method} {path} returned {st} (expected 404)")

        # 5. Cookie CSRF guard on mutation
        st_csrf, _, _ = self._req("POST", "/api/v2/clients", {"display_name": "No CSRF"}, {"Cookie": cookie_a})
        self.assertEqual(st_csrf, 403)

        # 6. Strict type guards (JSON bool, dict/list client_id, Unicode query digits -> 422, never 500)
        for method, path, body, hdrs in (
            ("POST", "/api/v2/returns", {"label": "Bad CID", "client_id": {"x": 1}, "return_data": PRESETS["salaried_tech_18l"]["payload"]}, ba),
            ("POST", "/api/v2/tasks", {"title": "Bad CID", "client_id": [1, 2]}, ba),
            ("PATCH", f"/api/v2/clients/{cid_a}", {"status": "DOCS_PENDING", "expected_version": True}, ba),
            ("POST", "/api/v2/tds/compute", {"section": "194J_PROF", "amount": "50000.00", "months_late_deduct": True}, {}),
            ("POST", "/api/v2/plan/itru", {"additional_tax_payable": "10000.00", "additional_interest": "0.00", "months_after_ay_end": True}, {}),
            ("GET", "/api/v2/clients?limit=%E0%A5%A7%E0%A5%A6", None, ba),
            ("GET", "/api/v2/tasks?offset=%E0%A5%A7", None, ba),
        ):
            st, _, _ = self._req(method, path, body, hdrs)
            self.assertEqual(st, 422, msg=f"Type probe {method} {path} returned {st} (expected 422)")

        # Valid integer expected_version & string client_id still work
        st_ok, _, _ = self._req("PATCH", f"/api/v2/clients/{cid_a}", {"status": "DOCS_PENDING", "expected_version": 1}, ba)
        self.assertEqual(st_ok, 200)

    def test_03_fuzz_non_scalar_fields_never_500(self) -> None:
        pw = "F#" + secrets.token_hex(6)
        st_r, _reg, resp_r = self._req("POST", "/api/v2/auth/register", {
            "email": "p11@example.invalid", "password": pw, "display_name": "P11",
            "account_kind": "FIRM", "workspace_name": "P11 LLP",
        }, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st_r, 201)
        bh = {"Authorization": f"Bearer {resp_r.getheader('X-Session-Token')}"}

        probes = [
            ("POST", "/api/v2/auth/register", {"email": "p11b@example.invalid", "password": pw, "workspace_name": 123}, {}),
            ("POST", "/api/v2/clients", {"display_name": "Bad Pan", "pan": {"x": 1}}, bh),
            ("POST", "/api/v2/clients", {"display_name": "Bad Pan Int", "pan": 12345}, bh),
            ("POST", "/api/v2/clients/bulk-status", {"client_ids": 123, "status": "DOCS_PENDING"}, bh),
            ("POST", "/api/v2/clients/bulk-status", {"client_ids": "cli_1", "status": "DOCS_PENDING"}, bh),
            ("POST", "/api/v2/clients/bulk-status", {"client_ids": [123], "status": "DOCS_PENDING"}, bh),
            ("POST", "/api/v2/firm/bulk-recompute", {"dedup_key": {"a": 1}}, bh),
            ("POST", "/api/v2/gst/prepare-and-reconcile", {"supplier_gstin": DEMO_SUPPLIER_GSTIN, "outward_invoices": [123]}, {}),
        ]
        for method, path, body, hdrs in probes:
            st, resp, _ = self._req(method, path, body, hdrs)
            self.assertEqual(st, 422, msg=f"Probe {method} {path} {body!r} returned {st}: {resp}")

        # Valid empty client_ids list & null pan continue to succeed
        self.assertEqual(self._req("POST", "/api/v2/clients/bulk-status", {"client_ids": [], "status": "DOCS_PENDING"}, bh)[0], 200)
        self.assertEqual(self._req("POST", "/api/v2/clients", {"display_name": "Null Pan", "pan": None}, bh)[0], 201)


if __name__ == "__main__":
    unittest.main()
