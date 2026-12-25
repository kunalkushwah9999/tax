"""Head-to-head loopback benchmark: AutoCA C++20 daemon vs legacy Python ENGINE_PROTOCOL_V1.

Strictly labeled NOT_REPRESENTATIVE (local dev container/machine telemetry, not production capacity).
"""
from __future__ import annotations

import concurrent.futures
import http.client
import json
from pathlib import Path
import platform
import sys
import threading
import time

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEnginePool  # noqa: E402
from autoca.backend.presets import PRESETS  # noqa: E402
from autoca.backend.server import create_server as create_autoca_server  # noqa: E402
from integration.platform.server import create_server as create_legacy_server  # noqa: E402


def _pct(vals: list[float], p: float) -> float:  # not money
    s = sorted(vals)
    idx = min(len(s) - 1, int(len(s) * p))
    return round(s[idx], 3)


def bench_http_warm(port: int, path: str, body: str, n: int = 80) -> dict[str, float]:  # not money
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = {"Content-Type": "application/json", "Connection": "keep-alive"}
    # warmup
    for _ in range(5):
        conn.request("POST", path, body=body, headers=hdrs)
        conn.getresponse().read()
    lats = []
    t_all = time.perf_counter()
    for _ in range(n):
        t0 = time.perf_counter()
        conn.request("POST", path, body=body, headers=hdrs)
        resp = conn.getresponse()
        resp.read()
        assert resp.status == 200, f"{path} returned {resp.status}"
        lats.append((time.perf_counter() - t0) * 1000.0)  # not money
    wall = time.perf_counter() - t_all
    conn.close()
    return {
        "n": n,
        "p50_ms": _pct(lats, 0.50),  # not money
        "p95_ms": _pct(lats, 0.95),  # not money
        "max_ms": round(max(lats), 3),
        "rps": round(n / wall, 1),
    }


def bench_burst(port: int, path: str, body: str, concurrency: int = 30) -> dict[str, float]:  # not money
    def _one(_: int) -> float:  # not money
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        t0 = time.perf_counter()
        c.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        r.read()
        c.close()
        assert r.status == 200
        return (time.perf_counter() - t0) * 1000.0  # not money

    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
        lats = list(ex.map(_one, range(concurrency)))
    wall = (time.perf_counter() - t0) * 1000.0  # not money
    return {"concurrency": concurrency, "wall_ms": round(wall, 2), "p50_ms": _pct(lats, 0.50), "p95_ms": _pct(lats, 0.95)}  # not money


def main() -> int:
    # 1. Legacy Python ENGINE_PROTOCOL_V1 server (n=20 respects anon 30/min limit)
    leg_srv = create_legacy_server(host="127.0.0.1", port=0, db_path=":memory:", pbkdf2_iterations=1000, warm_workers=True)
    leg_t = threading.Thread(target=leg_srv.serve_forever, daemon=True)
    leg_t.start()
    leg_srv2 = create_legacy_server(host="127.0.0.1", port=0, db_path=":memory:", pbkdf2_iterations=1000, warm_workers=True)
    leg_t2 = threading.Thread(target=leg_srv2.serve_forever, daemon=True)
    leg_t2.start()
    from rulepacks._contracts.RETURN_INPUT_V1.reference_model import from_golden_case
    golden = json.loads((REPO_ROOT / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"))
    leg_body = json.dumps({"ici": from_golden_case(golden["cases"][10]), "include_workings": True})

    # 2. AutoCA v2 C++20 daemon server
    ac_srv = create_autoca_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=4)
    ac_t = threading.Thread(target=ac_srv.serve_forever, daemon=True)
    ac_t.start()
    ac_body = json.dumps({"return_data": PRESETS["salaried_tech_18l"]["payload"]})
    raw_pool = CppEnginePool(size=1)
    raw_pool.warm()
    raw_lats = []
    for _ in range(500):
        t0 = time.perf_counter()
        out = raw_pool.compute(PRESETS["hni_surcharge_property"]["payload"])
        assert out["ok"]
        raw_lats.append((time.perf_counter() - t0) * 1000.0)  # not money
    raw_pool.close()

    try:
        report = {
            "status": "NOT_REPRESENTATIVE",
            "hardware": f"{platform.system()} {platform.machine()} / Python {platform.python_version()}",
            "legacy_python_engine_http_warm": bench_http_warm(leg_srv.server_address[1], "/api/v1/compute", leg_body, n=20),
            "autoca_cpp20_compute_plus_optimizer_http_warm": bench_http_warm(ac_srv.server_address[1], "/api/v2/compute", ac_body, n=80),
            "autoca_cpp20_daemon_ipc_only_hni_500_calls": {"p50_ms": _pct(raw_lats, 0.50), "p95_ms": _pct(raw_lats, 0.95)},  # not money
            "legacy_python_burst_30": bench_burst(leg_srv2.server_address[1], "/api/v1/compute", leg_body, concurrency=30),
            "autoca_cpp20_burst_30": bench_burst(ac_srv.server_address[1], "/api/v2/compute", ac_body, concurrency=30),
        }
        print(json.dumps(report, indent=2))
    finally:
        leg_srv.shutdown()
        leg_srv.server_close()
        leg_srv.tax_app.engine.close()
        leg_srv.tax_app.store.close()
        leg_srv2.shutdown()
        leg_srv2.server_close()
        leg_srv2.tax_app.engine.close()
        leg_srv2.tax_app.store.close()
        ac_srv.shutdown()
        ac_srv.server_close()
        ac_srv.pool.close()
        ac_srv.store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
