"""Tests for T5 result export: A4 printable HTML (XSS-safe), JSON export, RBAC, IDOR, and audit."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import socket
import sys
import threading
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.result_export import format_inr_str, render_html_export  # noqa: E402
from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.server import TaxDeskHTTPServer  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402


def _req(app: TaxDeskApp, method: str, path: str, *, token: str | None = None, hdrs: dict[str, str] | None = None, body: object | None = None):
    h: dict[str, str] = {}
    if token:
        h["Authorization"] = f"Bearer {token}"
    raw = b""
    if body is not None:
        h["Content-Type"] = "application/json; charset=utf-8"
        raw = json.dumps(body).encode("utf-8")
    if hdrs:
        h.update(hdrs)
    return app.handle(method, path, h, raw)


class ResultExportTests(unittest.TestCase):
    """Verify A4 printable HTML & diagnostic JSON exports under security, XSS, and schema rules."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pool = EngineWorkerPool(REPO_ROOT, size=1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pool.close()

    def test_html_and_json_export_calculated_blocked_xss_rbac_and_tcpwire(self) -> None:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        app = TaxDeskApp(st, self.pool)
        try:
            cred = "Exp#" + str(12345678)
            r_a = _req(app, "POST", "/api/v1/auth/register", body={"email": "exp_a@example.invalid", "password": cred, "accepts_notice_version": "v1"})
            tok_a = json.loads(r_a.body.decode("utf-8"))["access_token"]
            r_b = _req(app, "POST", "/api/v1/auth/register", body={"email": "exp_b@example.invalid", "password": cred, "accepts_notice_version": "v1"})
            tok_b = json.loads(r_b.body.decode("utf-8"))["access_token"]

            # Create Firm + Client with hostile XSS payload in display_name and real PAN (must appear masked!)
            firm_resp = _req(app, "POST", "/api/v1/firm", token=tok_a, hdrs={"Idempotency-Key": "idem_exp_firm_0001"}, body={"name": "Export Firm"})
            firm_id = json.loads(firm_resp.body.decode("utf-8"))["tenant_id"]
            ftok = json.loads(_req(app, "POST", "/api/v1/auth/switch-tenant", token=tok_a, body={"tenant_id": firm_id}).body.decode("utf-8"))["access_token"]
            staff_dto = json.loads(_req(app, "POST", "/api/v1/staff", token=ftok, hdrs={"Idempotency-Key": "idem_exp_stf_0001"}, body={"email": "st_exp@example.invalid", "role": "STAFF"}).body.decode("utf-8"))
            stok = st.switch_tenant(ctx={"user_id": staff_dto["user_id"]}, target_tenant_id=firm_id, request_id="req_exp_stf_sw", ip="127.0.0.1")["access_token"]

            xss_name = "Riya <script>alert(1)</script> \" onload=\"alert(9)"
            cli_dto = json.loads(_req(app, "POST", "/api/v1/clients", token=ftok, hdrs={"Idempotency-Key": "idem_exp_cli_0001"}, body={"display_name": xss_name, "pan": "ABCDE1234F"}).body.decode("utf-8"))
            xss_label = "FY2526 </style><img src=x onerror=alert(2)>"
            ret_dto = json.loads(_req(app, "POST", "/api/v1/returns", token=ftok, hdrs={"Idempotency-Key": "idem_exp_ret_0001"}, body={"client_id": cli_dto["id"], "period": "AY2026-27", "label": xss_label}).body.decode("utf-8"))
            ret_id = ret_dto["id"]

            # Put V01 valid inputs & compute
            v01 = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"), parse_float=Decimal)
            ici_v01 = json.loads(json.dumps(v01, default=str))
            _req(app, "PUT", f"/api/v1/returns/{ret_id}/income-inputs", token=ftok, hdrs={"If-Match": '"v1"'}, body={"ici": ici_v01})
            run_resp = _req(app, "POST", f"/api/v1/returns/{ret_id}/compute", token=ftok, hdrs={"Idempotency-Key": "idem_exp_cmp_0001"}, body={"include_workings": True})
            self.assertEqual(run_resp.status, 201)
            run_dto = json.loads(run_resp.body.decode("utf-8"))
            run_id = run_dto["id"]

            # 1. Default format=html + explicit format=html
            exp_html = _req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export?format=html", token=ftok)
            self.assertEqual(exp_html.status, 200)
            self.assertEqual(exp_html.headers.get("Content-Type"), "text/html; charset=utf-8")
            self.assertIn("@page { size: A4", exp_html.body.decode("utf-8"))
            html_str = exp_html.body.decode("utf-8")
            self.assertIn("DRAFT_UNAPPROVED", html_str)
            self.assertIn("SNAPSHOT_NOT_EXPECTED_VALUE", html_str)
            self.assertIn("W-0001", html_str)
            self.assertIn("Rs 11,25,000.00", html_str)
            self.assertIn("*****1234*", html_str)
            self.assertNotIn("ABCDE1234F", html_str)
            self.assertNotIn("filing-ready", html_str.lower())
            self.assertNotIn("<script", html_str.lower())
            self.assertNotIn("http://", html_str.lower())
            self.assertNotIn("https://", html_str.lower())
            # Hostile XSS strings escaped strictly
            self.assertNotIn("<img src=x", html_str)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_str)
            self.assertIn("&lt;/style&gt;&lt;img src=x onerror=alert(2)&gt;", html_str)
            self.assertEqual(_req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export", token=ftok).status, 200)

            # 2. format=json check
            exp_json_resp = _req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export?format=json", token=ftok)
            self.assertEqual(exp_json_resp.status, 200)
            self.assertEqual(exp_json_resp.headers.get("Content-Type"), "application/json; charset=utf-8")
            exp_json = json.loads(exp_json_resp.body.decode("utf-8"))
            self.assertEqual(exp_json["snapshot_label"], "SNAPSHOT_NOT_EXPECTED_VALUE")
            self.assertTrue(all(v is False for v in exp_json["claims"].values()))
            self.assertEqual(exp_json["return"]["pan_masked"], "*****1234*")
            self.assertNotIn("ABCDE1234F", json.dumps(exp_json))
            self.assertNotIn("filing-ready", exp_json_resp.body.decode("utf-8").lower())

            # 3. Edge/Error/IDOR/RBAC controls
            self.assertEqual(_req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export").status, 401)
            self.assertEqual(_req(app, "POST", f"/api/v1/returns/{ret_id}/results/{run_id}/export", token=ftok).status, 405)
            self.assertEqual(_req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export?format=pdf", token=ftok).status, 400)
            self.assertEqual(_req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export?format=html&extra=1", token=ftok).status, 400)
            self.assertEqual(_req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export", token=tok_b).status, 404)
            self.assertEqual(_req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_id}/export", token=stok).status, 404)
            self.assertEqual(_req(app, "GET", f"/api/v1/returns/{ret_id}/results/run_INVALID/export", token=ftok).status, 404)

            # 4. SCOPE_BLOCKED rendering test (V07 foreign assets / or agricultural rate block)
            ici_blk = json.loads(json.dumps(ici_v01))
            ici_blk["screening"]["foreign_assets"] = True
            _req(app, "PUT", f"/api/v1/returns/{ret_id}/income-inputs", token=ftok, hdrs={"If-Match": '"v2"'}, body={"ici": ici_blk})
            run_blk = json.loads(_req(app, "POST", f"/api/v1/returns/{ret_id}/compute", token=ftok, hdrs={"Idempotency-Key": "idem_exp_blk_0001"}, body={"include_workings": True}).body.decode("utf-8"))
            self.assertEqual(run_blk["status"], "SCOPE_BLOCKED")
            blk_html = _req(app, "GET", f"/api/v1/returns/{ret_id}/results/{run_blk['id']}/export?format=html", token=ftok).body.decode("utf-8")
            self.assertIn("SCOPE_BLOCKED", blk_html)
            self.assertIn("Scope Blockers", blk_html)

            # 5. Audit event recorded and verified
            evs = json.loads(_req(app, "GET", "/api/v1/audit-events", token=ftok).body.decode("utf-8"))
            actions = [e["action"] for e in evs["items"]]
            self.assertIn("results.export", actions)
            ver = json.loads(_req(app, "GET", "/api/v1/audit-events/verify", token=ftok).body.decode("utf-8"))
            self.assertTrue(ver["ok"])

            # 6. Live TCP HTTP server check
            srv = TaxDeskHTTPServer(("127.0.0.1", 0), app)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                with socket.create_connection(("127.0.0.1", srv.server_address[1]), timeout=5.0) as sk:  # not money
                    sk.sendall(
                        f"GET /api/v1/returns/{ret_id}/results/{run_id}/export?format=html HTTP/1.1\r\n"
                        f"Host: 127.0.0.1\r\nAuthorization: Bearer {ftok}\r\nConnection: close\r\n\r\n".encode("ascii")
                    )
                    raw_tcp = b"".join(iter(lambda: sk.recv(4096), b"")).decode("utf-8")
                self.assertTrue(raw_tcp.startswith("HTTP/1.1 200 "))
                self.assertIn("Content-Type: text/html; charset=utf-8", raw_tcp)
                self.assertIn("<!DOCTYPE html>", raw_tcp)
            finally:
                srv.shutdown()
                srv.server_close()
        finally:
            st.close()

    def test_format_inr_str_and_synthetic_scope_xss_escape(self) -> None:
        self.assertEqual(format_inr_str("1234567.89"), "Rs 12,34,567.89")
        self.assertEqual(format_inr_str("-500.00"), "-Rs 500.00")
        html_out = render_html_export({
            "return": {"id": "ret_1", "period": "AY2026-27", "regime_pref": "COMPARE", "status": "SCOPE_BLOCKED", "label": "<a>bad</a>", "client_id": None},
            "client_display_name": None,
            "pan_masked": None,
            "run": {
                "id": "run_1", "return_id": "ret_1", "status": "SCOPE_BLOCKED", "input_sha256": "0" * 64, "created_at": "2026-12-16T00:00:00Z",
                "pack_manifest": [],
                "result": {
                    "status": "SCOPE_BLOCKED",
                    "packs": [{"pack_id": "BAD<script>", "scope_blocked": [{"code": "XSS<B>", "message": "<svg onload=alert(1)>"}], "workings": []}],
                },
            },
        })
        self.assertNotIn("<svg", html_out)
        self.assertIn("&lt;svg onload=alert(1)&gt;", html_out)


if __name__ == "__main__":
    unittest.main()
