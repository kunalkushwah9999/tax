"""Semantic mutation suite for T5 result export (result_export.py, router.py, store.py)."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys
import types

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

MUTATIONS = [
    ("result_export.py", "01_skip_html_escape", 'return html.escape("" if value is None else str(value), quote=True)', 'return "" if value is None else str(value)'),
    ("result_export.py", "02_bad_inr_grouping", 'groups.insert(0, head[-2:])', 'groups.insert(0, head[-3:])'),
    ("result_export.py", "03_drop_negative_inr_prefix", 'prefix = "-Rs " if neg else "Rs "', 'prefix = "Rs "'),
    ("result_export.py", "04_flip_json_claims_true", '"claims": dict(OPENAPI_CLAIMS_FALSE),', '"claims": {"approved": True, "filing_ready": False, "ca_reviewed": False, "production_ready": False},'),
    ("result_export.py", "05_drop_snapshot_label", '"snapshot_label": "SNAPSHOT_NOT_EXPECTED_VALUE",', '"snapshot_label": "NONE",'),
    ("result_export.py", "06_leak_unmasked_pan_in_json", '"pan_masked": export_ctx.get("pan_masked"),', '"pan_masked": "ABCDE1234F",'),
    ("result_export.py", "07_drop_draft_banner", '<h1>DRAFT_UNAPPROVED — DIAGNOSTIC WORKSHEET ONLY</h1>', '<h1>FINAL REPORT</h1>'),
    ("result_export.py", "08_inject_filing_ready_claim", 'never use this export for electronic tax filing', 'filing-ready worksheet output'),
    ("result_export.py", "09_drop_a4_page_css", '@page { size: A4; margin: 14mm; }', '@page { size: letter; }'),
    ("result_export.py", "10_skip_scope_blocked_render", 'for sb in pk.get("scope_blocked") or []:', 'for sb in []:'),
    ("result_export.py", "11_skip_workings_render", 'for wk in workings:', 'for wk in []:'),
    ("result_export.py", "12_skip_citations_render", 'cites = ", ".join(_e(c) for c in (pm.get("citations") or []))', 'cites = ""'),
    ("router.py", "13_skip_export_get_only", 'if len(segs) == 8 and segs[5] == "results" and segs[7] == "export":\n                run_id = segs[6]\n                if method != "GET":', 'if len(segs) == 8 and segs[5] == "results" and segs[7] == "export":\n                run_id = segs[6]\n                if False:'),
    ("router.py", "14_skip_export_perm", 'self._require_permission("results:read", ctx, path, request_id, ip)\n                unknown = sorted(k for k in qs if k != "format")', 'unknown = sorted(k for k in qs if k != "format")'),
    ("router.py", "15_allow_unknown_export_qs", 'if unknown:\n                    raise RequestEdgeError(400, "BAD_REQUEST", f"Unknown query param {unknown[0]!r}")', 'if False:\n                    raise RequestEdgeError(400, "BAD_REQUEST", "x")'),
    ("router.py", "16_allow_invalid_export_format", 'if len(fmt_vals) != 1 or fmt_vals[0] not in ("html", "json"):', 'if False:'),
    ("router.py", "17_allow_script_in_export_csp", 'hdrs["Content-Security-Policy"] = EXPORT_HTML_CSP', 'hdrs["Content-Security-Policy"] = "script-src *"'),
    ("router.py", "18_wrong_export_html_ct", 'hdrs["Content-Type"] = "text/html; charset=utf-8"', 'hdrs["Content-Type"] = "text/plain; charset=utf-8"'),
    ("store.py", "19_skip_export_run_id_format", 'if not is_valid_id(run_id, "run"):\n            raise RequestEdgeError(404, "NOT_FOUND", "Result run not found")\n        with self._lock:\n            ret_row = self._get_return_row_scoped', 'with self._lock:\n            ret_row = self._get_return_row_scoped'),
    ("store.py", "20_skip_export_tenant_scope", 'ret_row = self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)\n            r = self._conn.execute(\n                "SELECT * FROM compute_runs WHERE tenant_id = ? AND return_id = ? AND id = ?",\n                (ctx["tenant_id"], ret_id, run_id),\n            ).fetchone()', 'ret_row = self._conn.execute("SELECT * FROM tax_returns WHERE id = ?", (ret_id,)).fetchone()\n            r = self._conn.execute("SELECT * FROM compute_runs WHERE return_id = ? AND id = ?", (ret_id, run_id)).fetchone()'),
    ("store.py", "21_skip_export_audit_event", 'action="results.export", resource_type="compute_run", resource_id=run_id,', 'action="noop.skip", resource_type="compute_run", resource_id=run_id,'),
    ("store.py", "22_drop_client_pan_mask_link", 'pan_masked = c_row["pan_masked"]', 'pan_masked = "RAW_BAD"'),
]


def _run_with_mutated(target_file: str, mut_src: str, shared_pool: object) -> None:
    pkg = "integration.platform"
    orig_store = sys.modules.get(f"{pkg}.store")
    orig_exp = sys.modules.get(f"{pkg}.result_export")
    orig_router = sys.modules.get(f"{pkg}.router")

    def load_mod(name: str, override: str | None = None):
        full = f"{pkg}.{name}"
        fp = PLATFORM_DIR / f"{name}.py"
        src = fp.read_text(encoding="utf-8") if override is None else override
        mod = types.ModuleType(full)
        mod.__file__ = str(fp)
        mod.__package__ = pkg
        sys.modules[full] = mod
        exec(compile(src, str(fp), "exec"), mod.__dict__)
        return mod

    try:
        st_mod = load_mod("store", mut_src if target_file == "store.py" else None)
        exp_mod = load_mod("result_export", mut_src if target_file == "result_export.py" else None)
        rt_mod = load_mod("router", mut_src if target_file == "router.py" else None)

        st = st_mod.TaxDeskStore(":memory:", pbkdf2_iterations=50)
        app = rt_mod.TaxDeskApp(st, shared_pool)

        def call(m: str, p: str, tok: str | None = None, hdrs: dict[str, str] | None = None, body: object | None = None):
            h: dict[str, str] = {}
            if tok:
                h["Authorization"] = f"Bearer {tok}"
            raw = b""
            if body is not None:
                h["Content-Type"] = "application/json; charset=utf-8"
                raw = json.dumps(body).encode("utf-8")
            if hdrs:
                h.update(hdrs)
            return app.handle(m, p, h, raw)

        pw = "MutExp#" + str(12345678)
        tok_a = json.loads(call("POST", "/api/v1/auth/register", body={"email": "e1@example.invalid", "password": pw, "accepts_notice_version": "v1"}).body.decode("utf-8"))["access_token"]
        tok_b = json.loads(call("POST", "/api/v1/auth/register", body={"email": "e2@example.invalid", "password": pw, "accepts_notice_version": "v1"}).body.decode("utf-8"))["access_token"]
        firm_id = json.loads(call("POST", "/api/v1/firm", token=tok_a, hdrs={"Idempotency-Key": "idem_mexp_f1"}, body={"name": "MF"}).body.decode("utf-8"))["tenant_id"]
        ftok = json.loads(call("POST", "/api/v1/auth/switch-tenant", token=tok_a, body={"tenant_id": firm_id}).body.decode("utf-8"))["access_token"]
        staff_dto = json.loads(call("POST", "/api/v1/staff", token=ftok, hdrs={"Idempotency-Key": "idem_mexp_s1"}, body={"email": "ms1@example.invalid", "role": "STAFF"}).body.decode("utf-8"))
        stok = st.switch_tenant(ctx={"user_id": staff_dto["user_id"]}, target_tenant_id=firm_id, request_id="m_sw_e", ip="127.0.0.1")["access_token"]

        assert exp_mod.format_inr_str("1125000.00") == "Rs 11,25,000.00"
        assert exp_mod.format_inr_str("-500.00") == "-Rs 500.00"

        cli = json.loads(call("POST", "/api/v1/clients", token=ftok, hdrs={"Idempotency-Key": "idem_mexp_c1"}, body={"display_name": "<script>x</script>", "pan": "ABCDE1234F"}).body.decode("utf-8"))
        ret = json.loads(call("POST", "/api/v1/returns", token=ftok, hdrs={"Idempotency-Key": "idem_mexp_r1"}, body={"client_id": cli["id"], "period": "AY2026-27", "label": "<img src=x>"}).body.decode("utf-8"))
        rid = ret["id"]
        v01 = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"), parse_float=Decimal)
        v01_d = json.loads(json.dumps(v01, default=str))
        call("PUT", f"/api/v1/returns/{rid}/income-inputs", token=ftok, hdrs={"If-Match": '"v1"'}, body={"ici": v01_d})
        run_id = json.loads(call("POST", f"/api/v1/returns/{rid}/compute", token=ftok, hdrs={"Idempotency-Key": "idem_mexp_p1"}, body={"include_workings": True}).body.decode("utf-8"))["id"]

        rh = call("GET", f"/api/v1/returns/{rid}/results/{run_id}/export?format=html", token=ftok)
        assert rh.status == 200
        assert rh.headers.get("Content-Type") == "text/html; charset=utf-8"
        assert "script-src *" not in rh.headers.get("Content-Security-Policy", "")
        hs = rh.body.decode("utf-8")
        assert "@page { size: A4;" in hs
        assert "DRAFT_UNAPPROVED" in hs
        assert "SNAPSHOT_NOT_EXPECTED_VALUE" in hs
        assert "filing-ready" not in hs.lower()
        assert "<script>" not in hs and "<img src=x>" not in hs
        assert "W-0001" in hs and "s.17(2)" in hs
        assert "*****1234*" in hs

        rj = call("GET", f"/api/v1/returns/{rid}/results/{run_id}/export?format=json", token=ftok)
        jd = json.loads(rj.body.decode("utf-8"))
        assert jd["snapshot_label"] == "SNAPSHOT_NOT_EXPECTED_VALUE"
        assert all(v is False for v in jd["claims"].values())
        assert jd["return"]["pan_masked"] == "*****1234*"

        # Blocked rendering (10)
        v01_d["screening"]["foreign_assets"] = True
        call("PUT", f"/api/v1/returns/{rid}/income-inputs", token=ftok, hdrs={"If-Match": '"v2"'}, body={"ici": v01_d})
        run_blk = json.loads(call("POST", f"/api/v1/returns/{rid}/compute", token=ftok, hdrs={"Idempotency-Key": "idem_mexp_p2"}, body={"include_workings": True}).body.decode("utf-8"))["id"]
        rb_h = call("GET", f"/api/v1/returns/{rid}/results/{run_blk}/export?format=html", token=ftok).body.decode("utf-8")
        assert "Scope Blockers" in rb_h

        # Router & Store security checks (13..16, 19..21)
        assert call("POST", f"/api/v1/returns/{rid}/results/{run_id}/export", token=ftok).status == 405
        assert call("GET", f"/api/v1/returns/{rid}/results/{run_id}/export?format=html&foo=1", token=ftok).status == 400
        assert call("GET", f"/api/v1/returns/{rid}/results/{run_id}/export?format=xml", token=ftok).status == 400
        assert call("GET", f"/api/v1/returns/{rid}/results/{run_id}/export", token=tok_b).status == 404
        assert call("GET", f"/api/v1/returns/{rid}/results/{run_id}/export", token=stok).status == 404
        assert call("GET", f"/api/v1/returns/{rid}/results/bad/export", token=ftok).status == 404
        # Role permission check (14): PLATFORM_OPS denied results:read
        ops_pw = "OpsMutExp#" + str(1234567)
        st.bootstrap_platform_ops(email="ops_e@example.invalid", password=ops_pw)
        otok = json.loads(call("POST", "/api/v1/auth/login", body={"email": "ops_e@example.invalid", "password": ops_pw}).body.decode("utf-8"))["access_token"]
        assert call("GET", f"/api/v1/returns/{rid}/results/{run_id}/export", token=otok).status == 403

        evs = json.loads(call("GET", "/api/v1/audit-events", token=ftok).body.decode("utf-8"))
        assert any(e["action"] == "results.export" for e in evs["items"])
        st.close()
    finally:
        if orig_store is not None:
            sys.modules[f"{pkg}.store"] = orig_store
        if orig_exp is not None:
            sys.modules[f"{pkg}.result_export"] = orig_exp
        if orig_router is not None:
            sys.modules[f"{pkg}.router"] = orig_router


def main() -> int:
    from integration.platform.router import EngineWorkerPool
    pool = EngineWorkerPool(REPO_ROOT, size=1)
    sources = {f: (PLATFORM_DIR / f).read_text(encoding="utf-8") for f in ("result_export.py", "router.py", "store.py")}
    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []
    try:
        for fname, mname, old, new in MUTATIONS:
            src = sources[fname]
            assert old in src, f"Missing target for {mname} in {fname}"
            mut_src = src.replace(old, new, 1)
            try:
                _run_with_mutated(fname, mut_src, pool)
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
