"""Permanent egress-privacy, P3 masking, P4 reveal, P6 session, and H17 negative tests (WP C17 / P12)."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.egress import (  # noqa: E402
    IDLE_TIMEOUT_MS,
    RESPONSE_SCHEMAS,
    mask_aadhaar,
    mask_account,
    mask_address,
    mask_dob,
    mask_email,
    mask_id,
    mask_ifsc_with_account,
    mask_pan,
    mask_phone,
    scrub_nested,
    scrub_text,
)
from autoca.backend.presets import list_presets  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402

SERVER_PY = REPO_ROOT / "autoca" / "backend" / "server.py"
PRESETS = {p["id"]: p for p in list_presets()}

# Synthetic sentinels only (H5). Digit runs assembled at runtime to stay scanner-clean.
S_PAN = "ABCDE1234F"
S_EMAIL = "probe.user@example.invalid"
S_STAFF_EMAIL = "probe.staff@example.invalid"
S_BANK = "".join(["9000", "0000", "1234", "56"])
S_IFSC = "".join(["SBIN", "0", "001234"])
S_AADHAAR = "".join(["2345", "6789", "0123"])
S_PHONE = "".join(["98", "0000", "4321"])
S_DOB = "1990-05-15"
S_ADDR = "42 Synthetic Lane, Sector 9, Test City 110001"

# Every /api/v2/ route literal in server.py MUST be mapped to an egress policy.
ROUTE_EGRESS_POLICY: dict[str, str] = {
    "/api/v2/advisor/critical-check": "public_stateless",
    "/api/v2/advisor/demo": "public_stateless",
    "/api/v2/ais/reconcile": "public_stateless",
    "/api/v2/audit/verify": "audit_no_pii",
    "/api/v2/auth/login": "schema:auth_session",
    "/api/v2/auth/logout": "ok_only",
    "/api/v2/auth/me": "schema:auth_me",
    "/api/v2/auth/register": "schema:auth_session",
    "/api/v2/auth/totp/disable": "auth_totp_one_time",
    "/api/v2/auth/totp/enable": "auth_totp_one_time",
    "/api/v2/auth/totp/setup": "auth_totp_one_time",
    "/api/v2/auth/totp/status": "auth_totp_status",
    "/api/v2/ca/signoff-packet": "public_stateless",
    "/api/v2/ca/signoff-validate": "public_stateless",
    "/api/v2/clients": "schema:clients_page|client_one",
    "/api/v2/clients/": "schema:client_one",
    "/api/v2/clients/bulk-status": "ok_count",
    "/api/v2/compliance/calendar": "public_stateless",
    "/api/v2/complex/demo": "public_stateless",
    "/api/v2/complex/solve": "public_stateless",
    "/api/v2/compute": "scrubbed_nested",
    "/api/v2/compute/verified": "public_stateless",
    "/api/v2/dag/execute": "public_stateless",
    "/api/v2/eri/preflight": "public_stateless",
    "/api/v2/export/itr-draft": "scrubbed_nested",
    "/api/v2/export/preview": "scrubbed_html",
    "/api/v2/firm/bulk-recompute": "job_meta",
    "/api/v2/firm/dashboard": "kpi_counts",
    "/api/v2/firm/staff": "schema:staff_one",
    "/api/v2/firm/triage-batch": "kpi_counts",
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
    "/api/v2/jobs/": "job_meta",
    "/api/v2/losses": "loss_meta",
    "/api/v2/losses/": "loss_meta",
    "/api/v2/me/erase": "schema:dpdp_erase",
    "/api/v2/me/export": "schema:dpdp_export",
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
    "/api/v2/returns": "return_meta_or_list",
    "/api/v2/returns/": "scrubbed_nested_or_html",
    "/api/v2/reveal": "schema:reveal",
    "/api/v2/rules/catalog": "public_stateless",
    "/api/v2/stats": "public_stateless",
    "/api/v2/saas/plans": "public_stateless",
    "/api/v2/saas/invoice-preview": "public_stateless",
    "/api/v2/saas/entitlement-check": "public_stateless",
    "/api/v2/saas/metrics": "auth_owner_only",
    "/api/v2/saas/orders": "billing_order_meta",
    "/api/v2/saas/verify-payment": "billing_order_meta",
    "/api/v2/saas/webhook": "hmac_webhook_status",
    "/api/v2/admin/budget-status": "auth_owner_only",
    "/api/v2/integrations/readiness": "auth_owner_only",
    "/api/v2/tasks": "task_meta",
    "/api/v2/tasks/": "task_meta",
    "/api/v2/tcs/compute": "public_stateless",
    "/api/v2/tds/compute": "public_stateless",
    "/api/v2/tds/fvu-precheck": "public_stateless",
    "/api/v2/tds/draft-statement-text": "public_stateless",
    "/api/v2/tds/quarterly-draft": "public_stateless",
    "/api/v2/verifier/metrics": "public_stateless",
}

TOKEN_KEY_RX = re.compile(r'"(access_token|refresh_token|id_token|session_id|password_hash|salt|dek|dek_b64|kms_key)"\s*:')
INTERNAL_KEY_RX = re.compile(r'"(tenant_id|password_hash|salt|dek|dek_b64|token_hash|pan_enc)"\s*:')


class TestEgressMaskers(unittest.TestCase):
    def test_maskers_bounds_and_idempotency(self) -> None:
        m_pan = mask_pan(S_PAN)
        self.assertEqual(m_pan, "******234F")
        self.assertEqual(mask_pan(m_pan), m_pan)
        self.assertNotIn(S_PAN, str(m_pan))
        self.assertEqual(mask_pan("BADPAN"), "******")

        m_aad = mask_aadhaar(S_AADHAAR)
        self.assertEqual(m_aad, "********" + S_AADHAAR[-4:])
        self.assertEqual(mask_aadhaar(m_aad), m_aad)
        self.assertEqual(mask_aadhaar("12345"), "********")

        m_acc = mask_account(S_BANK)
        self.assertTrue(m_acc is not None and m_acc.endswith(S_BANK[-4:]) and set(m_acc[:-4]) == {"*"})
        self.assertEqual(mask_account(m_acc), m_acc)

        self.assertEqual(mask_ifsc_with_account(S_IFSC, has_account=True), "***********")
        self.assertEqual(mask_ifsc_with_account(S_IFSC, has_account=False), "SBIN0******")

        m_ph = mask_phone("+91 " + S_PHONE)
        self.assertEqual(m_ph, "******" + S_PHONE[-4:])
        self.assertEqual(mask_phone(m_ph), m_ph)

        m_em = mask_email(S_EMAIL)
        self.assertEqual(m_em, "p***@example.invalid")
        self.assertEqual(mask_email(m_em), m_em)
        self.assertNotIn(S_EMAIL, str(m_em))

        self.assertIsNone(mask_dob(S_DOB))
        self.assertEqual(mask_dob(S_DOB, age_band="NORMAL"), "NORMAL")
        self.assertEqual(mask_address(S_ADDR, city="Test City", state="DL"), "Test City, DL")
        self.assertIsNone(mask_address(S_ADDR))
        self.assertEqual(mask_id("usr_12345678abcd"), "****abcd")

    def test_scrub_text_and_nested_preserve_money(self) -> None:
        raw = f"bad pan={S_PAN} em={S_EMAIL} ph={S_PHONE} bk={S_BANK} if={S_IFSC} tid=ten_abcdef012345 tok=actok_1234567890abcd"
        cleaned = scrub_text(raw, sentinels=("CUSTOM_SECRET",))
        for s in (S_PAN, S_EMAIL, S_PHONE, S_BANK, S_IFSC, "ten_abcdef012345", "actok_1234567890abcd"):
            self.assertNotIn(s, cleaned)
        nested = scrub_nested({
            "gross_salary": "1800000.00",
            "pan": S_PAN,
            "bank_account": S_BANK,
            "ifsc": S_IFSC,
            "email": S_EMAIL,
            "phone": S_PHONE,
            "aadhaar": S_AADHAAR,
            "dob": S_DOB,
            "address": S_ADDR,
            "tenant_id": "ten_000011112222",
            "access_token": "actok_secretvalue12345",
        })
        self.assertEqual(nested["gross_salary"], "1800000.00")
        self.assertEqual(nested["pan_masked"], "******234F")
        self.assertNotIn("dob", nested)
        self.assertNotIn("address", nested)
        self.assertNotIn("tenant_id", nested)
        self.assertNotIn("access_token", nested)
        dumped = json.dumps(nested)
        for s in (S_PAN, S_EMAIL, S_BANK, S_IFSC, S_AADHAAR, S_PHONE, S_DOB, S_ADDR):
            self.assertNotIn(s, dumped)


class TestEgressRouteTableAndServer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "egress.db")
        self.srv = create_server(host="127.0.0.1", port=0, db_path=self.db_path, pool_size=1, pbkdf2_iterations=10_000, secure_cookies=True)
        self.port = self.srv.server_address[1]
        self._t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self._t.start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.srv.registry.close()
        self.srv.store.close()
        self._tmp.cleanup()

    def _req(self, port: int, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict[str, str], str]:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        raw = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = dict(headers or {})
        if body is not None:
            hdrs.setdefault("Content-Type", "application/json")
            hdrs["Content-Length"] = str(len(raw))
        conn.request(method, path, body=raw, headers=hdrs)
        r = conn.getresponse()
        txt = r.read().decode("utf-8", errors="replace")
        rh = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        return r.status, rh, txt

    def _assert_no_leak(self, label: str, status: int, headers: dict[str, str], body: str, *, allow_clear_sentinels: bool = False) -> None:
        self.assertEqual(headers.get("cache-control"), "no-store", msg=f"{label}: missing no-store")
        self.assertEqual(headers.get("referrer-policy"), "no-referrer", msg=f"{label}: missing no-referrer")
        self.assertEqual(headers.get("x-content-type-options"), "nosniff", msg=f"{label}: missing nosniff")
        self.assertTrue(headers.get("x-request-id"), msg=f"{label}: missing X-Request-Id")
        if not allow_clear_sentinels:
            for name, sent in (
                ("PAN", S_PAN), ("EMAIL", S_EMAIL), ("STAFF_EMAIL", S_STAFF_EMAIL),
                ("BANK", S_BANK), ("IFSC", S_IFSC), ("AADHAAR", S_AADHAAR),
                ("PHONE", S_PHONE), ("DOB", S_DOB), ("ADDR", S_ADDR),
            ):
                self.assertNotIn(sent, body, msg=f"{label}: clear {name} leaked in body")
                for hk, hv in headers.items():
                    if hk == "set-cookie":
                        continue
                    self.assertNotIn(sent, hv, msg=f"{label}: clear {name} leaked in header {hk}")
            self.assertIsNone(TOKEN_KEY_RX.search(body), msg=f"{label}: token key in body")
            self.assertIsNone(INTERNAL_KEY_RX.search(body), msg=f"{label}: internal key in body")
        if status >= 400 and body.strip().startswith("{"):
            err = json.loads(body)
            self.assertEqual(set(err.keys()), RESPONSE_SCHEMAS["error"], msg=f"{label}: error schema mismatch")

    def test_route_table_complete(self) -> None:
        src = SERVER_PY.read_text(encoding="utf-8")
        found = set(re.findall(r'"(/api/v2/[^"]*)"', src))
        self.assertEqual(sorted(found), sorted(ROUTE_EGRESS_POLICY.keys()))

    def test_full_egress_walk_reveal_and_audit_clean(self) -> None:
        pw_o = "Own#" + secrets.token_urlsafe(10)
        pw_s = "Stf#" + secrets.token_urlsafe(10)
        pw_b = "Oth#" + secrets.token_urlsafe(10)

        # Register Owner A via browser cookie mode (NO X-Auth-Mode: bearer)
        st, rh, txt = self._req(self.port, "POST", "/api/v2/auth/register", {
            "email": S_EMAIL, "password": pw_o, "display_name": "Probe Owner",
            "account_kind": "FIRM", "workspace_name": "Probe LLP",
        })
        self.assertEqual(st, 201)
        self._assert_no_leak("POST /auth/register", st, rh, txt)
        reg = json.loads(txt)
        self.assertEqual(set(reg.keys()), RESPONSE_SCHEMAS["auth_session"])
        self.assertNotIn("access_token", reg)
        self.assertIsNone(rh.get("x-session-token"))
        sc = rh.get("set-cookie", "")
        self.assertTrue(sc.startswith("__Host-ac_sid="))
        self.assertIn("HttpOnly", sc)
        self.assertIn("SameSite=Strict", sc)
        self.assertIn("Secure", sc)
        ck_a = sc.split(";", 1)[0]
        ha = {"Cookie": ck_a, "X-Requested-With": "egress-test"}

        # Login with opt-in bearer header still keeps body closed
        st, rh, txt = self._req(self.port, "POST", "/api/v2/auth/login", {"email": S_EMAIL, "password": pw_o}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 200)
        self._assert_no_leak("POST /auth/login", st, rh, txt)
        self.assertEqual(set(json.loads(txt).keys()), RESPONSE_SCHEMAS["auth_session"])
        tok_a = rh.get("x-session-token", "")
        self.assertTrue(tok_a.startswith("actok_"))
        ck_a2 = rh["set-cookie"].split(";", 1)[0]
        ha = {"Cookie": ck_a2, "X-Requested-With": "egress-test"}

        # /auth/me closed schema + spoofed plain ac_sid ignored when secure_cookies=True
        st, rh, txt = self._req(self.port, "GET", "/api/v2/auth/me", headers={"Cookie": f"ac_sid={tok_a}"})
        self.assertEqual(st, 200)
        self.assertFalse(json.loads(txt)["authenticated"])

        st, rh, txt = self._req(self.port, "GET", "/api/v2/auth/me", headers=ha)
        self.assertEqual(st, 200)
        self._assert_no_leak("GET /auth/me", st, rh, txt)
        self.assertEqual(set(json.loads(txt).keys()), RESPONSE_SCHEMAS["auth_me"])

        # Create client with planted PAN + notes containing phone & email
        st, rh, txt = self._req(self.port, "POST", "/api/v2/clients", {
            "display_name": "Client One", "pan": S_PAN, "category": "SALARIED",
            "notes": f"call {S_PHONE} or {S_EMAIL}",
        }, ha)
        self.assertEqual(st, 201)
        self._assert_no_leak("POST /clients", st, rh, txt)
        cli = json.loads(txt)["client"]
        self.assertEqual(cli["pan_masked"], "******234F")
        cid = cli["id"]

        st, rh, txt = self._req(self.port, "GET", "/api/v2/clients", headers=ha)
        self.assertEqual(st, 200)
        self._assert_no_leak("GET /clients", st, rh, txt)
        self.assertEqual(set(json.loads(txt).keys()), RESPONSE_SCHEMAS["clients_page"])

        st, rh, txt = self._req(self.port, "PATCH", f"/api/v2/clients/{cid}", {"status": "DOCS_PENDING"}, ha)
        self.assertEqual(st, 200)
        self._assert_no_leak("PATCH /clients/{id}", st, rh, txt)

        # Invite staff and register Firm B for negative matrix
        st, rh, txt = self._req(self.port, "POST", "/api/v2/firm/staff", {"email": S_STAFF_EMAIL, "password": pw_s, "display_name": "Jr"}, ha)
        self.assertEqual(st, 201)
        self._assert_no_leak("POST /firm/staff", st, rh, txt)
        self.assertEqual(set(json.loads(txt).keys()), RESPONSE_SCHEMAS["staff_one"])
        _, rhs, _ = self._req(self.port, "POST", "/api/v2/auth/login", {"email": S_STAFF_EMAIL, "password": pw_s}, {"X-Auth-Mode": "bearer"})
        hs = {"Authorization": f"Bearer {rhs['x-session-token']}"}
        _, rhb, _ = self._req(self.port, "POST", "/api/v2/auth/register", {"email": "other@example.invalid", "password": pw_b, "display_name": "B", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        hb = {"Authorization": f"Bearer {rhb['x-session-token']}"}

        # Compute, save return & export all formats with planted sentinels
        base_ret = json.loads(json.dumps(PRESETS["salaried_tech_18l"]["payload"]))
        base_ret.update({
            "pan": S_PAN, "bank_account": S_BANK, "ifsc": S_IFSC,
            "aadhaar": S_AADHAAR, "phone": S_PHONE, "email": S_EMAIL,
            "dob": S_DOB, "address": S_ADDR,
        })
        for label, method, path, payload in (
            ("POST /compute", "POST", "/api/v2/compute", base_ret),
            ("POST /export/itr-draft", "POST", "/api/v2/export/itr-draft", {"return_data": base_ret}),
            ("POST /export/preview", "POST", "/api/v2/export/preview", {"label": f"Preview {S_PAN}", "return_data": base_ret}),
        ):
            st, rh, txt = self._req(self.port, method, path, payload, ha)
            self.assertEqual(st, 200, msg=label)
            self._assert_no_leak(label, st, rh, txt)

        st, rh, txt = self._req(self.port, "POST", "/api/v2/returns", {"client_id": cid, "label": "S1", "return_data": base_ret}, ha)
        self.assertEqual(st, 201)
        self._assert_no_leak("POST /returns", st, rh, txt)
        rid = json.loads(txt)["saved"]["id"]
        for suffix in ("", "/export?format=json", "/export?format=itr_draft", "/export?format=html"):
            st, rh, txt = self._req(self.port, "GET", f"/api/v2/returns/{rid}{suffix}", headers=ha)
            self.assertEqual(st, 200)
            self._assert_no_leak(f"GET /returns/{rid}{suffix}", st, rh, txt)

        # Error scrubber test (planted PAN and email in invalid status error message)
        st, rh, txt = self._req(self.port, "PATCH", f"/api/v2/clients/{cid}", {"status": f"BAD_{S_PAN}_{S_EMAIL}"}, ha)
        self.assertEqual(st, 422)
        self._assert_no_leak("422 error scrub", st, rh, txt)

        # Reveal negative matrix (H17)
        self.assertEqual(self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid})[0], 401)
        self.assertEqual(self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid}, {"Cookie": ck_a2})[0], 403)
        self.assertEqual(self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid, "password": pw_s}, hs)[0], 403)
        self.assertEqual(self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid}, ha)[0], 403)
        st_badpw, rh_bp, txt_bp = self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid, "password": "Bad" + secrets.token_urlsafe(8)}, ha)
        self.assertEqual(st_badpw, 403)
        self._assert_no_leak("reveal bad pw", st_badpw, rh_bp, txt_bp)
        self.assertEqual(self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid, "password": pw_b}, hb)[0], 404)
        self.assertEqual(self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid, "extra": 1, "password": pw_o}, ha)[0], 422)
        self.assertEqual(self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "aadhaar", "record_id": cid, "password": pw_o}, ha)[0], 422)

        # Positive reveal with step-up password, then reuse within 10-minute window
        st_rv, rh_rv, txt_rv = self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "pan", "record_id": cid, "password": pw_o}, ha)
        self.assertEqual(st_rv, 200)
        self._assert_no_leak("POST /reveal pan", st_rv, rh_rv, txt_rv, allow_clear_sentinels=True)
        self.assertEqual(rh_rv.get("x-contains-personal-data"), "true")
        rv = json.loads(txt_rv)
        self.assertEqual(set(rv.keys()), RESPONSE_SCHEMAS["reveal"])
        self.assertEqual(rv["value"], S_PAN)
        self.assertEqual(rv["expires_in_s"], 30)
        self.assertTrue(rv["one_time"])

        st_em, _, txt_em = self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "email", "record_id": "me"}, ha)
        self.assertEqual(st_em, 200)
        self.assertEqual(json.loads(txt_em)["value"], S_EMAIL)

        # DPDP export headers + masked body + audit check
        self.assertEqual(self._req(self.port, "GET", "/api/v2/me/export")[0], 401)
        self.assertEqual(self._req(self.port, "GET", "/api/v2/me/export", headers=hs)[0], 403)
        st_ex, rh_ex, txt_ex = self._req(self.port, "GET", "/api/v2/me/export", headers=ha)
        self.assertEqual(st_ex, 200)
        self._assert_no_leak("GET /me/export", st_ex, rh_ex, txt_ex)
        self.assertIn("attachment", rh_ex.get("content-disposition", ""))
        self.assertEqual(rh_ex.get("x-contains-personal-data"), "true")
        self.assertEqual(set(json.loads(txt_ex).keys()), RESPONSE_SCHEMAS["dpdp_export"])

        # Audit verify endpoint & direct SQLite audit rows contain ZERO clear sentinels
        st_av, rh_av, txt_av = self._req(self.port, "GET", "/api/v2/audit/verify", headers=ha)
        self.assertEqual(st_av, 200)
        self._assert_no_leak("GET /audit/verify", st_av, rh_av, txt_av)
        self.assertTrue(json.loads(txt_av)["audit"]["ok"])
        conn = sqlite3.connect(self.db_path)
        aud_rows = conn.execute("SELECT action, detail FROM audit_events").fetchall()
        conn.close()
        self.assertTrue(any(a == "pii.reveal" for a, _ in aud_rows))
        self.assertTrue(any(a == "dpdp.export" for a, _ in aud_rows))
        for _a, detail in aud_rows:
            for s in (S_PAN, S_EMAIL, S_STAFF_EMAIL, S_BANK, S_IFSC, S_AADHAAR, S_PHONE):
                self.assertNotIn(s, str(detail))

        # Rate limit on reveal (10/60s already used 2 valid reveals above -> 8 more ok, then 429)
        statuses = [self._req(self.port, "POST", "/api/v2/reveal", {"field_class": "email", "record_id": "me"}, ha)[0] for _ in range(10)]
        self.assertIn(429, statuses)

        # Idle timeout (15 min) invalidates Owner A's session server-side (leave Firm B active)
        conn = sqlite3.connect(self.db_path)
        stale_ms = int(time.time() * 1000) - IDLE_TIMEOUT_MS - 5000
        conn.execute("UPDATE sessions SET last_seen_ms = ? WHERE user_id = (SELECT id FROM users WHERE email_lc = ?)", (stale_ms, S_EMAIL))
        conn.commit()
        conn.close()
        self.assertEqual(self._req(self.port, "GET", "/api/v2/clients", headers=ha)[0], 401)

        # Erase closes schema with no tenant_id
        st_er, rh_er, txt_er = self._req(self.port, "DELETE", "/api/v2/me/erase", headers=hb)
        self.assertEqual(st_er, 200)
        self._assert_no_leak("DELETE /me/erase", st_er, rh_er, txt_er)
        self.assertEqual(set(json.loads(txt_er).keys()), RESPONSE_SCHEMAS["dpdp_erase"])

    def test_insecure_local_cookies_dev_mode(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=10_000, secure_cookies=False)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            st, rh, _ = self._req(port, "POST", "/api/v2/auth/register", {
                "email": S_EMAIL, "password": "Dev#" + secrets.token_urlsafe(8), "display_name": "Dev",
            })
            self.assertEqual(st, 201)
            sc = rh.get("set-cookie", "")
            self.assertTrue(sc.startswith("ac_sid="))
            self.assertNotIn("Secure", sc)
            ck = sc.split(";", 1)[0]
            st_me, _, txt_me = self._req(port, "GET", "/api/v2/auth/me", headers={"Cookie": ck})
            self.assertEqual(st_me, 200)
            self.assertTrue(json.loads(txt_me)["authenticated"])
            self.assertEqual(self._req(port, "POST", "/api/v2/auth/logout", headers={"Cookie": ck, "X-Requested-With": "t"})[0], 200)
            st_after, _, txt_after = self._req(port, "GET", "/api/v2/auth/me", headers={"Cookie": ck})
            self.assertIn(st_after, (200, 401))
            if st_after == 200:
                self.assertFalse(json.loads(txt_after)["authenticated"])
        finally:
            srv.shutdown()
            srv.server_close()
            srv.registry.close()
            srv.store.close()


if __name__ == "__main__":
    unittest.main()
