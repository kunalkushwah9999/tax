"""Honest loopback benchmark harness integrating ops/loadtest + T7 warm/burst-30/auth workloads."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import threading
import time
from typing import Any

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.server import create_server  # noqa: E402
from ops.loadtest.load_runner import (  # noqa: E402
    assert_no_capacity_overclaim,
    collect_hardware_info,
    run_loadtest,
)


def _pct(vals: list[float], pct: int) -> float:  # not money
    if not vals:
        return 0.0  # not money
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, (len(s) * pct + 99) // 100 - 1))
    return round(s[idx], 2)


def _http_post_json(host: str, port: int, path: str, body: bytes, token: str | None = None) -> tuple[int, dict[str, Any], float]:  # not money
    hdrs = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    c = http.client.HTTPConnection(host, port, timeout=30.0)  # not money
    t0 = time.perf_counter()
    try:
        c.request("POST", path, body=body, headers=hdrs)
        resp = c.getresponse()
        raw = resp.read()
        ms = (time.perf_counter() - t0) * 1000.0  # not money
        parsed = json.loads(raw.decode("utf-8")) if raw else {}
        return resp.status, parsed, ms
    finally:
        c.close()


def run_benchmark(
    *,
    pbkdf2_iterations: int | None = None,
    warm_count: int = 50,
    burst_count: int = 30,
    auth_users: int = 8,
    loadtest_concurrency: int = 2,
    loadtest_iterations: int = 2,
) -> dict[str, Any]:
    """Run honest loopback T7 workloads + ops/loadtest stage against a real WAL TaxDeskHTTPServer."""
    v01 = json.loads(
        (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8")
    )
    comp_body = json.dumps({"ici": v01}).encode("utf-8")
    cred = "BenchRun#" + str(12345678)

    with tempfile.TemporaryDirectory(prefix="td_t7_bench_") as td:
        db_file = Path(td) / "bench.db"
        srv = create_server("127.0.0.1", 0, str(db_file), pbkdf2_iterations=pbkdf2_iterations, warm_workers=True)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            # 1. Sequential register + token collection
            reg_lats: list[float] = []  # not money
            tokens: list[str] = []
            for idx in range(auth_users):
                payload = json.dumps(
                    {"email": f"t7_u{idx}@example.invalid", "password": cred, "accepts_notice_version": "v1"}
                ).encode("utf-8")
                st, d, ms = _http_post_json("127.0.0.1", port, "/api/v1/auth/register", payload)
                if st != 201:
                    raise RuntimeError(f"Register failed with status {st}: {d}")
                reg_lats.append(ms)
                tokens.append(str(d["access_token"]))

            # 2. Sequential logins
            seq_log_lats: list[float] = []  # not money
            for idx in range(min(5, auth_users)):
                payload = json.dumps({"email": f"t7_u{idx}@example.invalid", "password": cred}).encode("utf-8")
                st, d, ms = _http_post_json("127.0.0.1", port, "/api/v1/auth/login", payload)
                if st != 200:
                    raise RuntimeError(f"Sequential login failed with status {st}: {d}")
                seq_log_lats.append(ms)
                tokens[idx] = str(d["access_token"])

            # 3. Concurrent logins alongside non-blocking GET /api/v1/me probes
            me_lats: list[float] = []  # not money

            def _conc_login(idx: int) -> float:  # not money
                payload = json.dumps({"email": f"t7_u{idx}@example.invalid", "password": cred}).encode("utf-8")
                st, d, ms = _http_post_json("127.0.0.1", port, "/api/v1/auth/login", payload)
                if st != 200:
                    raise RuntimeError(f"Concurrent login failed with status {st}: {d}")
                tokens[idx] = str(d["access_token"])
                return ms

            def _me_probe(tok: str) -> float:  # not money
                time.sleep(0.05)  # not money
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=30.0)  # not money
                t0 = time.perf_counter()
                try:
                    c.request("GET", "/api/v1/me", headers={"Authorization": f"Bearer {tok}"})
                    resp = c.getresponse()
                    _ = resp.read()
                    if resp.status != 200:
                        raise RuntimeError(f"/me probe failed with status {resp.status}")
                    return (time.perf_counter() - t0) * 1000.0  # not money
                finally:
                    c.close()

            tc0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=auth_users + 4) as ex:
                l_futs = [ex.submit(_conc_login, i) for i in range(auth_users)]
                m_futs = [ex.submit(_me_probe, tokens[0]) for _ in range(4)]
                conc_log_lats = [f.result() for f in l_futs]
                me_lats = [f.result() for f in m_futs]
            conc_log_wall_ms = round((time.perf_counter() - tc0) * 1000.0, 2)  # not money

            # 4. Warm sequential keep-alive compute latency
            warm_lats: list[float] = []  # not money
            c_ka = http.client.HTTPConnection("127.0.0.1", port, timeout=15.0)  # not money
            tw0 = time.perf_counter()
            for _ in range(warm_count):
                t1 = time.perf_counter()
                c_ka.request(
                    "POST",
                    "/api/v1/compute",
                    body=comp_body,
                    headers={"Content-Type": "application/json; charset=utf-8", "Authorization": f"Bearer {tokens[0]}"},
                )
                r_ka = c_ka.getresponse()
                _ = r_ka.read()
                if r_ka.status != 200:
                    raise RuntimeError(f"Warm compute failed: {r_ka.status}")
                warm_lats.append((time.perf_counter() - t1) * 1000.0)  # not money
            c_ka.close()
            warm_wall_s = max(0.001, time.perf_counter() - tw0)  # not money

            # 5. Parallel burst of N=30 computes
            def _burst_one(idx: int) -> tuple[int, float]:  # not money
                tok = tokens[idx % len(tokens)]
                st, _, ms = _http_post_json("127.0.0.1", port, "/api/v1/compute", comp_body, token=tok)
                return st, ms

            tb0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=burst_count) as ex:
                b_out = list(ex.map(_burst_one, range(burst_count)))
            burst_wall_ms = round((time.perf_counter() - tb0) * 1000.0, 2)  # not money
            burst_codes = [x[0] for x in b_out]
            burst_lats = [x[1] for x in b_out]

            # 6. ops/loadtest scenario runner stage
            lt_report = run_loadtest(
                f"http://127.0.0.1:{port}",
                concurrency=loadtest_concurrency,
                iterations_per_worker=loadtest_iterations,
                think_ms=0,
                seed=20261216,
                server_pid=os.getpid(),
            )
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()

    report: dict[str, Any] = {
        "schema_version": "1.0",
        "status": "NOT_REPRESENTATIVE",
        "disclaimer": "Synthetic loopback/non-target benchmark only (NOT_REPRESENTATIVE); never states or guarantees user capacity.",
        "measured_on": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python_version": platform.python_version(),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "hardware": collect_hardware_info(),
        "pbkdf2_iterations_used": int(srv.tax_app.store.pbkdf2_iterations),
        "workloads": {
            "warm_compute_keepalive": {
                "count": warm_count,
                "p50_ms": _pct(warm_lats, 50),
                "p95_ms": _pct(warm_lats, 95),
                "p99_ms": _pct(warm_lats, 99),
                "max_ms": round(max(warm_lats), 2),
                "approx_rps": round(warm_count / warm_wall_s, 2),
            },
            "parallel_burst_compute": {
                "concurrency": burst_count,
                "http_200_count": burst_codes.count(200),
                "non_200_count": len(burst_codes) - burst_codes.count(200),
                "wall_ms": burst_wall_ms,
                "p50_ms": _pct(burst_lats, 50),
                "p95_ms": _pct(burst_lats, 95),
                "max_ms": round(max(burst_lats), 2),
            },
            "register_sequential": {
                "count": len(reg_lats),
                "p50_ms": _pct(reg_lats, 50),
                "p95_ms": _pct(reg_lats, 95),
                "max_ms": round(max(reg_lats), 2),
            },
            "login_sequential": {
                "count": len(seq_log_lats),
                "p50_ms": _pct(seq_log_lats, 50),
                "p95_ms": _pct(seq_log_lats, 95),
                "max_ms": round(max(seq_log_lats), 2),
            },
            "login_concurrent_with_me_probes": {
                "concurrent_logins": auth_users,
                "wall_ms": conc_log_wall_ms,
                "login_p50_ms": _pct(conc_log_lats, 50),
                "login_max_ms": round(max(conc_log_lats), 2),
                "me_probe_max_ms": round(max(me_lats), 2),
            },
        },
        "ops_loadtest_stage": lt_report,
    }
    assert_no_capacity_overclaim(json.dumps(report, sort_keys=True))
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run honest TaxDesk T7 loopback benchmark (NOT_REPRESENTATIVE).")
    p.add_argument("--pbkdf2-iterations", type=int, default=None)
    p.add_argument("--warm-count", type=int, default=50)
    p.add_argument("--burst-count", type=int, default=30)
    p.add_argument("--auth-users", type=int, default=8)
    p.add_argument("--loadtest-concurrency", type=int, default=2)
    p.add_argument("--loadtest-iterations", type=int, default=2)
    args = p.parse_args(argv)
    rep = run_benchmark(
        pbkdf2_iterations=args.pbkdf2_iterations,
        warm_count=args.warm_count,
        burst_count=args.burst_count,
        auth_users=args.auth_users,
        loadtest_concurrency=args.loadtest_concurrency,
        loadtest_iterations=args.loadtest_iterations,
    )
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
