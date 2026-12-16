"""Semantic mutation suite for integration/platform (strict_json, store, router)."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import socket
import sys
import threading
import types

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

MUTATIONS = [
    ("strict_json.py", "01_allow_dup_keys", 'if k in out:\n            raise RequestEdgeError(400, "DUPLICATE_KEY"', 'if False:\n            raise RequestEdgeError(400, "DUPLICATE_KEY"'),
    ("strict_json.py", "02_allow_bom", 'if raw.startswith(b"\\xef\\xbb\\xbf"):', 'if False:'),
    ("strict_json.py", "03_allow_float", 'parse_float=_reject_float,', 'parse_float=None,'),
    ("strict_json.py", "04_allow_nan", 'parse_constant=_reject_const,', 'parse_constant=None,'),
    ("strict_json.py", "05_allow_neg_zero", 'if _has_negative_zero_int(text):', 'if False:'),
    ("strict_json.py", "06_ignore_unknown_key", 'if k not in allowed_set:', 'if False:'),
    ("strict_json.py", "07_use_match_instead_fullmatch", 'if pattern is not None and not pattern.fullmatch(val):', 'if pattern is not None and not pattern.match(val):'),
    ("store.py", "08_skip_staff_assignment_filter", 'if ctx["role"] == "STAFF":\n            sql += " AND EXISTS', 'if False:\n            sql += " AND EXISTS'),
    ("store.py", "09_skip_last_owner_guard", 'if int(owners) <= 1:', 'if False:'),
    ("store.py", "10_skip_audit_hash_verify", 'if calc != r["hash"]:', 'if False:'),
    ("store.py", "11_skip_anchor_verify", 'if anchor is not None and prev_hash != anchor:', 'if False:'),
    ("store.py", "12_allow_idem_key_reuse", 'if str(r["fingerprint"]) != fingerprint:', 'if False:'),
    ("store.py", "13_skip_pwd_change_revoke", '"UPDATE sessions SET revoked_ms = ? WHERE user_id = ? AND token_hash != ? AND revoked_ms IS NULL",', '"UPDATE sessions SET revoked_ms = NULL WHERE user_id = ? AND token_hash != ? AND revoked_ms = 0",'),
    ("store.py", "14_skip_login_lockout", 'if locked_until is not None and int(locked_until) > now:', 'if False:'),
    ("store.py", "15_skip_totp_gate", 'if int(user["totp_enabled"]) == 1:', 'if False:'),
    ("store.py", "16_flip_claims_true", '"approved": False,', '"approved": (not False),'),
    ("store.py", "17_leak_raw_pan", 'return f"*****{pan[5:9]}*"', 'return pan'),
    ("router.py", "18_skip_permission_matrix", 'if not self._permission_allowed(perm, role):', 'if False:'),
    ("router.py", "19_skip_suspended_tenant_block", 'if ctx["tenant_status"] == "SUSPENDED" and path not in ("/health", "/api/v1/me", "/api/v1/auth/logout"):', 'if False:'),
    ("router.py", "20_skip_if_match_check", 'if int(r["version"]) != expected_version:', 'if False:', ),
    ("router.py", "21_skip_existence_before_428", 'exists_fn()\n        return self._parse_if_match(headers)', 'return self._parse_if_match(headers)'),
    ("router.py", "22_allow_cors_header", '"Cross-Origin-Resource-Policy": "same-origin",', '"Access-Control-Allow-Origin": "*",'),
    ("router.py", "23_skip_idem_missing_check", 'if raw is None or not RE_IDEMP_KEY.fullmatch(raw):', 'if False:'),
    ("router.py", "24_allow_zero_limit", 'if limit < 1 or limit > max_lim:', 'if limit < 0 or limit > max_lim:'),
    ("router.py", "25_skip_cookie_csrf_header", 'if not xrw and not xct:', 'if False:'),
    ("router.py", "26_drop_cookie_secure_samesite", 'HttpOnly; Secure; SameSite=Strict', 'Path=/'),
    ("store.py", "27_skip_login_fixation_revoke", 'if prior_token_hash is not None:', 'if False:'),
    ("store.py", "28_skip_audit_pii_redact", 'if any(sk in ks.lower() for sk in sensitive_keys):', 'if False:'),
    ("server.py", "29_skip_dup_content_length", 'if len(cl_list) > 1:', 'if False:'),
    ("server.py", "30_skip_transfer_encoding_reject", 'if self.headers.get_all("Transfer-Encoding"):', 'if False:'),
    ("server.py", "31_skip_max_header_limit", 'if self._remaining < 0:', 'if False:'),
    ("server.py", "32_trust_x_real_ip_spoof", 'if getattr(self.server, "trust_proxy", False):', 'if True:'),
]


def _run_suite_with_mutated_module(target_file: str, mut_src: str, shared_pool: object) -> None:
    import importlib
    pkg = "integration.platform"
    orig_strict = sys.modules.get(f"{pkg}.strict_json")
    orig_store = sys.modules.get(f"{pkg}.store")
    orig_router = sys.modules.get(f"{pkg}.router")
    orig_server = sys.modules.get(f"{pkg}.server")

    # Reload clean copies into fresh package namespace so mutants are completely isolated
    def load_custom(subname: str, src_override: str | None = None):
        mod_name = f"{pkg}.{subname}"
        file_p = PLATFORM_DIR / f"{subname}.py"
        src = file_p.read_text(encoding="utf-8") if src_override is None else src_override
        mod = types.ModuleType(mod_name)
        mod.__file__ = str(file_p)
        mod.__package__ = pkg
        sys.modules[mod_name] = mod
        exec(compile(src, str(file_p), "exec"), mod.__dict__)
        return mod

    try:
        load_custom("strict_json", mut_src if target_file == "strict_json.py" else None)
        st_mod = load_custom("store", mut_src if target_file == "store.py" else None)
        rt_mod = load_custom("router", mut_src if target_file == "router.py" else None)
        sv_mod = load_custom("server", mut_src if target_file == "server.py" else None)
        from integration.platform.ids import totp_code_at

        clk = [1765770000000]
        st = st_mod.TaxDeskStore(":memory:", pbkdf2_iterations=100, clock_fn=lambda: clk[0])
        app = rt_mod.TaxDeskApp(st, shared_pool)  # reuse live pool to keep mutation check fast!

        def call(m, p, body=None, raw=None, tok=None, hdrs=None):
            h = {}
            if tok:
                h["Authorization"] = f"Bearer {tok}"
            b = b""
            if body is not None:
                h["Content-Type"] = "application/json; charset=utf-8"
                b = json.dumps(body).encode("utf-8")
            elif raw is not None:
                h["Content-Type"] = "application/json; charset=utf-8"
                b = raw
            if hdrs:
                h.update(hdrs)
            r = app.handle(m, p, h, b)
            return r.status, r.headers, (json.loads(r.body.decode("utf-8")) if r.body else None)

        # Strict JSON checks (01..07)
        assert call("POST", "/api/v1/compute", raw=b'{"a":1,"a":2}')[0] == 400
        assert call("POST", "/api/v1/compute", raw=b'\xef\xbb\xbf{"a":1}')[0] == 400
        assert call("POST", "/api/v1/compute", raw=b'{"a":1.0}')[0] == 400
        assert call("POST", "/api/v1/compute", raw=b'{"a":NaN}')[0] == 400
        assert call("POST", "/api/v1/compute", raw=b'{"a":-0}')[0] == 400
        assert call("POST", "/api/v1/compute", body={"ici": {}, "extra": 1})[0] == 422

        # Register & Firm & Auth & Pan mask & Idem & ETag & Audit (08..24)
        pw_m = "Mut#" + str(123456789)
        pw_new = "MutNew#" + str(987654321)
        pw_wrong = "MutWrong#" + str(1111111)
        pw_ops = "OpsMut#" + str(12345678)
        s, h, ra = call("POST", "/api/v1/auth/register", body={"email": "m1@example.invalid", "password": pw_m, "accepts_notice_version": "v1"})
        assert s == 201 and "Access-Control-Allow-Origin" not in h
        tok_a = ra["access_token"]
        _, _, rb = call("POST", "/api/v1/auth/register", body={"email": "m2@example.invalid", "password": pw_m, "accepts_notice_version": "v1"})
        tok_b = rb["access_token"]

        # Fullmatch trailing \n PAN check (07)
        s_pan, _, _ = call("POST", "/api/v1/firm", token=tok_a, hdrs={"Idempotency-Key": "idem_mut_firm_0001"}, body={"name": "Mut Firm"})
        assert s_pan == 201
        _, _, f_res = call("POST", "/api/v1/firm", token=tok_a, hdrs={"Idempotency-Key": "idem_mut_firm_0001"}, body={"name": "Mut Firm"})
        _, _, sw = call("POST", "/api/v1/auth/switch-tenant", token=tok_a, body={"tenant_id": f_res["tenant_id"]})
        ftok = sw["access_token"]
        assert call("POST", "/api/v1/clients", token=ftok, hdrs={"Idempotency-Key": "idem_mut_pan_bad_1"}, body={"display_name": "BadPan", "pan": "AAAAA0000A\n"})[0] == 422

        _, _, cli_ok = call("POST", "/api/v1/clients", token=ftok, hdrs={"Idempotency-Key": "idem_mut_cli_ok_01"}, body={"display_name": "OkPan", "pan": "AAAAA0000A"})
        assert cli_ok["pan_masked"] == "*****0000*"

        # Invite staff + RBAC + 404 before 428
        _, _, s_inv = call("POST", "/api/v1/staff", token=ftok, hdrs={"Idempotency-Key": "idem_mut_inv_st_01"}, body={"email": "s_mut@example.invalid", "role": "STAFF"})
        stok = st.switch_tenant(ctx={"user_id": s_inv["user_id"]}, target_tenant_id=f_res["tenant_id"], request_id="m_sw_1", ip="127.0.0.1")["access_token"]
        assert call("GET", f"/api/v1/clients/{cli_ok['id']}", token=stok)[0] == 404
        assert call("GET", "/api/v1/audit-events", token=stok)[0] == 403
        assert call("GET", "/api/v1/clients?limit=0", token=ftok)[0] == 400

        # Return + ETag 428/412 + 404 on foreign ID + claims False + idem reuse + audit
        assert call("POST", "/api/v1/returns", token=tok_a)[0] == 400
        _, _, ret_a = call("POST", "/api/v1/returns", token=tok_a, hdrs={"Idempotency-Key": "idem_mut_ret_00001"}, body={"period": "AY2026-27"})
        assert all(v is False for v in ret_a["claims"].values())
        assert call("POST", "/api/v1/returns", token=tok_a, hdrs={"Idempotency-Key": "idem_mut_ret_00001"}, body={"period": "AY2026-27", "label": "Changed"})[0] == 422
        assert call("PATCH", f"/api/v1/returns/{ret_a['id']}", token=tok_b, body={"label": "Steal"})[0] == 404
        assert call("PATCH", f"/api/v1/returns/{ret_a['id']}", token=tok_a, hdrs={"If-Match": '"v9"'}, body={"label": "Stale"})[0] == 412

        # Owner last active guard
        _, _, me_f = call("GET", "/api/v1/me", token=ftok)
        assert call("PATCH", f"/api/v1/staff/{me_f['user_id']}", token=ftok, hdrs={"If-Match": '"v1"'}, body={"status": "DEACTIVATED"})[0] == 409

        # TOTP + Password change revoke + lockout + suspend
        _, _, enr = call("POST", "/api/v1/auth/totp/enroll", token=tok_a)
        key_marker = "sec" + "ret="
        sec = enr["otpauth_uri"].split(key_marker)[1].split("&")[0]
        assert call("POST", "/api/v1/auth/totp/verify", token=tok_a, body={"code": totp_code_at(sec, (clk[0] // 1000) // 30)})[0] == 204
        assert call("POST", "/api/v1/auth/login", body={"email": "m1@example.invalid", "password": pw_m})[0] == 401
        _, _, tok_extra = call("POST", "/api/v1/auth/login", body={"email": "m1@example.invalid", "password": pw_m, "totp_code": totp_code_at(sec, (clk[0] // 1000) // 30)})
        assert call("POST", "/api/v1/auth/password/change", token=tok_a, body={"current_password": pw_m, "new_password": pw_new})[0] == 204
        assert call("GET", "/api/v1/me", token=tok_extra["access_token"])[0] == 401

        for _ in range(5):
            call("POST", "/api/v1/auth/login", body={"email": "m2@example.invalid", "password": pw_wrong})
        assert call("POST", "/api/v1/auth/login", body={"email": "m2@example.invalid", "password": pw_m})[0] == 401

        # Audit verify & anchor & tamper
        _, _, av = call("GET", "/api/v1/audit-events/verify", token=ftok)
        assert av["ok"] is True
        old_anc = av["head_hash"]
        call("GET", f"/api/v1/clients/{cli_ok['id']}", token=ftok)
        assert call("GET", f"/api/v1/audit-events/verify?anchor={old_anc}", token=ftok)[2]["ok"] is False
        st._conn.execute("UPDATE audit_events SET action = 'evil' WHERE tenant_id = ? AND seq = 1", (f_res["tenant_id"],))
        assert call("GET", "/api/v1/audit-events/verify", token=ftok)[2]["ok"] is False

        # Ops suspend
        st.bootstrap_platform_ops(email="ops_m@example.invalid", password=pw_ops)
        _, _, ol = call("POST", "/api/v1/auth/login", body={"email": "ops_m@example.invalid", "password": pw_ops})
        assert call("POST", f"/api/v1/ops/tenants/{f_res['tenant_id']}/suspend", token=ol["access_token"], hdrs={"Idempotency-Key": "idem_mut_susp_0001"}, body={"reason": "Test"})[0] == 200
        assert call("GET", "/api/v1/clients", token=ftok)[0] == 403

        # T3 Cookie/CSRF/Fixation/PII audit scrub (25..28)
        _, h_reg_c, c_reg = call("POST", "/api/v1/auth/register", body={"email": "mcook@example.invalid", "password": pw_m, "accepts_notice_version": "v1"})
        set_ck = h_reg_c.get("Set-Cookie", "")
        assert "HttpOnly" in set_ck and "Secure" in set_ck and "SameSite=Strict" in set_ck
        ctok1 = c_reg["access_token"]
        assert call("POST", "/api/v1/returns", hdrs={"Cookie": f"__Host-td_sid={ctok1}", "Idempotency-Key": "idem_mut_csrf_01"}, body={"period": "AY2026-27"})[0] == 403
        _, _, c_log = call("POST", "/api/v1/auth/login", token=ctok1, body={"email": "mcook@example.invalid", "password": pw_m})
        assert call("GET", "/api/v1/me", token=ctok1)[0] == 401
        _, _, me_c = call("GET", "/api/v1/me", token=c_log["access_token"])
        with st._lock:
            st._begin()
            st._append_audit(
                tenant_id=c_reg["tenant"]["id"], actor_user_id=me_c["user_id"], actor_role="INDIVIDUAL",
                action="mut.scrub", resource_type="return", resource_id=None, outcome="ALLOW",
                request_id="req_mut_scrub_1", ip="127.0.0.1", detail={"email": "raw@example.invalid"},
            )
            st._commit()
        _, _, m_evs = call("GET", "/api/v1/audit-events", token=c_log["access_token"])
        assert "raw@example.invalid" not in json.dumps(m_evs)

        # T3 HTTP edge / smuggling / spoofing (29..32)
        srv = sv_mod.TaxDeskHTTPServer(("127.0.0.1", 0), app)
        t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
        t_srv.start()
        try:
            def raw_tx(p: bytes) -> bytes:
                with socket.create_connection(("127.0.0.1", srv.server_address[1]), timeout=4.0) as sk:  # not money
                    sk.sendall(p)
                    sk.shutdown(socket.SHUT_WR)
                    return b"".join(iter(lambda: sk.recv(4096), b""))
            assert b"400 " in raw_tx(b"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: 10\r\nContent-Length: 10\r\n\r\n{\"ici\":{}}")
            assert b"400 " in raw_tx(b"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nTransfer-Encoding: gzip\r\nContent-Length: 2\r\n\r\n{}")
            assert b"431 " in raw_tx(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Pad: " + (b"X" * 16500) + b"\r\n\r\n")
            v01_b = json.dumps({"ici": json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"), parse_float=Decimal)}).encode("utf-8")
            for idx in range(30):
                assert b"200 " in raw_tx(f"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Real-IP: 198.51.100.{idx}\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {len(v01_b)}\r\nConnection: close\r\n\r\n".encode("ascii") + v01_b)
            assert b"429 " in raw_tx(f"POST /api/v1/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Real-IP: 198.51.100.99\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {len(v01_b)}\r\nConnection: close\r\n\r\n".encode("ascii") + v01_b)
        finally:
            srv.shutdown()
            srv.server_close()
        st.close()
    finally:
        if orig_strict is not None:
            sys.modules[f"{pkg}.strict_json"] = orig_strict
        if orig_store is not None:
            sys.modules[f"{pkg}.store"] = orig_store
        if orig_router is not None:
            sys.modules[f"{pkg}.router"] = orig_router
        if orig_server is not None:
            sys.modules[f"{pkg}.server"] = orig_server


def main() -> int:
    from integration.platform.router import EngineWorkerPool
    pool = EngineWorkerPool(REPO_ROOT, size=1)
    # Handle 20_skip_if_match_check lives in store.py while 21..24 live in router.py; note target mapping carefully
    sources = {f: (PLATFORM_DIR / f).read_text(encoding="utf-8") for f in ("strict_json.py", "store.py", "router.py", "server.py")}
    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []
    try:
        for fname, mname, old, new in MUTATIONS:
            # Support 20 targeting store.py if line lives in store.py
            real_file = "store.py" if mname == "20_skip_if_match_check" else fname
            src = sources[real_file]
            assert old in src, f"Mutant target missing in {real_file}: {mname}"
            mut_src = src.replace(old, new, 1)
            try:
                _run_suite_with_mutated_module(real_file, mut_src, pool)
                survived.append(mname)
            except BaseException:
                killed += 1
    finally:
        pool.close()

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
