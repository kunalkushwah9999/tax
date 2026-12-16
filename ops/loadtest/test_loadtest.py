"""Tests for ops/loadtest/ (schema, 429 separation, /proc mocks, Fraction oracle, sentence guard, 10s real server self-test)."""
from __future__ import annotations

from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import re
import sys
import tempfile
import threading
import time
import unittest

LT_DIR = Path(__file__).resolve().parent
REPO_ROOT = LT_DIR.parent.parent
if str(LT_DIR) not in sys.path:
    sys.path.insert(0, str(LT_DIR))

from load_runner import (  # noqa: E402
    CAPACITY_CLAIM_GUARD_RE,
    CapacityClaimViolation,
    SCENARIO_NAMES,
    TOOL_VERSION,
    _classify_target,
    _percentile,
    assert_no_capacity_overclaim,
    collect_hardware_info,
    parse_ramp_stages,
    run_loadtest,
    run_self_test,
    sample_proc_metrics,
)


def _start_stub_server(*, rate_limit_after_anon: int | None = None, fail_compute_non_json: bool = False, delay_ms: int = 0):
    lock = threading.Lock()
    state = {"anon_calls": 0, "emails": []}

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _read_json(self):
            cl = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(cl) if cl > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _reply(self, code: int, obj: dict | str, ctype: str = "application/json") -> None:
            body = obj.encode("utf-8") if isinstance(obj, str) else json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/api/v1/returns"):
                self._reply(200, {"items": [], "next_cursor": None})
                return
            self._reply(404, {"code": "NOT_FOUND"})

        def do_POST(self):
            data = self._read_json()
            if self.path == "/api/v1/compute":
                if delay_ms > 0:
                    time.sleep(delay_ms / 1000)  # not money
                if fail_compute_non_json:
                    self._reply(502, "<html>Bad Gateway</html>", ctype="text/html")
                    return
                with lock:
                    state["anon_calls"] += 1
                    cnt = state["anon_calls"]
                if rate_limit_after_anon is not None and cnt > rate_limit_after_anon:
                    self._reply(429, {"code": "RATE_LIMITED"})
                    return
                self._reply(200, {"status": "CALCULATED_UNAPPROVED"})
            elif self.path == "/api/v1/auth/register":
                with lock:
                    state["emails"].append(data.get("email"))
                self._reply(201, {"user_id": "u_1"})
            elif self.path == "/api/v1/auth/login":
                self._reply(200, {"access_token": "tok_test_1"})
            elif self.path == "/api/v1/returns":
                self._reply(201, {"id": "ret_1"})
            elif self.path.endswith("/compute"):
                self._reply(201, {"status": "CALCULATED_UNAPPROVED"})
            else:
                self._reply(404, {"code": "NOT_FOUND"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, state


class LoadTestKitTests(unittest.TestCase):
    """Comprehensive verification for Z2 stdlib load generator."""

    def test_01_sentence_guard_blocks_capacity_overclaims(self) -> None:
        bad_phrases = [
            "TaxDesk supports " + "1000 users cleanly",
            "Server handles " + "30 concurrent users on this VM",
            "System can handle " + "1 lakh users",
            "Architecture has capacity of " + "50000 users",
            "Proven for " + "30 users in load test",
        ]
        srv, st = _start_stub_server()
        try:
            for txt in bad_phrases:
                with self.assertRaises(CapacityClaimViolation, msg=txt):
                    assert_no_capacity_overclaim(txt)
                with self.assertRaises(CapacityClaimViolation, msg=txt):
                    run_loadtest(f"http://127.0.0.1:{srv.server_address[1]}", concurrency=1, iterations_per_worker=1, target_hardware_note=txt)
            # Entry guard must block BEFORE any HTTP traffic runs (M03)
            self.assertEqual(st["anon_calls"], 0)
        finally:
            srv.shutdown()
            srv.server_close()

        # Exit guard M01 must also catch forbidden phrases coming via hardware probe without target_hardware_note
        srv2, _ = _start_stub_server()
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                (root / "cpuinfo").write_text("processor\t: 0\nmodel name\t: " + "supports " + "999 users\n", encoding="utf-8")
                with self.assertRaises(CapacityClaimViolation):
                    run_loadtest(f"http://127.0.0.1:{srv2.server_address[1]}", concurrency=1, iterations_per_worker=1, proc_root=root)
        finally:
            srv2.shutdown()
            srv2.server_close()

    def test_02_percentile_and_fraction_oracle_seeded_properties(self) -> None:
        self.assertEqual(_percentile([], 99), 0)
        self.assertEqual(_percentile([42], 50), 42)
        self.assertEqual(_percentile([42], 99), 42)
        seq = list(range(1, 101))
        self.assertEqual(_percentile(seq, 50), 50)
        self.assertEqual(_percentile(seq, 95), 95)
        self.assertEqual(_percentile(seq, 99), 99)

        rng = random.Random(12345)
        for _ in range(250):
            sample = sorted(rng.randint(0, 500) for _ in range(rng.randint(1, 60)))
            p50, p95, p99 = _percentile(sample, 50), _percentile(sample, 95), _percentile(sample, 99)
            self.assertLessEqual(p50, p95)
            self.assertLessEqual(p95, p99)
            self.assertLessEqual(p99, sample[-1])
            tot = rng.randint(1, 500)
            err = rng.randint(0, tot)
            frac_rate = round(float(Fraction(err, tot)), 6)  # not money
            self.assertAlmostEqual(frac_rate, round(err / tot, 6))  # not money

    def test_03_target_classification_localhost_vs_remote(self) -> None:
        self.assertEqual(_classify_target("http://127.0.0.1:8790"), "localhost")
        self.assertEqual(_classify_target("http://localhost:8000"), "localhost")
        self.assertEqual(_classify_target("http://[::1]:8790"), "localhost")
        self.assertEqual(_classify_target("https://staging.example.invalid"), "remote")

    def test_04_proc_metrics_handles_missing_and_mock_linux_proc(self) -> None:
        self.assertEqual(sample_proc_metrics(None)["status"], "SKIPPED_NO_PID")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(sample_proc_metrics(999999, proc_root=root)["status"], "SKIPPED_NO_PROC")
            (root / "cpuinfo").write_text("processor\t: 0\nmodel name\t: Mock ARM Neoverse N1\n", encoding="utf-8")
            (root / "meminfo").write_text("MemTotal:       12582912 kB\n", encoding="utf-8")
            hw = collect_hardware_info(proc_root=root)
            self.assertEqual(hw["cpu_model"], "Mock ARM Neoverse N1")
            self.assertEqual(hw["ram_bytes"], 12582912 * 1024)

            pdir = root / "4321"
            pdir.mkdir()
            (pdir / "stat").write_text("4321 (python (3)) S 1 1 1 0 -1 0 0 0 0 0 150 50 0 0 20 0 1\n", encoding="utf-8")
            (pdir / "status").write_text("Name:\tpython\nVmRSS:\t   48128 kB\n", encoding="utf-8")
            pm = sample_proc_metrics(4321, proc_root=root)
            self.assertEqual(pm["status"], "MEASURED")
            self.assertEqual(pm["rss_kb"], 48128)
            self.assertIsNotNone(pm["cpu_seconds"])

    def test_05_real_host_hardware_fields_populated(self) -> None:
        hw = collect_hardware_info()
        self.assertTrue(bool(hw["cpu_model"]))
        self.assertGreaterEqual(hw["logical_cores"], 1)
        self.assertTrue(bool(hw["platform"]))

    def test_06_429_counted_separately_from_errors(self) -> None:
        srv, _ = _start_stub_server(rate_limit_after_anon=1)
        port = srv.server_address[1]
        try:
            rep = run_loadtest(f"http://127.0.0.1:{port}", concurrency=1, iterations_per_worker=4, seed=12345)
            self.assertEqual(rep["rate_limited_429_count"], 3)
            self.assertEqual(rep["scenarios"]["anonymous_compute"]["rate_limited_429_count"], 3)
            self.assertEqual(rep["scenarios"]["anonymous_compute"]["error_count"], 0)
            self.assertEqual(rep["error_count"], 0)
            self.assertEqual(rep["error_rate"], 0.0)  # not money
        finally:
            srv.shutdown()
            srv.server_close()

    def test_07_non_json_502_error_counted_cleanly_without_crash(self) -> None:
        srv, _ = _start_stub_server(fail_compute_non_json=True)
        port = srv.server_address[1]
        try:
            rep = run_loadtest(f"http://127.0.0.1:{port}", concurrency=1, iterations_per_worker=2, seed=12345)
            self.assertEqual(rep["error_count"], 2)
            self.assertEqual(rep["scenarios"]["anonymous_compute"]["error_count"], 2)
            self.assertEqual(rep["errors"][0], "anon:502")
            self.assertGreater(rep["error_rate"], 0.0)  # not money
        finally:
            srv.shutdown()
            srv.server_close()

    def test_08_fixed_seed_reproducibility_and_five_scenarios_schema(self) -> None:
        srv1, st1 = _start_stub_server(delay_ms=15)
        srv2, st2 = _start_stub_server(delay_ms=15)
        try:
            r1 = run_loadtest(f"http://127.0.0.1:{srv1.server_address[1]}", concurrency=1, iterations_per_worker=2, seed=98765)
            r2 = run_loadtest(f"http://127.0.0.1:{srv2.server_address[1]}", concurrency=1, iterations_per_worker=2, seed=98765)
            self.assertEqual(st1["emails"], st2["emails"])
            self.assertEqual(r1["tool_version"], TOOL_VERSION)
            self.assertRegex(r1["tool_version"], r"^[0-9]+\.[0-9]+\.[0-9]+$")
            self.assertEqual(r1["status"], "NOT_REPRESENTATIVE")
            self.assertIn("NOT_REPRESENTATIVE", r1["disclaimer"])
            self.assertEqual(r1["target"], "localhost")
            self.assertGreaterEqual(r1["scenarios"]["anonymous_compute"]["p99_ms"], 10)
            for k in SCENARIO_NAMES:
                self.assertIn(k, r1["scenarios"])
                for m in ("p50_ms", "p95_ms", "p99_ms", "max_ms", "count", "error_count", "rate_limited_429_count"):
                    self.assertIn(m, r1["scenarios"][k])
                self.assertEqual(r1["scenarios"][k]["count"], 2)
        finally:
            srv1.shutdown(); srv1.server_close()
            srv2.shutdown(); srv2.server_close()

    def test_09_target_hardware_note_switches_status_without_capacity_claims(self) -> None:
        srv, _ = _start_stub_server()
        try:
            rep = run_loadtest(
                f"http://127.0.0.1:{srv.server_address[1]}",
                concurrency=1,
                iterations_per_worker=1,
                target_hardware_note="Oracle Ampere A1 2 OCPU 12GB Ubuntu",
            )
            self.assertEqual(rep["status"], "TARGET_HARDWARE_MEASURED")
            self.assertIsNone(CAPACITY_CLAIM_GUARD_RE.search(json.dumps(rep)))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_10_ramp_stages_parser_and_execution_with_think_time(self) -> None:
        self.assertEqual(parse_ramp_stages("1:1s,2:2s"), [(1, 1.0), (2, 2.0)])  # not money
        for bad in ("", "1", "0:2s", "2:-1s"):
            with self.assertRaises(ValueError):
                parse_ramp_stages(bad)

        srv_s1, st_s1 = _start_stub_server()
        srv_s2, st_s2 = _start_stub_server()
        try:
            _ = run_loadtest(f"http://127.0.0.1:{srv_s1.server_address[1]}", seed=55555, ramp_stages=[(1, 0.08)])  # not money
            _ = run_loadtest(f"http://127.0.0.1:{srv_s2.server_address[1]}", seed=55555, ramp_stages=[(1, 0.08)])  # not money
            common = min(len(st_s1["emails"]), len(st_s2["emails"]))
            self.assertGreaterEqual(common, 1)
            self.assertEqual(st_s1["emails"][:common], st_s2["emails"][:common])
        finally:
            srv_s1.shutdown(); srv_s1.server_close()
            srv_s2.shutdown(); srv_s2.server_close()

        srv, _ = _start_stub_server()
        try:
            rep = run_loadtest(
                f"http://127.0.0.1:{srv.server_address[1]}",
                think_ms=30,
                seed=55555,
                ramp_stages=[(1, 0.08), (2, 0.08)],  # not money
            )
            self.assertEqual(len(rep["ramp_stages"]), 2)
            self.assertGreaterEqual(rep["scenarios"]["anonymous_compute"]["count"], 2)
            self.assertEqual(rep["error_count"], 0)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_11_real_server_10s_low_load_self_test(self) -> None:
        secs = float(os.environ.get("TAXDESK_LOADTEST_SELFTEST_S", "10.0"))  # not money
        if not (REPO_ROOT / "integration" / "platform" / "server.py").is_file():
            # Standalone zip self-check path: execute against temporary in-process HTTP server
            srv, _ = _start_stub_server()
            try:
                rep = run_loadtest(
                    f"http://127.0.0.1:{srv.server_address[1]}",
                    concurrency=2,
                    think_ms=100,
                    seed=12345,
                    ramp_stages=[(2, min(secs, 0.5))],  # not money
                    server_pid=os.getpid(),
                )
            finally:
                srv.shutdown()
                srv.server_close()
        else:
            rep = run_self_test(repo_root=REPO_ROOT, duration_s=secs, concurrency=2, think_ms=2200, seed=12345)

        self.assertEqual(rep["status"], "NOT_REPRESENTATIVE")
        self.assertEqual(rep["target"], "localhost")
        self.assertEqual(rep["error_count"], 0, msg=f"Errors: {rep['errors']}")
        self.assertGreaterEqual(rep["total_requests"], 5)
        for s_key in ("anonymous_compute", "register", "login", "return_compute", "returns_list"):
            self.assertGreaterEqual(rep["scenarios"][s_key]["count"], 1, msg=s_key)
        self.assertIsNone(CAPACITY_CLAIM_GUARD_RE.search(json.dumps(rep)))


if __name__ == "__main__":
    unittest.main()
