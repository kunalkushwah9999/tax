"""Python stdlib load test harness for TaxDesk API (NOT_REPRESENTATIVE synthetic tool)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes
from datetime import datetime, timezone
from decimal import Decimal
import http.client
import json
import os
from pathlib import Path
import platform
import random
import re
import sys
import tempfile
import threading
import time
from typing import Any
from urllib.parse import urlparse

OPS_LT_DIR = Path(__file__).resolve().parent
REPO_ROOT = OPS_LT_DIR.parent.parent
TOOL_VERSION = "1.1.0"

SCENARIO_NAMES = (
    "anonymous_compute",
    "register",
    "login",
    "register_login",
    "return_compute",
    "returns_list",
)

CAPACITY_CLAIM_GUARD_RE = re.compile(
    r"(?i)\b(?:supports?|handles?|can\s+handle|proven\s+for|capacity\s+of)\s+[0-9][0-9.,\s]*(?:(?:lakh|crore|concurrent)\s+)*(?:users?|sessions?)\b"
)


class CapacityClaimViolation(ValueError):
    """Raised if any generated report or hardware note contains forbidden user-capacity phrasing."""


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def assert_no_capacity_overclaim(text: str) -> None:
    """Hard-coded sentence guard refusing any report text that claims supported user counts."""
    m = CAPACITY_CLAIM_GUARD_RE.search(text)
    if m:
        raise CapacityClaimViolation(f"Forbidden capacity claim text matched: {m.group(0)!r}")


def _percentile(sorted_vals: list[int], pct: int) -> int:
    if not sorted_vals:
        return 0
    idx = min(len(sorted_vals) - 1, max(0, (len(sorted_vals) * pct + 99) // 100 - 1))
    return sorted_vals[idx]


def _classify_target(base_url: str) -> str:
    host = (urlparse(base_url).hostname or "").strip().lower()
    if host in ("127.0.0.1", "localhost", "::1"):
        return "localhost"
    return "remote"


def collect_hardware_info(proc_root: Path = Path("/proc")) -> dict[str, Any]:
    """Collect honest CPU model, logical cores, and RAM bytes using stdlib /proc or Windows API."""
    cores = os.cpu_count() or 1
    cpu_model = platform.processor() or platform.machine() or "UNKNOWN_CPU"
    ram_bytes: int | None = None

    cpuinfo = proc_root / "cpuinfo"
    meminfo = proc_root / "meminfo"
    if cpuinfo.is_file():
        for ln in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.lower().startswith("model name") and ":" in ln:
                cpu_model = ln.split(":", 1)[1].strip()
                break
    elif os.name == "nt":
        try:
            import winreg  # stdlib on Windows

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if isinstance(val, str) and val.strip():
                    cpu_model = val.strip()
        except OSError:
            pass

    if meminfo.is_file():
        for ln in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.startswith("MemTotal:"):
                parts = ln.split()
                if len(parts) >= 2 and parts[1].isascii() and parts[1].isdigit():
                    ram_bytes = int(parts[1]) * 1024
                break
    elif os.name == "nt":
        try:
            st = _MemoryStatusEx()
            st.dwLength = ctypes.sizeof(_MemoryStatusEx)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                ram_bytes = int(st.ullTotalPhys)
        except OSError:
            pass

    return {
        "cpu_model": cpu_model,
        "logical_cores": cores,
        "ram_bytes": ram_bytes,
        "platform": platform.platform(),
    }


def sample_proc_metrics(pid: int | None, proc_root: Path = Path("/proc")) -> dict[str, Any]:
    """Read Linux /proc/<pid> CPU seconds and RSS KiB if present; skip cleanly otherwise."""
    if pid is None or pid <= 0:
        return {"status": "SKIPPED_NO_PID", "cpu_seconds": None, "rss_kb": None}
    stat_path = proc_root / str(pid) / "stat"
    status_path = proc_root / str(pid) / "status"
    if not stat_path.is_file():
        return {"status": "SKIPPED_NO_PROC", "cpu_seconds": None, "rss_kb": None}

    cpu_seconds: float | None = None  # not money
    rss_kb: int | None = None
    try:
        stat_txt = stat_path.read_text(encoding="utf-8", errors="replace").strip()
        rparen = stat_txt.rfind(")")
        if rparen != -1:
            fields = stat_txt[rparen + 2 :].split()
            if len(fields) >= 13:
                utime = int(fields[11])
                stime = int(fields[12])
                ticks = 100
                if hasattr(os, "sysconf"):
                    try:
                        ticks = int(os.sysconf("SC_CLK_TCK"))
                    except (ValueError, OSError):
                        ticks = 100
                cpu_seconds = round((utime + stime) / max(1, ticks), 3)  # not money
    except (OSError, ValueError):
        cpu_seconds = None

    if status_path.is_file():
        try:
            for ln in status_path.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.startswith("VmRSS:"):
                    parts = ln.split()
                    if len(parts) >= 2 and parts[1].isascii() and parts[1].isdigit():
                        rss_kb = int(parts[1])
                    break
        except (OSError, ValueError):
            rss_kb = None

    return {"status": "MEASURED", "cpu_seconds": cpu_seconds, "rss_kb": rss_kb}


def _load_sample_ici() -> dict[str, Any]:
    repo_sample = REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json"
    local_sample = OPS_LT_DIR / "sample_ici_v01.json"
    target = repo_sample if repo_sample.is_file() else local_sample
    return json.loads(target.read_text(encoding="utf-8"), parse_float=Decimal)


def parse_ramp_stages(spec: str) -> list[tuple[int, float]]:  # not money
    """Parse stage specification like '1:2s,2:8s' into [(concurrency, seconds), ...]."""
    stages: list[tuple[int, float]] = []  # not money
    for part in spec.split(","):
        piece = part.strip()
        if not piece:
            continue
        if ":" not in piece:
            raise ValueError(f"Invalid ramp stage {piece!r}; expected CONC:SECSs")
        c_raw, d_raw = piece.split(":", 1)
        conc = int(c_raw.strip())
        d_clean = d_raw.strip().lower().rstrip("s")
        secs = float(d_clean)  # not money
        if conc <= 0 or secs <= 0:  # not money
            raise ValueError(f"Ramp stage concurrency and duration must be > 0: {piece!r}")
        stages.append((conc, secs))
    if not stages:
        raise ValueError("Empty ramp stage specification")
    return stages


def _http_call(
    host: str,
    port: int,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    headers: dict[str, str],
) -> tuple[int, dict[str, Any] | None, int]:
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
        parsed: dict[str, Any] | None = None
        if data_bytes:
            try:
                loaded = json.loads(data_bytes.decode("utf-8"))
                if isinstance(loaded, dict):
                    parsed = loaded
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = None
        return resp.status, parsed, ms
    finally:
        conn.close()


def run_loadtest(
    base_url: str,
    *,
    concurrency: int = 2,
    iterations_per_worker: int = 2,
    think_ms: int = 0,
    seed: int = 12345,
    ramp_stages: list[tuple[int, float]] | None = None,  # not money
    server_pid: int | None = None,
    proc_root: Path = Path("/proc"),
    target_hardware_note: str | None = None,
    sample_ici: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute synthetic scenarios against base_url and return honest NOT_REPRESENTATIVE report."""
    if target_hardware_note is not None:
        assert_no_capacity_overclaim(target_hardware_note)

    u = urlparse(base_url)
    host = u.hostname or "127.0.0.1"
    port = u.port or (443 if u.scheme == "https" else 80)
    target_kind = _classify_target(base_url)
    v01 = _load_sample_ici() if sample_ici is None else sample_ici

    latencies_by_op: dict[str, list[int]] = {k: [] for k in SCENARIO_NAMES}
    err_by_op: dict[str, int] = {k: 0 for k in SCENARIO_NAMES}
    rl429_by_op: dict[str, int] = {k: 0 for k in SCENARIO_NAMES}
    errors: list[str] = []
    req_lock = threading.Lock()
    total_requests = 0

    def _record(op: str, ms: int, *, ok: bool, is_429: bool, err_msg: str = "") -> None:
        nonlocal total_requests
        with req_lock:
            total_requests += 1
            latencies_by_op[op].append(ms)
            if is_429:
                rl429_by_op[op] += 1
            elif not ok:
                err_by_op[op] += 1
                if err_msg:
                    errors.append(err_msg)

    def _run_journey(stage_idx: int, wid: int, seq: int, rng: random.Random) -> None:
        try:
            # 1. Anonymous calculator POST /api/v1/compute
            st, _, ms = _http_call(host, port, "POST", "/api/v1/compute", {"ici": v01}, {})
            _record(
                "anonymous_compute",
                ms,
                ok=(st == 200),
                is_429=(st == 429),
                err_msg=f"anon:{st}" if st not in (200, 429) else "",
            )

            # 2. Register & 3. Login (deterministic seeded synthetic account)
            tok_hex = f"{rng.getrandbits(32):08x}"
            pw_hex = f"{rng.getrandbits(48):012x}"
            email = f"lt_{stage_idx}_{wid}_{seq}_{tok_hex}@example.invalid"
            pw = f"LoadTest#{pw_hex}"

            st_r, _, ms_r = _http_call(
                host,
                port,
                "POST",
                "/api/v1/auth/register",
                {"email": email, "password": pw, "accepts_notice_version": "v1"},
                {},
            )
            _record(
                "register",
                ms_r,
                ok=(st_r == 201),
                is_429=(st_r == 429),
                err_msg=f"register:{st_r}" if st_r not in (201, 429) else "",
            )
            if st_r != 201:
                with req_lock:
                    latencies_by_op["register_login"].append(ms_r)
                    if st_r == 429:
                        rl429_by_op["register_login"] += 1
                    else:
                        err_by_op["register_login"] += 1
                return

            st_l, tok_obj, ms_l = _http_call(
                host,
                port,
                "POST",
                "/api/v1/auth/login",
                {"email": email, "password": pw},
                {},
            )
            _record(
                "login",
                ms_l,
                ok=(st_l == 200 and bool(tok_obj and "access_token" in tok_obj)),
                is_429=(st_l == 429),
                err_msg=f"login:{st_l}" if st_l not in (200, 429) else "",
            )

            # Record legacy register_login compatibility aggregate separately from total_requests
            with req_lock:
                latencies_by_op["register_login"].append(ms_r + ms_l)
                if st_r == 429 or st_l == 429:
                    rl429_by_op["register_login"] += 1
                elif st_r != 201 or st_l != 200 or not tok_obj:
                    err_by_op["register_login"] += 1

            if st_r != 201 or st_l != 200 or not tok_obj or "access_token" not in tok_obj:
                return

            tok = str(tok_obj["access_token"])
            auth_h = {"Authorization": f"Bearer {tok}"}

            # 4. Create return + compute within return
            k_ret = f"lt_ret_{stage_idx}_{wid}_{seq}_{rng.getrandbits(32):08x}"
            st_cr, ret_obj, _ = _http_call(
                host,
                port,
                "POST",
                "/api/v1/returns",
                {"period": "AY2026-27"},
                {**auth_h, "Idempotency-Key": k_ret},
            )
            if st_cr != 201 or not ret_obj or "id" not in ret_obj:
                _record(
                    "return_compute",
                    0,
                    ok=False,
                    is_429=(st_cr == 429),
                    err_msg=f"create_ret:{st_cr}" if st_cr != 429 else "",
                )
                return

            rid = str(ret_obj["id"])
            k_cmp = f"lt_cmp_{stage_idx}_{wid}_{seq}_{rng.getrandbits(32):08x}"
            st_c, _, ms_c = _http_call(
                host,
                port,
                "POST",
                f"/api/v1/returns/{rid}/compute",
                {"include_workings": True},
                {**auth_h, "Idempotency-Key": k_cmp},
            )
            _record(
                "return_compute",
                ms_c,
                ok=(st_c == 201),
                is_429=(st_c == 429),
                err_msg=f"ret_comp:{st_c}" if st_c not in (201, 429) else "",
            )

            # 5. Paginated list returns
            st_ls, _, ms_ls = _http_call(host, port, "GET", "/api/v1/returns?limit=10", None, auth_h)
            _record(
                "returns_list",
                ms_ls,
                ok=(st_ls == 200),
                is_429=(st_ls == 429),
                err_msg=f"list:{st_ls}" if st_ls not in (200, 429) else "",
            )
        except Exception as exc:
            _record("anonymous_compute", 0, ok=False, is_429=False, err_msg=str(exc))

    stages_run: list[dict[str, Any]] = []
    if ramp_stages:
        for s_idx, (st_conc, st_secs) in enumerate(ramp_stages):
            deadline = time.monotonic() + float(st_secs)  # not money

            def _stage_worker(wid: int) -> None:
                rng = random.Random(seed + (s_idx * 10007) + wid)
                if think_ms > 0 and wid > 0:
                    time.sleep(min(0.25, (wid * 50) / 1000))  # not money
                seq = 0
                while time.monotonic() < deadline:
                    _run_journey(s_idx, wid, seq, rng)
                    seq += 1
                    if think_ms > 0 and time.monotonic() < deadline:
                        rem = max(0.0, deadline - time.monotonic())  # not money
                        time.sleep(min(rem, think_ms / 1000))  # not money

            with ThreadPoolExecutor(max_workers=st_conc) as ex:
                list(ex.map(_stage_worker, range(st_conc)))
            stages_run.append({"stage": s_idx, "concurrency": st_conc, "duration_s": st_secs})
    else:
        def _iter_worker(wid: int) -> None:
            rng = random.Random(seed + wid)
            if think_ms > 0 and wid > 0:
                time.sleep((wid * 50) / 1000)  # not money
            for seq in range(iterations_per_worker):
                _run_journey(0, wid, seq, rng)
                if think_ms > 0:
                    time.sleep(think_ms / 1000)  # not money

        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            list(ex.map(_iter_worker, range(concurrency)))

    summary: dict[str, dict[str, Any]] = {}
    for op in SCENARIO_NAMES:
        s_vals = sorted(latencies_by_op[op])
        summary[op] = {
            "count": len(s_vals),
            "error_count": err_by_op[op],
            "rate_limited_429_count": rl429_by_op[op],
            "p50_ms": _percentile(s_vals, 50),
            "p95_ms": _percentile(s_vals, 95),
            "p99_ms": _percentile(s_vals, 99),
            "max_ms": s_vals[-1] if s_vals else 0,
        }

    total_errors = sum(err_by_op[k] for k in ("anonymous_compute", "register", "login", "return_compute", "returns_list"))
    total_429 = sum(rl429_by_op[k] for k in ("anonymous_compute", "register", "login", "return_compute", "returns_list"))
    err_rate = round(total_errors / total_requests, 6) if total_requests else 0.0  # not money

    status = "NOT_REPRESENTATIVE" if target_hardware_note is None else "TARGET_HARDWARE_MEASURED"
    disclaimer = (
        "Synthetic loopback/non-target measurement only (NOT_REPRESENTATIVE); never asserts user capacity."
        if target_hardware_note is None
        else f"Measured with explicit target hardware note ({target_hardware_note}); never asserts user capacity."
    )

    rep: dict[str, Any] = {
        "schema_version": "1.1",
        "status": status,
        "disclaimer": disclaimer,
        "measured_on": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target": target_kind,
        "hardware": collect_hardware_info(proc_root=proc_root),
        "tool": "ops/loadtest/load_runner.py (stdlib)",
        "tool_version": TOOL_VERSION,
        "seed": seed,
        "think_ms": think_ms,
        "concurrency": concurrency if not ramp_stages else max(c for c, _ in ramp_stages),
        "iterations_per_worker": 0 if ramp_stages else iterations_per_worker,
        "ramp_stages": stages_run,
        "total_requests": total_requests,
        "error_count": total_errors,
        "error_rate": err_rate,
        "rate_limited_429_count": total_429,
        "errors": errors[:10],
        "server_process": sample_proc_metrics(server_pid, proc_root=proc_root),
        "scenarios": summary,
    }
    if target_hardware_note is not None:
        rep["target_hardware_note"] = target_hardware_note

    assert_no_capacity_overclaim(json.dumps(rep, sort_keys=True))
    return rep


