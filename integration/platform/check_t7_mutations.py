"""Semantic mutation suite for T7 benchmark harness and auth/compute optimizations (20 mutants)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import types

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

MUTATIONS = [
    ("benchmark.py", "01_drop_not_representative_status", '"status": "NOT_REPRESENTATIVE",', '"status": "TARGET_HARDWARE_MEASURED",'),
    ("benchmark.py", "02_drop_capacity_overclaim_guard", 'assert_no_capacity_overclaim(json.dumps(report, sort_keys=True))', 'pass'),
    ("benchmark.py", "03_zero_burst_count_report", '"http_200_count": burst_codes.count(200),', '"http_200_count": 0,'),
    ("benchmark.py", "04_skip_warm_status_check", 'if r_ka.status != 200:', 'if False:'),
    ("benchmark.py", "05_skip_register_status_check", 'if st != 201:', 'if False:'),
    ("benchmark.py", "06_skip_conc_login_status_check", 'if st != 200:\n                    raise RuntimeError(f"Concurrent login failed with status {st}: {d}")', 'if False:\n                    raise RuntimeError("x")'),
    ("benchmark.py", "07_skip_me_probe_status_check", 'if resp.status != 200:\n                        raise RuntimeError(f"/me probe failed with status {resp.status}")', 'if False:\n                        raise RuntimeError("x")'),
    ("benchmark.py", "08_drop_hardware_info", '"hardware": collect_hardware_info(),', '"hardware": {},'),
    ("benchmark.py", "09_drop_measured_on", '"measured_on": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),', '"measured_on": None,'),
    ("benchmark.py", "10_drop_python_version", '"python_version": platform.python_version(),', '"python_version": None,'),
    ("router.py", "11_skip_fast_cr_validate", 'ok, errs, _ = cr_mod.validate(cr_doc)\n        if not ok:', 'ok, errs = True, []\n        if not ok:'),
    ("router.py", "12_skip_null_results_placeholder", 'if env["results"] is None:', 'if False:'),
    ("router.py", "13_flip_fast_claims_true", '"claims": dict(OPENAPI_CLAIMS_FALSE),', '"claims": {"approved": True, "filing_ready": False, "ca_reviewed": False, "production_ready": False},'),
    ("router.py", "14_skip_run_id_pattern_check", 'if not isinstance(run_id, str) or not cr_mod.RE_RUN_ID.fullmatch(run_id):', 'if False:'),
    ("router.py", "15_drop_assembler_summary_pack", 'if len(packs_out) < 20:', 'if False:'),
    ("store.py", "16_skip_recheck_locked_until2", 'if locked_until2 is not None and int(locked_until2) > now2:', 'if False:'),
    ("store.py", "17_skip_stale_hash_check_after_pbkdf2", 'ok_pw_final = ok_pw and (pw_target == str(user["password_hash"]))', 'ok_pw_final = ok_pw'),
    ("store.py", "18_skip_recheck_ip_hits_after_pbkdf2", 'if len(ip_hits) >= max_ip_fail:\n                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication failed")', 'if False:\n                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication failed")'),
    ("store.py", "19_skip_chg_pwd_old_hash_verify", 'if old_h is None or not verify_password(current_password, old_h):', 'if False:'),
    ("store.py", "20_skip_chg_pwd_concurrent_conflict", 'if row2 is None or str(row2["password_hash"]) != old_h:', 'if False:'),
]


def _run_with_mutated(target_file: str, mut_src: str, shared_pool: object, v01_doc: dict) -> None:
    pkg = "integration.platform"
    orig_store = sys.modules.get(f"{pkg}.store")
    orig_router = sys.modules.get(f"{pkg}.router")
    orig_bench = sys.modules.get(f"{pkg}.benchmark")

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
        rt_mod = load_mod("router", mut_src if target_file == "router.py" else None)
        bm_mod = load_mod("benchmark", mut_src if target_file == "benchmark.py" else None)

        if target_file == "benchmark.py":
            from unittest import mock

            # Reuse shared_pool instead of spawning 4x subprocess workers on every benchmark mutant call
            def _fast_create_server(host="127.0.0.1", port=0, db_path=":memory:", *, pbkdf2_iterations=None, warm_workers=True):
                st_b = st_mod.TaxDeskStore(db_path=db_path, pbkdf2_iterations=pbkdf2_iterations)
                app_b = rt_mod.TaxDeskApp(store=st_b, engine_pool=shared_pool)
                srv_b = bm_mod.create_server.__globals__.get("TaxDeskHTTPServer")
                from integration.platform.server import TaxDeskHTTPServer
                return TaxDeskHTTPServer((host, port), app_b)

            # Avoid closing caller's shared_pool at end of run_benchmark
            with mock.patch.object(bm_mod, "create_server", side_effect=_fast_create_server), mock.patch.object(shared_pool, "close", return_value=None):
                called_guard = [False]
                orig_guard = bm_mod.assert_no_capacity_overclaim

                def _track_guard(txt: str) -> None:
                    called_guard[0] = True
                    orig_guard(txt)

                with mock.patch.object(bm_mod, "assert_no_capacity_overclaim", side_effect=_track_guard):
                    rep = bm_mod.run_benchmark(pbkdf2_iterations=20, warm_count=2, burst_count=2, auth_users=1, loadtest_concurrency=1, loadtest_iterations=1)
                assert called_guard[0] is True, "02 survived: capacity guard bypassed"
                assert rep["status"] == "NOT_REPRESENTATIVE"
                assert "cpu_model" in rep["hardware"]
                assert rep["measured_on"]
                assert rep["python_version"]
                assert rep["workloads"]["parallel_burst_compute"]["http_200_count"] == 2

                class _FakeResp:
                    def __init__(self, status: int, body: bytes) -> None:
                        self.status = status
                        self._body = body

                    def read(self) -> bytes:
                        return self._body

                def _assert_fails_on_path(fail_path: str, fail_method: str = "POST") -> None:
                    orig_conn = bm_mod.http.client.HTTPConnection

                    class _HijackedConn(orig_conn):
                        def request(self, method, url, body=None, headers=None, **kw):
                            self._last_m = method
                            self._last_u = url
                            return super().request(method, url, body=body, headers=headers or {}, **kw)

                        def getresponse(self):
                            r = super().getresponse()
                            if getattr(self, "_last_m", "") == fail_method and getattr(self, "_last_u", "") == fail_path:
                                return _FakeResp(500, r.read())
                            return r

                    with mock.patch.object(bm_mod.http.client, "HTTPConnection", _HijackedConn):
                        try:
                            bm_mod.run_benchmark(pbkdf2_iterations=20, warm_count=2, burst_count=2, auth_users=1, loadtest_concurrency=1, loadtest_iterations=1)
                            raise AssertionError(f"Missing error check on {fail_method} {fail_path}")
                        except RuntimeError:
                            pass

                _assert_fails_on_path("/api/v1/auth/register", "POST")
                _assert_fails_on_path("/api/v1/me", "GET")
                _assert_fails_on_path("/api/v1/compute", "POST")

                # 06: fail only 2nd /api/v1/auth/login call (concurrent phase) keeping dummy access_token so ONLY st != 200 catches it
                login_calls = [0]
                orig_post = bm_mod._http_post_json

                def _fail_conc_login(h, p, path, b, token=None):
                    if path == "/api/v1/auth/login":
                        login_calls[0] += 1
                        if login_calls[0] == 2:
                            return (500, {"access_token": "dummy"}, 1.0)  # not money
                    return orig_post(h, p, path, b, token=token)

                with mock.patch.object(bm_mod, "_http_post_json", side_effect=_fail_conc_login):
                    try:
                        bm_mod.run_benchmark(pbkdf2_iterations=20, warm_count=1, burst_count=1, auth_users=1, loadtest_concurrency=1, loadtest_iterations=1)
                        raise AssertionError("06 survived: concurrent login status ignored")
                    except RuntimeError:
                        pass

        if target_file == "router.py":
            st = st_mod.TaxDeskStore(":memory:", pbkdf2_iterations=50)
            pool = rt_mod.EngineWorkerPool(REPO_ROOT, size=1)
            try:
                # Directly unit-test _project_openapi_fast for 11..15
                valid_cr, _ = pool.run_compute({"ici": v01_doc}, include_workings=True, request_id="req_t7_m1")
                assert all(v is False for v in valid_cr["claims"].values())
                assert any(p["pack_id"] == "ASSEMBLER_FY2526" for p in valid_cr["packs"])
                raw_cr = {
                    "status": "SCOPE_BLOCKED",
                    "input_sha256": "0" * 64,
                    "regime_mode": "BOTH",
                    "filing_timeliness": {},
                    "inputs_complete": True,
                    "by_regime": {},
                    "comparison": {},
                    "open_questions": [],
                    "pack_manifest": [],
                    "workings": [],
                    "warnings": [],
                    "scope_blocked": [],
                    "packs": [{"pack_id": "X_FY2526", "pack_version": "0.1.0", "status": "SCOPE_BLOCKED", "results": None, "workings": [], "warnings": [], "scope_blocked": []}],
                }
                # Malformed cr_doc must trigger 502 ENGINE_CONTRACT_VIOLATION (11)
                try:
                    pool._project_openapi_fast({"status": "BAD"}, run_id=None, duration_ms=1)
                    raise AssertionError("11 survived")
                except Exception:
                    pass
                # Valid cr_doc from pool works & null results replaced (12), bad run_id fails 502 (14)
                ok_cr_doc = {
                    "compute_result_version": "1.0",
                    "contract_version": "1.0",
                    "status": "SCOPE_BLOCKED",
                    "input_sha256": "0" * 64,
                    "regime_mode": "BOTH",
                    "filing_timeliness": {"status": "ON_TIME"},
                    "inputs_complete": True,
                    "by_regime": {},
                    "comparison": {},
                    "open_questions": [],
                    "pack_manifest": [],
                    "workings": [],
                    "warnings": [],
                    "scope_blocked": [],
                    "claims": {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False, "independent_review_pending": True},
                    "packs": [{"pack_id": "SALPERQ_FY2526", "pack_version": "0.1.0", "status": "SCOPE_BLOCKED", "results": None, "workings": [], "warnings": [], "scope_blocked": ["TEST"]}],
                }
                proj_blk = pool._project_openapi_fast(ok_cr_doc, run_id=None, duration_ms=1)
                assert proj_blk["packs"][0]["results"] == {"_scope_blocked_results_null": True}
                try:
                    pool._project_openapi_fast(ok_cr_doc, run_id="BAD_ID", duration_ms=1)
                    raise AssertionError("14 survived")
                except Exception:
                    pass
            finally:
                pool.close()
                st.close()

        if target_file == "store.py":
            from integration.platform.strict_json import RequestEdgeError
            clk = [1765770000000]
            st = st_mod.TaxDeskStore(":memory:", pbkdf2_iterations=50, clock_fn=lambda: clk[0])
            try:
                pw = "T7Mut#" + str(12345678)
                pw2 = "T7MutNew#" + str(87654321)
                r = st.register(email="m_s@example.invalid", password=pw, display_name="MS", accepts_notice_version="v1", request_id="req_r", ip="127.0.0.1")
                tok = r["access_token"]
                ctx = st.authenticate(tok)

                # 19: wrong current password rejected
                try:
                    st.change_password(ctx=ctx, current_password="Wrong" + pw, new_password=pw2, request_id="req_cp", ip="127.0.0.1")
                    raise AssertionError("19 survived")
                except Exception:
                    pass

                # 16, 17, 18, 20: deterministic checks matching lock-release re-validation lines
                orig_ver = st_mod.verify_password
                # 16: account gets locked WHILE verify_password runs
                def _lock_mid(p, h):
                    with st._lock:
                        st._conn.execute("UPDATE users SET locked_until_ms = ? WHERE email_lc = 'm_s@example.invalid'", (clk[0] + 60000,))
                    return orig_ver(p, h)
                st_mod.verify_password = _lock_mid
                try:
                    try:
                        st.login(email="m_s@example.invalid", password=pw, totp_code=None, request_id="req_16", ip="127.0.0.1")
                        raise AssertionError("16 survived")
                    except st_mod.RequestEdgeError:
                        pass
                finally:
                    st_mod.verify_password = orig_ver
                st._conn.execute("UPDATE users SET locked_until_ms = NULL WHERE email_lc = 'm_s@example.invalid'")

                # 17: password gets rotated WHILE login verifies old password
                def _rotate_mid(p, h):
                    with st._lock:
                        new_h = st_mod.hash_password(pw2, 50)
                        st._conn.execute("UPDATE users SET password_hash = ? WHERE email_lc = 'm_s@example.invalid'", (new_h,))
                    return orig_ver(p, h)
                st_mod.verify_password = _rotate_mid
                try:
                    try:
                        st.login(email="m_s@example.invalid", password=pw, totp_code=None, request_id="req_17", ip="127.0.0.1")
                        raise AssertionError("17 survived")
                    except st_mod.RequestEdgeError:
                        pass
                finally:
                    st_mod.verify_password = orig_ver

                # 18: IP fails reach max_ip_fail WHILE login verifies password
                def _ip_fail_mid(p, h):
                    with st._lock:
                        st._ip_failures[st._ip_tag("10.9.9.9")] = [clk[0]] * 25
                    return orig_ver(p, h)
                st_mod.verify_password = _ip_fail_mid
                try:
                    try:
                        st.login(email="m_s@example.invalid", password=pw2, totp_code=None, request_id="req_18", ip="10.9.9.9")
                        raise AssertionError("18 survived")
                    except st_mod.RequestEdgeError:
                        pass
                finally:
                    st_mod.verify_password = orig_ver

                # 20: change_password sees concurrent password hash rotation
                def _cp_rotate_mid(p, h):
                    ok = orig_ver(p, h)
                    with st._lock:
                        st._conn.execute("UPDATE users SET password_hash = 'other$hash' WHERE id = ?", (ctx["user_id"],))
                    return ok
                st_mod.verify_password = _cp_rotate_mid
                try:
                    try:
                        st.change_password(ctx=ctx, current_password=pw2, new_password="Another#" + str(12345678), request_id="req_20", ip="127.0.0.1")
                        raise AssertionError("20 survived")
                    except st_mod.RequestEdgeError as exc:
                        assert exc.status == 409
                finally:
                    st_mod.verify_password = orig_ver
            finally:
                st.close()
    finally:
        if orig_store is not None:
            sys.modules[f"{pkg}.store"] = orig_store
        if orig_router is not None:
            sys.modules[f"{pkg}.router"] = orig_router
        if orig_bench is not None:
            sys.modules[f"{pkg}.benchmark"] = orig_bench


def main() -> int:
    from integration.platform.router import EngineWorkerPool
    v01 = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"))
    pool = EngineWorkerPool(REPO_ROOT, size=1)
    sources = {f: (PLATFORM_DIR / f).read_text(encoding="utf-8") for f in ("benchmark.py", "router.py", "store.py")}
    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []
    try:
        for fname, mname, old, new in MUTATIONS:
            src = sources[fname]
            assert old in src, f"Missing target for {mname} in {fname}"
            mut_src = src.replace(old, new, 1)
            try:
                _run_with_mutated(fname, mut_src, pool, v01)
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
