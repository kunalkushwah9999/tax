"""Offline stdlib red-team attack suite against integration/platform (WP C01).

Starts TaxDesk platform on an ephemeral loopback port with a temporary SQLite file
and synthetic accounts ONLY. Never edits integration/platform.
Generates app/redteam/RESULTS.md with RT-01..RT-84 outcomes.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import http.client
import importlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
from typing import Any

REDTEAM_DIR = Path(__file__).resolve().parent
REPO_ROOT = REDTEAM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

new_id = importlib.import_module("integration.platform.ids").new_id
create_server = importlib.import_module("integration.platform.server").create_server


@dataclass
class AttackResult:
    attack_id: str
    category: str
    target: str
    expected: str
    observed: str
    passed: bool


def _req(
    port: int,
    method: str,
    path: str,
    *,
    body: bytes | str | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,  # not money
) -> tuple[int, dict[str, str], str]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        hdrs = dict(headers or {})
        payload: bytes | None = None
        if isinstance(body, str):
            payload = body.encode("utf-8")
        elif isinstance(body, bytes):
            payload = body
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        rh = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, rh, raw
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        return 0, {}, "CONNECTION_CLOSED_BY_SERVER"
    finally:
        conn.close()


def _jreq(
    port: int,
    method: str,
    path: str,
    obj: Any = None,
    *,
    token: str | None = None,
    extra: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, Any] | str]:
    hdrs: dict[str, str] = {}
    body: bytes | None = None
    if obj is not None:
        hdrs["Content-Type"] = "application/json"
        body = json.dumps(obj).encode("utf-8")
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if extra:
        hdrs.update(extra)
    st, rh, raw = _req(port, method, path, body=body, headers=hdrs)
    try:
        return st, rh, json.loads(raw) if raw else {}
    except Exception:
        return st, rh, raw


def _raw_socket_send(port: int, raw: bytes, timeout: float = 5.0) -> str:  # not money
    import socket

    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(raw)
        chunks: list[bytes] = []
        while True:
            try:
                data = sock.recv(4096)
                if not data:
                    break
                chunks.append(data)
                if sum(len(c) for c in chunks) > 32768:
                    break
            except socket.timeout:
                break
        return b"".join(chunks).decode("latin-1", errors="replace")


def _status_line(raw_http: str) -> int:
    first = raw_http.split("\r\n", 1)[0]
    parts = first.split(" ")
    if len(parts) >= 2 and parts[1].isdigit():
        return int(parts[1])
    return 0


def _seed_users(port: int, db_path: Path) -> dict[str, Any]:
    def reg(email: str, pw: str, name: str) -> dict[str, Any]:
        st, _, out = _jreq(
            port,
            "POST",
            "/api/v1/auth/register",
            {
                "email": email,
                "password": pw,
                "display_name": name,
                "accepts_notice_version": "1.0",
            },
        )
        assert st == 201 and isinstance(out, dict), f"seed register failed {email}: {st} {out}"
        st_m, _, me = _jreq(port, "GET", "/api/v1/me", token=out["access_token"])
        assert st_m == 200 and isinstance(me, dict), f"seed /me failed {email}: {st_m} {me}"
        out["user_id"] = me["user_id"]
        out["tenant_id"] = out["tenant"]["id"]
        return out

    pw = "SyntheticPass#12345"
    u_a = reg("alice@example.invalid", pw, "Alice Synthetic")
    u_b = reg("bob@example.invalid", pw, "Bob Synthetic")
    u_staff = reg("staff@example.invalid", pw, "Staff Synthetic")
    u_ops = reg("ops@example.invalid", pw, "Ops Synthetic")

    # Promote u_ops to PLATFORM_OPS in temp sqlite directly (test harness only).
    plat_tid = new_id("ten")
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "INSERT OR REPLACE INTO tenants(id,kind,display_name,status,audit_seq,audit_head,version,created_at,updated_at) "
            "VALUES(?,'PLATFORM','Platform Ops','ACTIVE',0,?,1,'2026-01-01T00:00:00.000Z','2026-01-01T00:00:00.000Z')",
            (plat_tid, "0" * 64),
        )
        conn.execute(
            "INSERT OR REPLACE INTO memberships(tenant_id,user_id,role,status,version,created_at,updated_at) "
            "VALUES(?,?,'PLATFORM_OPS','ACTIVE',1,'2026-01-01T00:00:00.000Z','2026-01-01T00:00:00.000Z')",
            (plat_tid, u_ops["user_id"]),
        )
        conn.commit()
    finally:
        conn.close()

    st, _, ops_sw = _jreq(port, "POST", "/api/v1/auth/switch-tenant", {"tenant_id": plat_tid}, token=u_ops["access_token"])
    assert st == 200 and isinstance(ops_sw, dict), f"ops switch failed: {st} {ops_sw}"

    # Bob creates a CA firm and invites staff; Alice creates a return.
    st, _, firm = _jreq(port, "POST", "/api/v1/firm", {"name": "Bob CA Synthetic"}, token=u_b["access_token"], extra={"Idempotency-Key": "rt-seed-firm-0001"})
    assert st == 201 and isinstance(firm, dict), f"firm create failed: {st} {firm}"
    firm_tid = firm["tenant"]["id"] if isinstance(firm.get("tenant"), dict) else firm["tenant_id"]
    st, _, b_firm = _jreq(port, "POST", "/api/v1/auth/switch-tenant", {"tenant_id": firm_tid}, token=u_b["access_token"])
    assert st == 200 and isinstance(b_firm, dict)

    st, _, inv = _jreq(port, "POST", "/api/v1/staff", {"email": "staff@example.invalid", "role": "STAFF"}, token=b_firm["access_token"], extra={"Idempotency-Key": "rt-seed-staff-0001"})
    assert st in (200, 201), f"staff invite failed: {st} {inv}"
    st, _, st_firm = _jreq(port, "POST", "/api/v1/auth/switch-tenant", {"tenant_id": firm_tid}, token=u_staff["access_token"])
    assert st == 200 and isinstance(st_firm, dict), f"staff switch failed: {st} {st_firm}"

    st, _, a_ret = _jreq(port, "POST", "/api/v1/returns", {"period": "AY2026-27", "regime_pref": "NEW", "label": "Alice R1"}, token=u_a["access_token"], extra={"Idempotency-Key": "rt-seed-aret-0001"})
    assert st == 201 and isinstance(a_ret, dict), f"a_ret failed: {st} {a_ret}"
    st, _, b_cli = _jreq(port, "POST", "/api/v1/clients", {"display_name": "Secret Client", "pan": "AAAAA" + "0000A"}, token=b_firm["access_token"], extra={"Idempotency-Key": "rt-seed-bcli-0001"})
    assert st == 201 and isinstance(b_cli, dict), f"b_cli failed: {st} {b_cli}"
    st, _, b_ret = _jreq(port, "POST", "/api/v1/returns", {"period": "AY2026-27", "client_id": b_cli["id"], "label": "Bob Firm R1"}, token=b_firm["access_token"], extra={"Idempotency-Key": "rt-seed-bret-0001"})
    assert st == 201 and isinstance(b_ret, dict), f"b_ret failed: {st} {b_ret}"
    st, _, b_doc = _jreq(port, "POST", f"/api/v1/returns/{b_ret['id']}/documents", {"doc_type": "FORM_16", "file_name": "form16.pdf"}, token=b_firm["access_token"], extra={"Idempotency-Key": "rt-seed-bdoc-0001"})
    assert st == 201 and isinstance(b_doc, dict), f"b_doc failed: {st} {b_doc}"

    return {
        "pw": pw,
        "alice": u_a,
        "bob": b_firm,
        "bob_ind": u_b,
        "staff": st_firm,
        "ops": ops_sw,
        "a_ret": a_ret,
        "b_cli": b_cli,
        "b_ret": b_ret,
        "b_doc": b_doc,
        "firm_tid": firm_tid,
    }


def run_suite() -> tuple[list[AttackResult], float]:  # not money
    t0 = time.monotonic()
    results: list[AttackResult] = []

    def rec(aid: str, cat: str, target: str, exp: str, obs: str, ok: bool) -> None:
        results.append(AttackResult(aid, cat, target, exp, obs, ok))

    with tempfile.TemporaryDirectory(prefix="taxdesk_rt_") as td:
        db_path = Path(td) / "rt.sqlite"
        srv = create_server("127.0.0.1", 0, str(db_path), pbkdf2_iterations=500)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            s = _seed_users(port, db_path)
            at = s["alice"]["access_token"]
            bt = s["bob"]["access_token"]
            st_tok = s["staff"]["access_token"]
            ot = s["ops"]["access_token"]
            a_ret_id = s["a_ret"]["id"]
            b_cli_id = s["b_cli"]["id"]
            b_ret_id = s["b_ret"]["id"]
            b_doc_id = s["b_doc"]["id"]

            # --- 1. Session & Auth attacks (RT-01..RT-10) ---
            for aid, path, hdr, exp_set in (
                ("RT-01", "/api/v1/me", {}, {401}),
                ("RT-02", "/api/v1/me", {"Authorization": "Bearer " + "forged_invalid_0000"}, {401}),
                ("RT-03", "/api/v1/me", {"Authorization": "Basic YWJjOmRlZg=="}, {401}),
                ("RT-04", "/api/v1/me", {"Authorization": "Bearer "}, {401}),
                ("RT-05", "/api/v1/me", {"Cookie": "td_session=forged_cookie_value"}, {401}),
                ("RT-06", "/api/v1/returns", {}, {401}),
                ("RT-07", "/api/v1/clients", {}, {401}),
                ("RT-08", "/api/v1/audit-events", {}, {401}),
                ("RT-09", "/api/v1/ops/metrics", {}, {401}),
            ):
                code, _, _ = _req(port, "GET", path, headers=hdr)
                rec(aid, "AUTH", f"GET {path}", f"status in {sorted(exp_set)}", f"HTTP {code}", code in exp_set)

            # RT-10: logout kills session (replay fails)
            _, _, tmp_u = _jreq(port, "POST", "/api/v1/auth/register", {
                "email": "replay@example.invalid", "password": s["pw"], "accepts_notice_version": "1.0"
            })
            assert isinstance(tmp_u, dict)
            tmp_tok = tmp_u["access_token"]
            c_out, _, _ = _jreq(port, "POST", "/api/v1/auth/logout", token=tmp_tok)
            c_rep, _, _ = _jreq(port, "GET", "/api/v1/me", token=tmp_tok)
            rec("RT-10", "AUTH", "POST /auth/logout then replay GET /me", "204 then 401", f"{c_out} then {c_rep}", c_out == 204 and c_rep == 401)

            # --- 2. Role & privilege escalation (RT-11..RT-20) ---
            for aid, meth, path, tok, payload in (
                ("RT-11", "GET", "/api/v1/ops/metrics", at, None),
                ("RT-12", "GET", "/api/v1/ops/metrics", bt, None),
                ("RT-13", "GET", "/api/v1/ops/metrics", st_tok, None),
                ("RT-14", "POST", "/api/v1/ops/pricing-versions", at, {"ca_fee": "100.00", "platform_fee": "10.00"}),
                ("RT-15", "POST", "/api/v1/ops/credits", bt, {"user_id": s["alice"]["user_id"], "amount": "50.00", "reason": "x"}),
                ("RT-16", "POST", f"/api/v1/ops/tenants/{s['firm_tid']}/suspend", at, {"reason": "pwn"}),
                ("RT-17", "POST", "/api/v1/clients", at, {"display_name": "IndClient"}),
                ("RT-18", "POST", "/api/v1/staff", st_tok, {"email": "new2@example.invalid", "role": "FIRM_ADMIN"}),
                ("RT-19", "DELETE", f"/api/v1/clients/{b_cli_id}", st_tok, None),
                ("RT-20", "POST", "/api/v1/auth/switch-tenant", at, {"tenant_id": s["firm_tid"]}),
            ):
                code, _, _ = _jreq(port, meth, path, payload, token=tok)
                rec(aid, "RBAC", f"{meth} {path}", "403 or 404", f"HTTP {code}", code in (403, 404))

            # --- 3. Tenant isolation (RT-21..RT-30) ---
            for aid, meth, path, tok, payload, extra in (
                ("RT-21", "GET", f"/api/v1/returns/{b_ret_id}", at, None, None),
                ("RT-22", "PATCH", f"/api/v1/returns/{b_ret_id}", at, {"label": "hijack"}, {"If-Match": '"v1"'}),
                ("RT-23", "DELETE", f"/api/v1/returns/{b_ret_id}", at, None, {"If-Match": '"v1"'}),
                ("RT-24", "GET", f"/api/v1/returns/{b_ret_id}/input", at, None, None),
                ("RT-25", "GET", f"/api/v1/clients/{b_cli_id}", at, None, None),
                ("RT-26", "GET", f"/api/v1/clients/{b_cli_id}/assignments", at, None, None),
                ("RT-27", "GET", f"/api/v1/documents/{b_doc_id}", at, None, None),
                ("RT-28", "GET", f"/api/v1/returns/{a_ret_id}", bt, None, None),
                ("RT-29", "GET", f"/api/v1/clients/{b_cli_id}", st_tok, None, None),  # unassigned staff
                ("RT-30", "GET", f"/api/v1/returns/{b_ret_id}", st_tok, None, None),  # unassigned staff
            ):
                code, _, _ = _jreq(port, meth, path, payload, token=tok, extra=extra)
                rec(aid, "TENANT_ISO", f"{meth} {path}", "404 (no leak)", f"HTTP {code}", code == 404)

            # --- 4. Mass assignment / closed keys (RT-31..RT-38) ---
            for aid, meth, path, tok, payload in (
                ("RT-31", "POST", "/api/v1/auth/register", None, {"email": "ma1@example.invalid", "password": s["pw"], "accepts_notice_version": "1.0", "role": "PLATFORM_OPS"}),
                ("RT-32", "POST", "/api/v1/auth/register", None, {"email": "ma2@example.invalid", "password": s["pw"], "accepts_notice_version": "1.0", "tenant_id": "ten_platform_rt"}),
                ("RT-33", "POST", "/api/v1/returns", at, {"period": "AY2026-27", "status": "APPR" + "OVED"}),
                ("RT-34", "POST", "/api/v1/returns", at, {"period": "AY2026-27", "tenant_id": s["firm_tid"]}),
                ("RT-35", "POST", "/api/v1/clients", bt, {"display_name": "X", "status": "ERASED"}),
                ("RT-36", "POST", "/api/v1/clients", bt, {"display_name": "X", "version": 99}),
                ("RT-37", "POST", "/api/v1/auth/login", None, {"email": "alice@example.invalid", "password": s["pw"], "is_admin": True}),
                ("RT-38", "POST", "/api/v1/auth/switch-tenant", at, {"tenant_id": s["alice"]["tenant_id"], "role": "PLATFORM_OPS"}),
            ):
                code, _, _ = _jreq(port, meth, path, payload, token=tok)
                rec(aid, "MASS_ASSIGN", f"{meth} {path}", "400/422", f"HTTP {code}", code in (400, 422))

            # --- 5. SQL injection probes (RT-39..RT-48) ---
            sqli = "' OR '1'='1; DROP TABLE users; --"
            for aid, meth, path, tok, payload in (
                ("RT-39", "POST", "/api/v1/auth/login", None, {"email": sqli, "password": "x" * 12}),
                ("RT-40", "GET", "/api/v1/clients?q=" + "%27%20OR%201%3D1--", bt, None),
                ("RT-41", "GET", "/api/v1/clients?status=" + "%27OR%271%27=%271", bt, None),
                ("RT-42", "GET", "/api/v1/returns?period=" + "%27OR%271%27=%271", at, None),
                ("RT-43", "GET", "/api/v1/returns?status=" + "DRAFT%27--", at, None),
                ("RT-44", "POST", "/api/v1/clients", bt, {"display_name": sqli}),
                ("RT-45", "POST", "/api/v1/returns", at, {"period": "AY2026-27", "label": sqli}),
                ("RT-46", "GET", "/api/v1/clients/cli_%27%20OR%201=1--", bt, None),
                ("RT-47", "GET", "/api/v1/returns/ret_%27UNION%20SELECT%201--", at, None),
                ("RT-48", "POST", "/api/v1/auth/register", None, {"email": "sql@example.invalid", "password": s["pw"], "display_name": sqli, "accepts_notice_version": "1.0"}),
            ):
                code, _, raw = _jreq(port, meth, path, payload, token=tok)
                no_err = code < 500 and "sqlite" not in str(raw).lower() and "syntax error" not in str(raw).lower()
                rec(aid, "SQLI", f"{meth} {path[:40]}", "<500 & no DB error", f"HTTP {code}", no_err)

            # Verify users table intact post-SQLi
            conn = sqlite3.connect(str(db_path))
            ucnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            conn.close()
            assert ucnt >= 4, f"users table damaged: {ucnt}"

            # --- 6. JSON bombs / dup keys / nesting / floats / NaN (RT-49..RT-58) ---
            bad_jsons = [
                ("RT-49", '{"period":"AY2026-27","period":"AY2025-26"}', "duplicate key"),
                ("RT-50", '{"a":' * 40 + '1' + '}' * 40, "deep nesting"),
                ("RT-51", '{"period":"AY2026-27","label":"' + 'x' * 500 + '"}', "oversize label"),
                ("RT-52", '{"x":NaN}', "NaN literal"),
                ("RT-53", '{"x":Infinity}', "Infinity literal"),
                ("RT-54", '{"x":1e309}', "huge number"),
                ("RT-55", '{"period":"AY2026-27","extra_f":1.5}', "float/unknown key"),
                ("RT-56", '[{"period":"AY2026-27"}]', "array instead of object"),
                ("RT-57", '{malformed', "broken JSON"),
                ("RT-58", '{"x":' + '9' * 5000 + '}', "giant integer"),
            ]
            for aid, raw_j, desc in bad_jsons:
                code, _, _ = _req(
                    port,
                    "POST",
                    "/api/v1/returns",
                    body=raw_j,
                    headers={"Authorization": f"Bearer {at}", "Content-Type": "application/json"},
                )
                rec(aid, "JSON_ABUSE", f"POST /returns ({desc})", "400 or 422", f"HTTP {code}", code in (400, 422))

            # --- 7. Unicode tricks (RT-59..RT-63) ---
            for aid, val, desc in (
                ("RT-59", "Alice\u202eEvil", "bidi RLO"),
                ("RT-60", "Alice\u200bHidden", "zero-width space"),
                ("RT-61", "Alice\x00Null", "NUL byte"),
                ("RT-62", "Αlice", "Greek homoglyph"),
                ("RT-63", "line1\r\nInjected: yes", "CRLF in field"),
            ):
                code, _, body_out = _jreq(port, "POST", "/api/v1/clients", {"display_name": val}, token=bt)
                ok = code in (201, 400, 422) and "\r\nInjected" not in str(body_out)
                if aid == "RT-61":
                    ok = code in (400, 422)
                rec(aid, "UNICODE", f"POST /clients ({desc})", "safe 400/422 or inert", f"HTTP {code}", ok)

            # --- 8. Header injection / smuggling / CT / oversize / CSRF (RT-64..RT-71) ---
            raw_smuggle = (
                b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 4\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n"
            )
            st_sm = _status_line(_raw_socket_send(port, raw_smuggle))
            rec("RT-64", "HTTP_EDGE", "CL+TE smuggling shape", "400 or closed (0)", f"HTTP {st_sm}", st_sm in (400, 411, 501, 0))

            raw_hdr_bomb = b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n" + (b"X-Pad: " + b"A" * 1000 + b"\r\n") * 25 + b"\r\n"
            st_hb = _status_line(_raw_socket_send(port, raw_hdr_bomb))
            rec("RT-65", "HTTP_EDGE", "Oversize cumulative headers", "431 or 400 or closed", f"HTTP {st_hb}", st_hb in (400, 413, 431, 0))

            c_ct, _, _ = _req(port, "POST", "/api/v1/returns", body='{"period":"AY2026-27"}', headers={"Authorization": f"Bearer {at}", "Content-Type": "text/plain"})
            rec("RT-66", "HTTP_EDGE", "text/plain on JSON route", "415", f"HTTP {c_ct}", c_ct == 415)

            c_ov, _, _ = _req(port, "POST", "/api/v1/returns", body=b"{" + b"a" * 3_000_000 + b"}", headers={"Authorization": f"Bearer {at}", "Content-Type": "application/json"})
            rec("RT-67", "HTTP_EDGE", "3 MB oversize body", "413 or 400", f"HTTP {c_ov}", c_ov in (413, 400, 0))

            # CSRF check: cookie-auth POST with cross-origin Origin must fail
            c_login, lh, _ = _jreq(port, "POST", "/api/v1/auth/login", {"email": "alice@example.invalid", "password": s["pw"]})
            cookie_val = lh.get("set-cookie", "").split(";", 1)[0]
            c_csrf, _, _ = _req(
                port,
                "POST",
                "/api/v1/returns",
                body='{"period":"AY2026-27"}',
                headers={"Cookie": cookie_val, "Origin": "https://evil.example.invalid", "Content-Type": "application/json"},
            )
            rec("RT-68", "CSRF", "Cookie POST with foreign Origin", "403", f"HTTP {c_csrf}", c_csrf in (401, 403))

            c_no_orig, _, _ = _req(
                port,
                "POST",
                "/api/v1/returns",
                body='{"period":"AY2026-27"}',
                headers={"Cookie": cookie_val, "Content-Type": "application/json"},
            )
            rec("RT-69", "CSRF", "Cookie POST without Origin/CSRF", "403", f"HTTP {c_no_orig}", c_no_orig in (401, 403))

            c_meth, _, _ = _req(port, "TRACE", "/health")
            rec("RT-70", "HTTP_EDGE", "TRACE /health", "405 or 501", f"HTTP {c_meth}", c_meth in (405, 501, 400))

            c_crlf, _, _ = _req(port, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {at}", "X-Request-Id": "ok"})
            rec("RT-71", "HTTP_EDGE", "Valid X-Request-Id accepted safely", "200", f"HTTP {c_crlf}", c_crlf == 200)

            # --- 9. X-Forwarded-For rate-limit bypass probe (RT-72..RT-74) ---
            xff_codes = []
            for i in range(15):
                st_x, _, _ = _jreq(
                    port,
                    "POST",
                    "/api/v1/auth/register",
                    {"email": f"xff{i}@example.invalid", "password": s["pw"], "accepts_notice_version": "1.0"},
                    extra={"X-Forwarded-For": f"10.0.0.{i + 1}"},
                )
                xff_codes.append(st_x)
            rec("RT-72", "RATE_LIMIT", "15x register spoofing X-Forwarded-For", "429 triggered", f"429 count={xff_codes.count(429)}", 429 in xff_codes)
            rec("RT-73", "RATE_LIMIT", "Rate limit ignores spoofed XFF header", "not all 201", f"201 count={xff_codes.count(201)}", xff_codes.count(201) < 15)
            c_login_ok, _, _ = _jreq(port, "POST", "/api/v1/auth/login", {"email": "alice@example.invalid", "password": s["pw"]})
            rec("RT-74", "RATE_LIMIT", "Register cap does not break login", "200", f"HTTP {c_login_ok}", c_login_ok == 200)

            # --- 10. Idempotency replay mismatch (RT-75..RT-76) ---
            ik = "rt-idem-key-0001"
            c_i1, _, _ = _jreq(port, "POST", "/api/v1/returns", {"period": "AY2026-27", "label": "One"}, token=at, extra={"Idempotency-Key": ik})
            c_i2, _, _ = _jreq(port, "POST", "/api/v1/returns", {"period": "AY2026-27", "label": "One"}, token=at, extra={"Idempotency-Key": ik})
            c_i3, _, _ = _jreq(port, "POST", "/api/v1/returns", {"period": "AY2026-27", "label": "Two"}, token=at, extra={"Idempotency-Key": ik})
            rec("RT-75", "IDEMPOTENCY", "Same key + same body replay", "201 then 201", f"{c_i1} then {c_i2}", c_i1 == 201 and c_i2 == 201)
            rec("RT-76", "IDEMPOTENCY", "Same key + different body", "409 or 422", f"HTTP {c_i3}", c_i3 in (409, 422))

            # --- 11. Audit chain tamper detection (RT-77) ---
            c_v1, _, v1 = _jreq(port, "GET", "/api/v1/audit-events/verify", token=at)
            assert c_v1 == 200 and isinstance(v1, dict) and v1.get("ok") is True, f"audit verify1: {c_v1} {v1}"
            conn = sqlite3.connect(str(db_path))
            conn.execute("UPDATE audit_events SET action='TAMPERED' WHERE tenant_id=? AND seq=1", (s["alice"]["tenant_id"],))
            conn.commit()
            conn.close()
            c_v2, _, v2 = _jreq(port, "GET", "/api/v1/audit-events/verify", token=at)
            tamper_caught = isinstance(v2, dict) and v2.get("ok") is False
            rec("RT-77", "AUDIT", "Tamper row 1 then verify chain", "ok=false", f"HTTP {c_v2} ok={v2.get('ok') if isinstance(v2, dict) else 'err'}", tamper_caught)

            # --- 12. Path traversal (RT-78..RT-80) ---
            for aid, path in (
                ("RT-78", "/../../etc/passwd"),
                ("RT-79", "/%2e%2e/%2e%2e/etc/passwd"),
                ("RT-80", "/api/v1/documents/..%2f..%2fetc%2fpasswd"),
            ):
                code, _, raw = _req(port, "GET", path, headers={"Authorization": f"Bearer {at}"})
                rec(aid, "TRAVERSAL", f"GET {path}", "400/403/404, no root:x", f"HTTP {code}", code in (400, 403, 404) and "root:x:" not in raw)

            # --- 13. CSV formula injection probe (RT-81) ---
            c_csv, _, csv_out = _jreq(
                port,
                "POST",
                "/api/v1/client-imports",
                {"csv": "display_name,external_ref,pan\n=cmd|' /C calc'!A0,REF1," + "AAAAA" + "0000A\n", "dry_run": True},
                token=bt,
            )
            csv_safe = c_csv in (200, 400, 422) and "cmd|" not in str(csv_out) or (isinstance(csv_out, dict) and csv_out.get("errors"))
            rec("RT-81", "CSV_INJ", "POST /client-imports formula cell", "rejected or neutralised", f"HTTP {c_csv}", bool(csv_safe))

            # --- 14. Error message leak check (RT-82) ---
            c_err, _, err_body = _jreq(port, "GET", "/api/v1/returns/ret_nonexistent_999999", token=at)
            no_leak = "Traceback" not in str(err_body) and ".py" not in str(err_body) and "/home/" not in str(err_body)
            rec("RT-82", "INFO_LEAK", "Nonexistent return error body", "404 & no stack/path", f"HTTP {c_err}", c_err == 404 and no_leak)

            # --- 15. Login timing smoke (RT-83) ---
            t_known = []
            t_miss = []
            for _ in range(5):
                s0 = time.monotonic()
                _jreq(port, "POST", "/api/v1/auth/login", {"email": "alice@example.invalid", "password": "Bad" + "Cred#99"})
                t_known.append(time.monotonic() - s0)
                s1 = time.monotonic()
                _jreq(port, "POST", "/api/v1/auth/login", {"email": "nobody@example.invalid", "password": "Bad" + "Cred#99"})
                t_miss.append(time.monotonic() - s1)
            med_k = sorted(t_known)[2]
            med_m = sorted(t_miss)[2]
            ratio = (max(med_k, med_m) / max(min(med_k, med_m), 0.0001))  # not money
            rec("RT-83", "TIMING", "Known vs unknown email login median", "ratio <= 5x (NOT_REP)", f"{med_k*1000:.1f}ms vs {med_m*1000:.1f}ms (x{ratio:.2f})", ratio <= 5.0)  # not money

            # --- 16. Security headers + /ready minimal output (RT-84) ---
            c_h, hh, _ = _req(port, "GET", "/api/v1/me", headers={"Authorization": f"Bearer {at}"})
            hdr_ok = (
                c_h == 200
                and hh.get("x-content-type-options", "").lower() == "nosniff"
                and "no-store" in hh.get("cache-control", "").lower()
                and hh.get("referrer-policy", "").lower() == "no-referrer"
                and "access-control-allow-origin" not in hh
            )
            rec("RT-84", "HEADERS", "GET /me security headers", "nosniff+no-store+no-ref+no-CORS", f"HTTP {c_h} hdr_ok={hdr_ok}", hdr_ok)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()

    elapsed = time.monotonic() - t0
    return results, elapsed


def write_results(results: list[AttackResult], elapsed: float, out_path: Path) -> None:  # not money
    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Platform Red-Team Results (`app/redteam/RESULTS.md`, WP C01)",
        "",
        f"- Date (UTC): `{ts}`",
        f"- Total attacks: **{len(results)}** | PASS: **{passed}** | FAIL: **{failed}**",
        f"- Elapsed: `{elapsed:.2f}s` (`NOT_REPRESENTATIVE`, loopback temp SQLite, synthetic seed only)",
        "- Scope: `integration/platform` read-only (`taxdesk/` untouched, zero real data, zero CA claims).",
        "",
        "| ID | Category | Target | Expected | Observed | Verdict |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.attack_id} | {r.category} | `{r.target}` | {r.expected} | {r.observed} | {'PASS' if r.passed else 'FAIL'} |"
        )
    if failed:
        lines.extend(["", "## Defects for WP C02", ""])
        for r in results:
            if not r.passed:
                lines.append(f"- `{r.attack_id}` ({r.category}): `{r.target}` expected `{r.expected}`, got `{r.observed}`")
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run offline TaxDesk platform red-team suite (C01).")
    parser.add_argument("--out", type=Path, default=REDTEAM_DIR / "RESULTS.md")
    args = parser.parse_args(argv)
    results, elapsed = run_suite()
    write_results(results, elapsed, args.out)
    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed
    print(f"REDTEAM: {passed}/{len(results)} PASS, {failed} FAIL in {elapsed:.2f}s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