def run_self_test(
    *,
    repo_root: Path = REPO_ROOT,
    duration_s: float = 10.0,  # not money
    concurrency: int = 2,
    think_ms: int = 2200,
    seed: int = 12345,
) -> dict[str, Any]:
    """Start the real TaxDesk HTTP + SQLite server in a temp dir and execute low load cleanly."""
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from integration.platform.server import create_server  # noqa: E402

    with tempfile.TemporaryDirectory() as td:
        db_file = Path(td) / "self_test.db"
        srv = create_server("127.0.0.1", 0, str(db_file), pbkdf2_iterations=1000, warm_workers=True)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            return run_loadtest(
                f"http://127.0.0.1:{port}",
                concurrency=concurrency,
                think_ms=think_ms,
                seed=seed,
                ramp_stages=[(concurrency, duration_s)],
                server_pid=os.getpid(),
            )
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run stdlib TaxDesk loadtest (NOT_REPRESENTATIVE).")
    p.add_argument("--url", default="http://127.0.0.1:8790")
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument("--iterations", type=int, default=2)
    p.add_argument("--think-ms", type=int, default=0)
    p.add_argument("--seed", type=int, default=12345)
    p.add_argument("--ramp-stages", default=None, help="Optional e.g. 1:2s,2:8s")
    p.add_argument("--server-pid", type=int, default=None)
    p.add_argument("--target-hardware-note", default=None)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--self-test-seconds", type=float, default=10.0)  # not money
    args = p.parse_args(argv)

    if args.self_test:
        rep = run_self_test(duration_s=args.self_test_seconds, seed=args.seed)
    else:
        stages = parse_ramp_stages(args.ramp_stages) if args.ramp_stages else None
        rep = run_loadtest(
            args.url,
            concurrency=args.concurrency,
            iterations_per_worker=args.iterations,
            think_ms=args.think_ms,
            seed=args.seed,
            ramp_stages=stages,
            server_pid=args.server_pid,
            target_hardware_note=args.target_hardware_note,
        )
    out_txt = json.dumps(rep, indent=2, sort_keys=True)
    assert_no_capacity_overclaim(out_txt)
    print(out_txt)
    return 0 if rep["error_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
