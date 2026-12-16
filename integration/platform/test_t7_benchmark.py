"""Tests for T7 loopback benchmark harness and lock-free auth/compute optimizations."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.benchmark import run_benchmark  # noqa: E402
from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402
from integration.platform.strict_json import RequestEdgeError  # noqa: E402
from ops.loadtest.load_runner import assert_no_capacity_overclaim  # noqa: E402


class BenchmarkAndConcurrencyTests(unittest.TestCase):
    """Verify T7 benchmark metadata/guards and lock-free PBKDF2 correctness under contention."""

    def test_fast_loopback_benchmark_report_contract(self) -> None:
        rep = run_benchmark(
            pbkdf2_iterations=200,
            warm_count=10,
            burst_count=30,
            auth_users=4,
            loadtest_concurrency=2,
            loadtest_iterations=1,
        )
        self.assertEqual(rep["status"], "NOT_REPRESENTATIVE")
        self.assertIn("cpu_model", rep["hardware"])
        self.assertIn("measured_on", rep)
        self.assertIn("python_version", rep)
        self.assertEqual(rep["workloads"]["parallel_burst_compute"]["http_200_count"], 30)
        self.assertEqual(rep["workloads"]["parallel_burst_compute"]["non_200_count"], 0)
        self.assertEqual(rep["ops_loadtest_stage"]["error_count"], 0)
        assert_no_capacity_overclaim(json.dumps(rep, sort_keys=True))

    def test_concurrent_wrong_login_lockout_after_lock_release(self) -> None:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=500)
        try:
            good_pw = "LockConc#" + str(12345678)
            bad_pw = "WrongConc#" + str(87654321)
            st.register(
                email="conc@example.invalid",
                password=good_pw,
                display_name="Conc User",
                accepts_notice_version="v1",
                request_id="req_c_reg",
                ip="127.0.0.1",
            )

            def _attempt(_: int) -> int:
                try:
                    st.login(email="conc@example.invalid", password=bad_pw, totp_code=None, request_id="req_bf", ip="10.1.2.3")
                    return 200
                except RequestEdgeError as exc:
                    return exc.status

            with ThreadPoolExecutor(max_workers=6) as ex:
                codes = list(ex.map(_attempt, range(6)))
            self.assertEqual(codes, [401] * 6)
            with self.assertRaises(RequestEdgeError):
                st.login(email="conc@example.invalid", password=good_pw, totp_code=None, request_id="req_lck", ip="10.1.2.3")
        finally:
            st.close()

    def test_fast_openapi_projection_matches_claims_false(self) -> None:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        pool = EngineWorkerPool(REPO_ROOT, size=1)
        app = TaxDeskApp(st, pool)
        try:
            v01 = json.loads((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"))
            resp = app.handle(
                "POST",
                "/api/v1/compute",
                {"Content-Type": "application/json; charset=utf-8"},
                json.dumps({"ici": v01}).encode("utf-8"),
            )
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.body.decode("utf-8"))
            self.assertTrue(all(v is False for v in body["claims"].values()))
            asm = [p for p in body["packs"] if p["pack_id"] == "ASSEMBLER_FY2526"]
            self.assertEqual(len(asm), 1)
            self.assertEqual(asm[0]["results"]["comparison"]["cheaper_regime"], "NEW")
        finally:
            pool.close()
            st.close()


if __name__ == "__main__":
    unittest.main()
