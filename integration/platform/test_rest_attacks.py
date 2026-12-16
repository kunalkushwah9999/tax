"""Adversarial REST security attack suite covering T-OAS / T-STO / T-PRM invariants."""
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

from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.server import TaxDeskHTTPServer  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402
from integration.platform.strict_json import PARAMS  # noqa: E402


def _call(app: TaxDeskApp, method: str, path: str, *, raw_body: bytes | None = None, json_body: object | None = None, token: str | None = None, headers: dict[str, str] | None = None, ip: str = "127.0.0.1"):
    hdrs: dict[str, str] = {}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if json_body is not None:
        hdrs["Content-Type"] = "application/json; charset=utf-8"
        body = json.dumps(json_body).encode("utf-8")
    elif raw_body is not None:
        hdrs["Content-Type"] = "application/json; charset=utf-8"
        body = raw_body
    else:
        body = b""
    if headers:
        hdrs.update(headers)
    resp = app.handle(method, path, hdrs, body, client_ip=ip)
    return resp.status, resp.headers, (json.loads(resp.body.decode("utf-8")) if resp.body else None)


class RestAttackTests(unittest.TestCase):
    """Explicit security attacks against strict JSON, tenancy, RBAC, idempotency, ETags, cursors, auth, audit."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pool = EngineWorkerPool(REPO_ROOT, size=1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pool.close()

    def _app(self, clk: list[int] | None = None) -> tuple[TaxDeskStore, TaxDeskApp]:
        c = (lambda: clk[0]) if clk is not None else None
        st = TaxDeskStore(":memory:", pbkdf2_iterations=500, clock_fn=c)
        return st, TaxDeskApp(st, self.pool)

    def test_strict_json_and_edge_attacks(self) -> None:
        st, app = self._app()
        try:
            edge_pw = "Edge#" + str(12345678)
            _, _, reg = _call(app, "POST", "/api/v1/auth/register", json_body={"email": "edge@example.invalid", "password": edge_pw, "accepts_notice_version": "v1"})
            tok = reg["access_token"]

            # 415 Unsupported Media Type
            s, _, b = _call(app, "POST", "/api/v1/compute", raw_body=b"{}", headers={"Content-Type": "text/plain"})
            self.assertEqual((s, b["code"]), (415, "UNSUPPORTED_MEDIA_TYPE"))

            # BOM, duplicate keys, float, -0, NaN, depth > 32
            for raw, code in (
                (b'\xef\xbb\xbf{"email":"a@example.invalid","x":1}', "BAD_JSON"),
                (b'{"a":1,"a":2}', "DUPLICATE_KEY"),
                (b'{"val":1200.0}', "BAD_NUMBER"),
                (b'{"val":1e5}', "BAD_NUMBER"),
                (b'{"val":NaN}', "BAD_NUMBER"),
                (b'{"val":-0}', "BAD_NUMBER"),
                ((b'{"a":' * 35) + b"1" + (b"}" * 35), "BAD_JSON"),
            ):
                s, _, b = _call(app, "POST", "/api/v1/compute", raw_body=raw)
                self.assertEqual(s, 400, msg=raw[:40])
                self.assertEqual(b["code"], code, msg=raw[:40])

            # 413 oversize on anonymous compute (> 65536 bytes)
            big = ('{"ici":{"x":"' + ("a" * 66000) + '"}}').encode("utf-8")
            s, _, b = _call(app, "POST", "/api/v1/compute", raw_body=big)
            self.assertEqual((s, b["code"]), (413, "BODY_TOO_LARGE"))

            # Unknown fields or attempt to smuggle server-owned status/claims -> 422 VALIDATION_FAILED
            s, _, b = _call(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": "idem_edge_ret_0001"}, json_body={"period": "AY2026-27", "status": "APPROVED"})
            self.assertEqual((s, b["code"]), (422, "VALIDATION_FAILED"))
        finally:
            st.close()

    def test_cross_tenant_unassigned_staff_and_404_before_428_oracle_defense(self) -> None:
        st, app = self._app()
        try:
            pa = "Alpha#" + str(12345678)
            pb = "Bravo#" + str(12345678)
            _, _, r_a = _call(app, "POST", "/api/v1/auth/register", json_body={"email": "a@example.invalid", "password": pa, "accepts_notice_version": "v1"})
            _, _, r_b = _call(app, "POST", "/api/v1/auth/register", json_body={"email": "b@example.invalid", "password": pb, "accepts_notice_version": "v1"})
            tok_a, tok_b = r_a["access_token"], r_b["access_token"]

            # Tenant A creates return + doc
            _, _, ret_a = _call(app, "POST", "/api/v1/returns", token=tok_a, headers={"Idempotency-Key": "idem_tenant_a_0001"}, json_body={"period": "AY2026-27"})
            rid_a = ret_a["id"]
            _, _, doc_a = _call(app, "POST", f"/api/v1/returns/{rid_a}/documents", token=tok_a, headers={"Idempotency-Key": "idem_tenant_a_doc1"}, json_body={"doc_type": "FORM_16"})

            # Tenant B attacks Tenant A's objects (even WITHOUT If-Match -> MUST answer 404, NOT 428 or 403!)
            for method, path in (
                ("GET", f"/api/v1/returns/{rid_a}"),
                ("PATCH", f"/api/v1/returns/{rid_a}"),
                ("DELETE", f"/api/v1/returns/{rid_a}"),
                ("GET", f"/api/v1/returns/{rid_a}/income-inputs"),
                ("PUT", f"/api/v1/returns/{rid_a}/income-inputs"),
                ("GET", f"/api/v1/documents/{doc_a['id']}"),
                ("PATCH", f"/api/v1/documents/{doc_a['id']}"),
                # Wrong-prefix ID in path -> 404!
                ("GET", f"/api/v1/returns/{doc_a['id']}"),
            ):
                s, _, b = _call(app, method, path, token=tok_b, json_body={} if method in ("PATCH", "PUT") else None)
                self.assertEqual((s, b["code"]), (404, "NOT_FOUND"), msg=f"{method} {path}")

            # Firm RBAC: OWNER invites STAFF + ADMIN; STAFF auto-assigned on own client, blind (404) to other client
            _, _, f = _call(app, "POST", "/api/v1/firm", token=tok_a, headers={"Idempotency-Key": "idem_firm_rbac_001"}, json_body={"name": "RBAC Firm"})
            _, _, sw = _call(app, "POST", "/api/v1/auth/switch-tenant", token=tok_a, json_body={"tenant_id": f["tenant_id"]})
            own_tok = sw["access_token"]

            _, _, s1 = _call(app, "POST", "/api/v1/staff", token=own_tok, headers={"Idempotency-Key": "idem_inv_s1_000001"}, json_body={"email": "st1@example.invalid", "role": "STAFF"})
            _, _, adm = _call(app, "POST", "/api/v1/staff", token=own_tok, headers={"Idempotency-Key": "idem_inv_adm_00001"}, json_body={"email": "adm@example.invalid", "role": "FIRM_ADMIN"})

            # Owner creates unassigned client cli_unassigned
            _, _, cli_un = _call(app, "POST", "/api/v1/clients", token=own_tok, headers={"Idempotency-Key": "idem_cli_unass_001"}, json_body={"display_name": "Unassigned Client"})

            # Login as STAFF via store directly (or update password): issue session cleanly using store
            s_tok_obj = st.switch_tenant(ctx={"user_id": s1["user_id"]}, target_tenant_id=f["tenant_id"], request_id="test_st_sw_1", ip="127.0.0.1")
            s_tok = s_tok_obj["access_token"]
            a_tok_obj = st.switch_tenant(ctx={"user_id": adm["user_id"]}, target_tenant_id=f["tenant_id"], request_id="test_adm_sw_1", ip="127.0.0.1")
            a_tok = a_tok_obj["access_token"]

            # STAFF cannot see unassigned client -> 404 (not 403!)
            s, _, b = _call(app, "GET", f"/api/v1/clients/{cli_un['id']}", token=s_tok)
            self.assertEqual((s, b["code"]), (404, "NOT_FOUND"))
            # STAFF creating own client IS auto-assigned!
            s, _, cli_own = _call(app, "POST", "/api/v1/clients", token=s_tok, headers={"Idempotency-Key": "idem_staff_cli_001"}, json_body={"display_name": "Staff Own Client"})
            self.assertEqual(s, 201)
            s, _, _ = _call(app, "GET", f"/api/v1/clients/{cli_own['id']}", token=s_tok)
            self.assertEqual(s, 200)
            # STAFF cannot create return for unassigned client -> 404
            s, _, _ = _call(app, "POST", "/api/v1/returns", token=s_tok, headers={"Idempotency-Key": "idem_staff_ret_un1"}, json_body={"period": "AY2026-27", "client_id": cli_un["id"]})
            self.assertEqual(s, 404)
            # STAFF denied assignments write / client delete / audit -> 403 FORBIDDEN
            s, _, _ = _call(app, "DELETE", f"/api/v1/clients/{cli_own['id']}", token=s_tok, headers={"If-Match": '"v1"'})
            self.assertEqual(s, 403)
            s, _, _ = _call(app, "GET", "/api/v1/audit-events", token=s_tok)
            self.assertEqual(s, 403)

            # FIRM_ADMIN cannot invite FIRM_ADMIN or demote FIRM_OWNER -> 403
            s, _, _ = _call(app, "POST", "/api/v1/staff", token=a_tok, headers={"Idempotency-Key": "idem_adm_esc_00001"}, json_body={"email": "esc@example.invalid", "role": "FIRM_ADMIN"})
            self.assertEqual(s, 403)
            s, _, _ = _call(app, "PATCH", f"/api/v1/staff/{r_a['tenant']['id'].replace('ten_', 'usr_')}", token=a_tok)  # non-existent wrong uid -> 404
            self.assertEqual(s, 404)

            # Last active FIRM_OWNER cannot deactivate themselves -> 409 CONFLICT
            me_s, _, me_o = _call(app, "GET", "/api/v1/me", token=own_tok)
            self.assertEqual(me_s, 200)
            s, _, b = _call(app, "PATCH", f"/api/v1/staff/{me_o['user_id']}", token=own_tok, headers={"If-Match": '"v1"'}, json_body={"status": "DEACTIVATED"})
            self.assertEqual((s, b["code"]), (409, "CONFLICT"))

            # Deactivating STAFF takes effect IMMEDIATELY on live s_tok!
            s, _, _ = _call(app, "PATCH", f"/api/v1/staff/{s1['user_id']}", token=own_tok, headers={"If-Match": '"v1"'}, json_body={"status": "DEACTIVATED"})
            self.assertEqual(s, 200)
            s, _, _ = _call(app, "GET", "/api/v1/me", token=s_tok)
            self.assertEqual(s, 401)
        finally:
            st.close()

    def test_idempotency_etag_cursor_rate_limit_lockout_and_audit_tamper(self) -> None:
        clk = [1765770000000]
        st, app = self._app(clk=clk)
        try:
            pidem = "Idem#" + str(12345678)
            _, _, reg = _call(app, "POST", "/api/v1/auth/register", json_body={"email": "idem@example.invalid", "password": pidem, "accepts_notice_version": "v1"})
            tok = reg["access_token"]

            # Missing Idempotency-Key -> 400; unexpected Idempotency-Key on /compute -> 400
            s, _, b = _call(app, "POST", "/api/v1/returns", token=tok, json_body={"period": "AY2026-27"})
            self.assertEqual((s, b["code"]), (400, "IDEMPOTENCY_KEY_INVALID"))
            s, _, b = _call(app, "POST", "/api/v1/compute", headers={"Idempotency-Key": "idem_unexpected_01"}, json_body={"ici": {}})
            self.assertEqual((s, b["code"]), (400, "IDEMPOTENCY_KEY_INVALID"))

            # Same key + same body -> Replay header; same key + diff body -> 422 IDEMPOTENCY_KEY_REUSED
            ik = "idem_create_ret_99"
            s1, _, r1 = _call(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": ik}, json_body={"period": "AY2026-27", "label": "One"})
            self.assertEqual(s1, 201)
            s2, h2, r2 = _call(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": ik}, json_body={"period": "AY2026-27", "label": "One"})
            self.assertEqual((s2, h2.get("Idempotent-Replay"), r2["id"]), (201, "true", r1["id"]))
            s3, _, b3 = _call(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": ik}, json_body={"period": "AY2026-27", "label": "Two"})
            self.assertEqual((s3, b3["code"]), (422, "IDEMPOTENCY_KEY_REUSED"))

            # TTL expiry after 24h allows reuse with new body
            clk[0] += 24 * 3600 * 1000 + 1
            # Re-auth after session expired due to clock jump
            _, _, relogin = _call(app, "POST", "/api/v1/auth/login", json_body={"email": "idem@example.invalid", "password": pidem})
            tok = relogin["access_token"]
            s4, _, r4 = _call(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": ik}, json_body={"period": "AY2026-27", "label": "AfterTTL"})
            self.assertEqual(s4, 201)
            self.assertNotEqual(r4["id"], r1["id"])

            # ETag 428 / 412 race check
            s, _, b = _call(app, "PATCH", f"/api/v1/returns/{r1['id']}", token=tok, json_body={"label": "NoIfMatch"})
            self.assertEqual((s, b["code"]), (428, "PRECONDITION_REQUIRED"))
            s, _, b = _call(app, "PATCH", f"/api/v1/returns/{r1['id']}", token=tok, headers={"If-Match": '"v9"'}, json_body={"label": "Stale"})
            self.assertEqual((s, b["code"]), (412, "PRECONDITION_FAILED"))

            # Cursor keyset stability & tamper rejection & filter mismatch rejection
            _, _, r5 = _call(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": "idem_cur_test_0003"}, json_body={"period": "AY2026-27", "label": "Three"})
            s, _, page1 = _call(app, "GET", "/api/v1/returns?limit=1", token=tok)
            self.assertEqual((s, len(page1["items"])), (200, 1))
            cur = page1["next_cursor"]
            # Insert a newer return BEFORE fetching page 2 -> page 2 must NOT duplicate page 1's row!
            _, _, r6 = _call(app, "POST", "/api/v1/returns", token=tok, headers={"Idempotency-Key": "idem_cur_test_0004"}, json_body={"period": "AY2026-27", "label": "Four"})
            s, _, page2 = _call(app, "GET", f"/api/v1/returns?limit=1&cursor={cur}", token=tok)
            self.assertEqual(s, 200)
            self.assertNotEqual(page2["items"][0]["id"], page1["items"][0]["id"])
            self.assertNotEqual(page2["items"][0]["id"], r6["id"])
            # Tampered cursor & mismatched filter rejected as 400 CURSOR_INVALID
            s, _, b = _call(app, "GET", f"/api/v1/returns?limit=1&cursor={cur}x", token=tok)
            self.assertEqual((s, b["code"]), (400, "CURSOR_INVALID"))
            s, _, b = _call(app, "GET", f"/api/v1/returns?limit=1&status=SCOPE_BLOCKED&cursor={cur}", token=tok)
            self.assertEqual((s, b["code"]), (400, "CURSOR_INVALID"))
            s, _, b = _call(app, "GET", "/api/v1/returns?limit=0", token=tok)
            self.assertEqual((s, b["code"]), (400, "BAD_REQUEST"))

            # Audit chain anchor & tamper check
            s, _, ver1 = _call(app, "GET", "/api/v1/audit-events/verify", token=tok)
            self.assertTrue(ver1["ok"])
            anchor = ver1["head_hash"]
            # Another audited action advances chain -> verifying old anchor fails with ANCHOR_MISMATCH!
            _call(app, "GET", f"/api/v1/returns/{r5['id']}", token=tok)
            s, _, ver2 = _call(app, "GET", f"/api/v1/audit-events/verify?anchor={anchor}", token=tok)
            self.assertFalse(ver2["ok"])
            self.assertEqual(ver2["reason"], "ANCHOR_MISMATCH")
            # Direct DB tamper of seq 2 detected as HASH_MISMATCH
            st._conn.execute("UPDATE audit_events SET action = 'tampered.action' WHERE tenant_id = ? AND seq = 2", (reg["tenant"]["id"],))
            s, _, ver3 = _call(app, "GET", "/api/v1/audit-events/verify", token=tok)
            self.assertFalse(ver3["ok"])
            self.assertEqual((ver3["first_bad_seq"], ver3["reason"]), (2, "HASH_MISMATCH"))

            # Account lockout: 5 failures still return identical 401 UNAUTHENTICATED, then even correct password fails during lockout
            bad_pw = "Bad#" + str(99999999)
            for _ in range(5):
                s, _, b = _call(app, "POST", "/api/v1/auth/login", json_body={"email": "idem@example.invalid", "password": bad_pw}, ip="10.0.0.5")
                self.assertEqual((s, b["code"]), (401, "UNAUTHENTICATED"))
            s, _, b = _call(app, "POST", "/api/v1/auth/login", json_body={"email": "idem@example.invalid", "password": pidem}, ip="10.0.0.5")
            self.assertEqual((s, b["code"]), (401, "UNAUTHENTICATED"))

            # Rate limit anonymous /api/v1/compute after 30 calls/min -> 429 RATE_LIMITED + Retry-After
            v01 = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"), parse_float=Decimal)
            for i in range(30):
                s, _, _ = _call(app, "POST", "/api/v1/compute", json_body={"ici": v01}, ip="192.0.2.99")
                self.assertEqual(s, 200, msg=f"call {i}")
            s, h, b = _call(app, "POST", "/api/v1/compute", json_body={"ici": v01}, ip="192.0.2.99")
            self.assertEqual((s, b["code"]), (429, "RATE_LIMITED"))
            self.assertIsNotNone(h.get("Retry-After"))
        finally:
            st.close()

    def test_t3_cookie_csrf_session_fixation_and_error_audit_sanitization(self) -> None:
        st, app = self._app()
        try:
            pw = "T3Hard#" + str(12345678)
            s, h_reg, reg = _call(app, "POST", "/api/v1/auth/register", json_body={"email": "t3@example.invalid", "password": pw, "accepts_notice_version": "v1"})
            self.assertEqual(s, 201)
            set_ck = h_reg.get("Set-Cookie", "")
            self.assertTrue(set_ck.startswith("__Host-td_sid="))
            self.assertIn("HttpOnly", set_ck)
            self.assertIn("Secure", set_ck)
            self.assertIn("SameSite=Strict", set_ck)
            tok1 = reg["access_token"]

            # Cookie auth allows safe GET, blocks mutating POST without CSRF header or cross-site Origin
            s, _, me = _call(app, "GET", "/api/v1/me", headers={"Cookie": f"__Host-td_sid={tok1}"})
            self.assertEqual((s, me["email"]), (200, "t3@example.invalid"))

            s, _, b = _call(app, "POST", "/api/v1/returns", headers={"Cookie": f"__Host-td_sid={tok1}", "Idempotency-Key": "idem_csrf_fail_0001"}, json_body={"period": "AY2026-27"})
            self.assertEqual((s, b["code"]), (403, "CSRF_REQUIRED"))

            s, _, b = _call(app, "POST", "/api/v1/returns", headers={"Cookie": f"__Host-td_sid={tok1}", "X-Requested-With": "TaxDesk", "Sec-Fetch-Site": "cross-site", "Idempotency-Key": "idem_csrf_fail_0002"}, json_body={"period": "AY2026-27"})
            self.assertEqual((s, b["code"]), (403, "CSRF_REQUIRED"))

            s, _, b = _call(app, "POST", "/api/v1/returns", headers={"Cookie": f"__Host-td_sid={tok1}", "X-Requested-With": "TaxDesk", "Origin": "https://evil.invalid", "Host": "127.0.0.1:8790", "Idempotency-Key": "idem_csrf_fail_0003"}, json_body={"period": "AY2026-27"})
            self.assertEqual((s, b["code"]), (403, "CSRF_REQUIRED"))

            s, _, created_ck = _call(app, "POST", "/api/v1/returns", headers={"Cookie": f"__Host-td_sid={tok1}", "X-Requested-With": "TaxDesk", "Sec-Fetch-Site": "same-origin", "Idempotency-Key": "idem_csrf_ok_000001"}, json_body={"period": "AY2026-27"})
            self.assertEqual(s, 201)

            # Session fixation defense: logging in while holding tok1 revokes tok1
            s, h_log, log_res = _call(app, "POST", "/api/v1/auth/login", token=tok1, json_body={"email": "t3@example.invalid", "password": pw})
            self.assertEqual(s, 200)
            self.assertIn("HttpOnly", h_log.get("Set-Cookie", ""))
            tok2 = log_res["access_token"]
            self.assertNotEqual(tok1, tok2)
            self.assertEqual(_call(app, "GET", "/api/v1/me", token=tok1)[0], 401)
            self.assertEqual(_call(app, "GET", "/api/v1/me", token=tok2)[0], 200)

            # Privilege escalation: INDIVIDUAL rejected 403 on ops + audit PII scrubbing
            for op_m, op_p in (("GET", "/api/v1/ops/metrics"), ("POST", f"/api/v1/ops/tenants/{reg['tenant']['id']}/suspend")):
                es, _, eb = _call(app, op_m, op_p, token=tok2, json_body={"reason": "Escalate"} if op_m == "POST" else None)
                self.assertEqual((es, eb["code"]), (403, "FORBIDDEN"))

            # Simulated internal path / traceback error is scrubbed on 500
            orig_get = st.get_me
            def _boom(*, ctx):
                raise RuntimeError("D:\\secret\\internal.py Traceback (most recent call last)")
            st.get_me = _boom  # type: ignore[method-assign]
            try:
                s5, _, b5 = _call(app, "GET", "/api/v1/me", token=tok2)
                self.assertEqual((s5, b5["code"]), (500, "INTERNAL"))
                raw_500 = json.dumps(b5)
                self.assertNotIn("D:\\", raw_500)
                self.assertNotIn("Traceback", raw_500)
                self.assertNotIn("internal.py", raw_500)
            finally:
                st.get_me = orig_get  # type: ignore[method-assign]

            # Audit detail PII/secret scrubber blocks raw email and PAN from detail_json
            _, _, me_info = _call(app, "GET", "/api/v1/me", token=tok2)
            with st._lock:
                st._begin()
                st._append_audit(
                    tenant_id=reg["tenant"]["id"], actor_user_id=me_info["user_id"], actor_role="INDIVIDUAL",
                    action="test.scrub", resource_type="return", resource_id=created_ck["id"], outcome="ALLOW",
                    request_id="req_scrub_0001", ip="127.0.0.1",
                    detail={"email": "pii@example.invalid", "pan": "ABCDE1234F", "summary": "sent to pii@example.invalid PAN ABCDE1234F"},
                )
                st._commit()
            _, _, evs = _call(app, "GET", "/api/v1/audit-events", token=tok2)
            dump_evs = json.dumps(evs)
            self.assertNotIn("pii@example.invalid", dump_evs)
            self.assertNotIn("ABCDE1234F", dump_evs)
        finally:
            st.close()

    def test_t3_live_tcp_http_edge_smuggling_slowloris_ip_spoof_and_204_keepalive(self) -> None:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        app = TaxDeskApp(st, self.pool)
        srv = TaxDeskHTTPServer(("127.0.0.1", 0), app)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        port = srv.server_address[1]
        orig_timeout = PARAMS["http.read_timeout_ms"]

        def raw_exchange(payload: bytes) -> bytes:
            with socket.create_connection(("127.0.0.1", port), timeout=5.0) as sock:  # not money
                sock.sendall(payload)
                sock.shutdown(socket.SHUT_WR)
                chunks: list[bytes] = []
                while True:
                    d = sock.recv(4096)
                    if not d:
                        break
                    chunks.append(d)
                return b"".join(chunks)

        try:
            # 1. Duplicate Content-Length smuggling -> 400 + Connection: close + security headers
            r_dup = raw_exchange(b"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: 10\r\nContent-Length: 10\r\n\r\n{\"ici\":{}}").decode("utf-8")
            self.assertIn("400 ", r_dup)
            self.assertIn("BAD_REQUEST", r_dup)
            self.assertIn("X-Content-Type-Options: nosniff", r_dup)

            # 2. Transfer-Encoding smuggling -> 400 BAD_REQUEST
            r_te = raw_exchange(b"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nTransfer-Encoding: gzip\r\nContent-Length: 2\r\n\r\n{}").decode("utf-8")
            self.assertIn("400 ", r_te)

            # 3. Bodyless GET with positive Content-Length -> 400 BAD_REQUEST
            r_get_cl = raw_exchange(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 5\r\n\r\nhello").decode("utf-8")
            self.assertIn("400 ", r_get_cl)

            # 4. Oversize header budget (> 16384 bytes) -> 431 HEADER_TOO_LARGE
            big_hdr = b"X-Pad: " + (b"A" * 16500) + b"\r\n"
            r_hdr = raw_exchange(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n" + big_hdr + b"\r\n").decode("utf-8")
            self.assertIn("431 ", r_hdr)
            self.assertIn("HEADER_TOO_LARGE", r_hdr)

            # 5. Oversize Content-Length (> 2097152) -> 413 BODY_TOO_LARGE
            r_big = raw_exchange(b"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: 3000000\r\nConnection: close\r\n\r\n").decode("utf-8")
            self.assertIn("413 ", r_big)
            self.assertIn("BODY_TOO_LARGE", r_big)

            # 6. Unsupported method TRACE returns Problem JSON (never HTML)
            r_tr = raw_exchange(b"TRACE /health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n").decode("utf-8")
            self.assertIn("405 ", r_tr)
            self.assertIn("application/problem+json", r_tr)
            self.assertNotIn("<html>", r_tr.lower())

            # 7. Incomplete body (premature EOF) -> 400 BAD_REQUEST
            r_inc = raw_exchange(b"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: 100\r\n\r\n{\"ici\":").decode("utf-8")
            self.assertIn("400 ", r_inc)
            self.assertIn("Incomplete request body", r_inc)

            # 8. Slowloris / client timeout -> 408 REQUEST_TIMEOUT cleanly without crashing
            PARAMS["http.read_timeout_ms"] = 120
            with socket.create_connection(("127.0.0.1", port), timeout=5.0) as slow_sock:  # not money
                slow_sock.sendall(b"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: 50\r\n\r\n{")
                slow_resp = b"".join(iter(lambda: slow_sock.recv(4096), b"")).decode("utf-8")
                self.assertIn("408 ", slow_resp)
                self.assertIn("REQUEST_TIMEOUT", slow_resp)
            PARAMS["http.read_timeout_ms"] = orig_timeout

            # 9. X-Real-IP spoofing ignored on direct TCP server: rate limit still fires at 31st anon compute
            v01_bytes = (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_bytes()
            comp_payload = b'{"ici":' + v01_bytes + b'}'
            for idx in range(30):
                req = (
                    f"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Real-IP: 198.51.100.{idx}\r\n"
                    f"Content-Type: application/json; charset=utf-8\r\nContent-Length: {len(comp_payload)}\r\nConnection: close\r\n\r\n"
                ).encode("ascii") + comp_payload
                self.assertIn(b"200 OK", raw_exchange(req))
            req31 = (
                f"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Real-IP: 198.51.100.99\r\n"
                f"Content-Type: application/json; charset=utf-8\r\nContent-Length: {len(comp_payload)}\r\nConnection: close\r\n\r\n"
            ).encode("ascii") + comp_payload
            self.assertIn(b"429 ", raw_exchange(req31))

            # 10. Live TCP HTTP/1.1 204 Logout framing & Keep-Alive reuse (S8 Run 3 check)
            pw_tcp = "Tcp204#" + str(12345678)
            reg_b = json.dumps({"email": "tcp204@example.invalid", "password": pw_tcp, "accepts_notice_version": "v1"}).encode("utf-8")
            r_reg = raw_exchange(
                f"POST /api/v1/auth/register HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {len(reg_b)}\r\nConnection: close\r\n\r\n".encode("ascii") + reg_b
            )
            tok_tcp = json.loads(r_reg.split(b"\r\n\r\n", 1)[1].decode("utf-8"))["access_token"]
            with socket.create_connection(("127.0.0.1", port), timeout=5.0) as ks:  # not money
                logout_req = (
                    f"POST /api/v1/auth/logout HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {tok_tcp}\r\nContent-Length: 0\r\n\r\n"
                ).encode("ascii")
                ks.sendall(logout_req)
                buf = b""
                while b"\r\n\r\n" not in buf:
                    buf += ks.recv(4096)
                head_204, tail_204 = buf.split(b"\r\n\r\n", 1)
                head_str = head_204.decode("utf-8")
                self.assertTrue(head_str.startswith("HTTP/1.1 204 No Content"))
                self.assertEqual(tail_204, b"")
                self.assertNotIn("content-length:", head_str.lower())
                self.assertIn("max-age=0", head_str.lower())

                # Immediately reuse SAME Keep-Alive socket for GET /api/v1/me -> clean 401!
                ks.sendall(f"GET /api/v1/me HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {tok_tcp}\r\nConnection: close\r\n\r\n".encode("ascii"))
                chunks = []
                while True:
                    d = ks.recv(4096)
                    if not d:
                        break
                    chunks.append(d)
                follow = b"".join(chunks).decode("utf-8")
                self.assertTrue(follow.startswith("HTTP/1.1 401 "))
        finally:
            PARAMS["http.read_timeout_ms"] = orig_timeout
            srv.shutdown()
            srv.server_close()
            st.close()


if __name__ == "__main__":
    unittest.main()
