"""Python stdlib load test harness for TaxDesk API (NOT_REPRESENTATIVE synthetic tool)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import http.client
import json
from pathlib import Path
import platform
import secrets
import sys
import time
from typing import Any
from urllib.parse import urlparse

OPS_LT_DIR = Path(__file__).resolve().parent
REPO_ROOT = OPS_LT_DIR.parent.parent


def _percentile(sorted_vals: list[int], pct: int) -> int:
    if not sorted_vals:
        return 0
    idx = min(len(sorted_vals) - 1, max(0, (len(sorted_vals) * pct + 99) // 100 - 1))
    return sorted_vals[idx]


def _http_call(host: str, port: int, method: str, path: str, body: dict[str, Any] | None, headers: dict[str, str]) -> tuple[int, dict[str, Any] | None, int]:
    t0 = time.monotonic()
    conn = http.client.HTTPConnection(host, port, timeout=10)
    try:
        hdrs = dict(headers)
        raw = b""
        if body is not None:
            hdrs["Content-Type"] = "application/json; charset=utf-8"
            raw = json.dumps(body).encode("utf-8")
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data_bytes = resp.read()
        ms = max(0, int((time.monotonic() - t0) * 1000))  # not money
        parsed = json.loads(data_bytes.decode("utf-8")) if data_bytes else None
        return resp.status, parsed, ms
    finally:
        conn.close()


def run_loadtest(base_url: str, *, concurrency: int = 2, iterations_per_worker: int = 2, think_ms: int = 0) -> dict[str, Any]:
    """Execute synthetic scenarios against base_url and return honest NOT_REPRESENTATIVE report."""
    u = urlparse(base_url)
    host = u.hostname or "127.0.0.1"
    port = u.port or 80

    v01 = json.loads(
        (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"),
        parse_float=Decimal,
    )

    latencies_by_op: dict[str, list[int]] = {
        "anonymous_compute": [],
        "register_login": [],
        "return_compute": [],
        "returns_list": [],
    }
    errors: list[str] = []

    def worker_fn(wid: int) -> None:
        if think_ms > 0 and wid > 0:
            time.sleep((wid * 50) / 1000)  # not money
        for it in range(iterations_per_worker):
            try:
                # 1. Anonymous calculator SC01
                st, _, ms = _http_call(host, port, "POST", "/api/v1/compute", {"ici": v01}, {})
                latencies_by_op["anonymous_compute"].append(ms)
                if st != 200:
                    errors.append(f"anon:{st}")

                # 2. Register + Login
                email = f"lt_{wid}_{it}_{secrets.token_hex(4)}@example.invalid"
                pw = f"LoadTest#{secrets.token_hex(6)}"
                st_r, _, ms_r = _http_call(host, port, "POST", "/api/v1/auth/register", {"email": email, "password": pw, "accepts_notice_version": "v1"}, {})
                st_l, tok_obj, ms_l = _http_call(host, port, "POST", "/api/v1/auth/login", {"email": email, "password": pw}, {})
                latencies_by_op["register_login"].append(ms_r + ms_l)
                if st_r != 201 or st_l != 200 or not tok_obj:
                    errors.append(f"auth:{st_r}/{st_l}")
                    continue

                tok = tok_obj["access_token"]
                auth_h = {"Authorization": f"Bearer {tok}"}

                # 3. Create return & compute
                _, ret_obj, _ = _http_call(
                    host, port, "POST", "/api/v1/returns",
                    {"period": "AY2026-27"},
                    {**auth_h, "Idempotency-Key": f"lt_ret_{wid}_{it}_{secrets.token_hex(4)}"},
                )
                rid = ret_obj["id"]
                st_c, _, ms_c = _http_call(
                    host, port, "POST", f"/api/v1/returns/{rid}/compute",
                    {"include_workings": True},
                    {**auth_h, "Idempotency-Key": f"lt_cmp_{wid}_{it}_{secrets.token_hex(4)}"},
                )
                latencies_by_op["return_compute"].append(ms_c)
                if st_c != 201:
                    errors.append(f"ret_comp:{st_c}")

                # 4. Paginated list returns
                st_ls, _, ms_ls = _http_call(host, port, "GET", "/api/v1/returns?limit=10", None, auth_h)
                latencies_by_op["returns_list"].append(ms_ls)
                if st_ls != 200:
                    errors.append(f"list:{st_ls}")

                if think_ms > 0:
                    time.sleep(think_ms / 1000)  # not money
            except Exception as exc:
                errors.append(str(exc))

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        list(ex.map(worker_fn, range(concurrency)))

    summary = {}
    for op, vals in latencies_by_op.items():
        s_vals = sorted(vals)
        summary[op] = {
            "count": len(s_vals),
            "p50_ms": _percentile(s_vals, 50),
            "p95_ms": _percentile(s_vals, 95),
            "max_ms": s_vals[-1] if s_vals else 0,
        }

    return {
        "schema_version": "1.0",
        "status": "NOT_REPRESENTATIVE",
        "disclaimer": "Synthetic loopback micro-run only; does NOT substantiate production capacity targets.",
        "measured_on": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hardware": f"{platform.system()} {platform.machine()} (local loopback)",
        "tool": "ops/loadtest/load_runner.py (stdlib)",
        "concurrency": concurrency,
        "iterations_per_worker": iterations_per_worker,
        "error_count": len(errors),
        "errors": errors[:10],
        "scenarios": summary,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run stdlib TaxDesk loadtest (NOT_REPRESENTATIVE).")
    p.add_argument("--url", default="http://127.0.0.1:8790")
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument("--iterations", type=int, default=2)
    p.add_argument("--think-ms", type=int, default=0)
    args = p.parse_args(argv)
    rep = run_loadtest(args.url, concurrency=args.concurrency, iterations_per_worker=args.iterations, think_ms=args.think_ms)
    print(json.dumps(rep, indent=2))
    return 0 if rep["error_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
