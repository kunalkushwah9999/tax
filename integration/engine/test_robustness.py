"""Engine robustness tests covering crash, timeout, pool exhaustion, frames, shutdown, and tamper (T2)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.engine.orchestrator import ManifestVerificationError, Orchestrator  # noqa: E402
from integration.engine.worker import EngineWorkerClient  # noqa: E402
from integration.platform.router import EngineWorkerPool, RequestEdgeError  # noqa: E402
from integration.platform.server import create_server  # noqa: E402


class EngineRobustnessTests(unittest.TestCase):
    """Verify isolation, crash recovery, deadline enforcement, backpressure, and startup sealing (T2)."""

    @classmethod
    def setUpClass(cls) -> None:
        v01 = REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json"
        cls.v01_doc = json.loads(v01.read_text(encoding="utf-8"), parse_float=Decimal)

    def test_worker_crash_mid_request_recovers_on_next_call(self) -> None:
        cli = EngineWorkerClient(repo_root=REPO_ROOT, request_timeout_ms=10000)
        try:
            r1 = cli.compute(self.v01_doc, request_id="t2_crash_warm_0001")
            self.assertEqual(r1["status"], "OK")

            # Inject subprocess that reads request frame and crashes mid-response after partial header
            crash_code = (
                "import sys\n"
                "sys.stdin.buffer.read(8)\n"
                "sys.stdout.buffer.write(b'\\x00\\x00\\x00\\x20{')\n"
                "sys.stdout.buffer.flush()\n"
                "sys.exit(99)\n"
            )
            cli.close(force=True)
            cli._proc = subprocess.Popen(
                [sys.executable, "-I", "-B", "-c", crash_code],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            with self.assertRaises(cli.ep_mod.ProtocolError) as ctx:
                cli.compute(self.v01_doc, request_id="t2_crash_mid_0002")
            self.assertEqual(ctx.exception.code, "ENGINE_UNAVAILABLE")
            self.assertIsNone(cli._proc)

            # Next call must cleanly respawn a healthy worker and succeed
            r2 = cli.compute(self.v01_doc, request_id="t2_crash_rec_0003")
            self.assertEqual(r2["status"], "OK")
            self.assertEqual(r2["result"]["by_regime"]["NEW"]["total_tax"], "0.00")
        finally:
            cli.close(force=True)

    def test_hung_worker_timeout_kills_process_and_respawns(self) -> None:
        cli = EngineWorkerClient(repo_root=REPO_ROOT, request_timeout_ms=200)
        try:
            hung_proc = subprocess.Popen(
                [sys.executable, "-I", "-B", "-c", "import time; time.sleep(30)"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            cli._proc = hung_proc
            t0 = time.monotonic()
            with self.assertRaises(cli.ep_mod.ProtocolError) as ctx:
                cli.compute(self.v01_doc, request_id="t2_hung_0001")
            elapsed = time.monotonic() - t0
            self.assertEqual(ctx.exception.code, "WORKER_TIMEOUT")
            self.assertLess(elapsed, 3.0)  # not money
            self.assertIsNotNone(hung_proc.poll())  # killed, zero orphan
            self.assertIsNone(cli._proc)

            # Restore normal deadline and verify respawn works cleanly
            cli.request_timeout_ms = 15000
            rec = cli.compute(self.v01_doc, request_id="t2_hung_rec_0002")
            self.assertEqual(rec["status"], "OK")
        finally:
            cli.close(force=True)

    def test_pool_exhaustion_returns_503_without_deadlock(self) -> None:
        pool = EngineWorkerPool(repo_root=REPO_ROOT, size=1, request_timeout_ms=15000)
        entered = threading.Event()
        release = threading.Event()
        try:
            solo = pool._clients[0]
            solo.ping()
            orig_compute = solo.compute

            def _slow_once(*args, **kwargs):
                if not entered.is_set():
                    entered.set()
                    release.wait(timeout=5.0)  # not money
                return orig_compute(*args, **kwargs)

            solo.compute = _slow_once

            def _call_one(idx: int) -> tuple[str, object]:
                try:
                    out, _ = pool.run_compute(self.v01_doc, include_workings=False, request_id=f"t2_pool_{idx:04d}")
                    return ("OK", out["status"])
                except RequestEdgeError as exc:
                    return ("ERR", exc.status)

            with ThreadPoolExecutor(max_workers=3) as ex:
                f0 = ex.submit(_call_one, 0)
                self.assertTrue(entered.wait(timeout=3.0))  # not money
                f1 = ex.submit(_call_one, 1)
                f2 = ex.submit(_call_one, 2)
                r1 = f1.result(timeout=5)
                r2 = f2.result(timeout=5)
                self.assertEqual(r1, ("ERR", 503))
                self.assertEqual(r2, ("ERR", 503))
                release.set()
                r0 = f0.result(timeout=10)
                self.assertEqual(r0, ("OK", "CALCULATED_UNAPPROVED"))

            # Subsequent call succeeds cleanly
            solo.compute = orig_compute
            out_ok, _ = pool.run_compute(self.v01_doc, include_workings=False, request_id="t2_pool_after_0004")
            self.assertEqual(out_ok["status"], "CALCULATED_UNAPPROVED")
        finally:
            release.set()
            pool.close()

    def test_oversized_and_malformed_frames_fail_closed(self) -> None:
        cli = EngineWorkerClient(repo_root=REPO_ROOT, request_timeout_ms=10000)
        try:
            cli.start()
            assert cli._proc is not None and cli._proc.stdin is not None and cli._proc.stdout is not None
            ep = cli.ep_mod

            # 1. JSON float in payload -> clean structured INPUT_REJECTED without tearing down protocol
            bad_float = (
                '{"protocol_version":"1.0","request_id":"t2_badflt_0001","op":"COMPUTE","period":"FY2025-26",'
                '"include_workings":false,"expected_bundle_sha256":null,"payload":{"tax":1' + ".5}}"
            ).encode("utf-8")
            cli._proc.stdin.write(struct.pack(">I", len(bad_float)) + bad_float)
            cli._proc.stdin.flush()
            resp1 = ep.read_frame(cli._proc.stdout)
            self.assertEqual(resp1["status"], "ERROR")
            self.assertEqual(resp1["error"]["code"], "ENGINE_CONTRACT_VIOLATION")

            # 2. Duplicate JSON key in frame -> clean structured ENGINE_CONTRACT_VIOLATION, worker still alive
            dup_json = (
                b'{"protocol_version":"1.0","request_id":"t2_dup_0002","op":"COMPUTE","op":"COMPUTE","period":"FY2025-26",'
                b'"include_workings":false,"expected_bundle_sha256":null,"payload":{}}'
            )
            cli._proc.stdin.write(struct.pack(">I", len(dup_json)) + dup_json)
            cli._proc.stdin.flush()
            resp2 = ep.read_frame(cli._proc.stdout)
            self.assertEqual(resp2["status"], "ERROR")
            self.assertEqual(resp2["error"]["code"], "ENGINE_CONTRACT_VIOLATION")

            # 3. Valid ping confirms worker stayed healthy across bad JSON frames
            p_ok = cli.ping()
            self.assertEqual(p_ok["status"], "OK")

            # 4. Oversized frame header (> max_frame_bytes) rejected immediately before allocation
            import io as _io
            oversize = int(ep.PARAMS["max_frame_bytes"]) + 1024
            with self.assertRaises(ep.ProtocolError) as over_ctx:
                ep.read_frame(_io.BytesIO(struct.pack(">I", oversize) + b"{}"))
            self.assertEqual(over_ctx.exception.code, "OVERSIZE_FRAME")
            cli._proc.stdin.write(struct.pack(">I", oversize) + b"{}")
            cli._proc.stdin.flush()
            self.assertIsNone(ep.read_frame(cli._proc.stdout))
        finally:
            cli.close(force=True)

    def test_graceful_shutdown_kills_workers_zero_orphans(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = str(Path(td) / "t2_shutdown.db")
            srv = create_server("127.0.0.1", 0, db_path, pbkdf2_iterations=500, warm_workers=True)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                procs = [cli._proc for cli in srv.tax_app.engine._clients if cli._proc is not None]
                self.assertGreaterEqual(len(procs), 1)
                self.assertTrue(all(p.poll() is None for p in procs))
            finally:
                srv.shutdown()
                t.join(timeout=3)
                srv.server_close()
                srv.tax_app.engine.close()
                srv.tax_app.store.close()
            self.assertTrue(all(p.poll() is not None for p in procs))
            self.assertFalse(any(cli.is_alive() for cli in srv.tax_app.engine._clients))

    def test_restart_after_external_worker_kill(self) -> None:
        pool = EngineWorkerPool(repo_root=REPO_ROOT, size=1, request_timeout_ms=10000)
        try:
            self.assertGreaterEqual(pool.warm_all(), 1)
            cli = pool._clients[0]
            old_pid = cli.pid
            self.assertIsNotNone(old_pid)
            assert cli._proc is not None
            cli._proc.kill()
            cli._proc.wait(timeout=3)
            self.assertFalse(cli.is_alive())

            # Next run_compute automatically restarts a fresh subprocess and succeeds
            res, _ = pool.run_compute(self.v01_doc, include_workings=False, request_id="t2_restart_0001")
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
            self.assertTrue(cli.is_alive())
            self.assertNotEqual(cli.pid, old_pid)
        finally:
            pool.close()

    def test_manifest_tamper_at_startup_refused(self) -> None:
        ign = shutil.ignore_patterns("__pycache__", "*.pyc")
        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            shutil.copytree(REPO_ROOT / "rulepacks", troot / "rulepacks", ignore=ign)
            shutil.copytree(REPO_ROOT / "integration", troot / "integration", ignore=ign)
            shutil.copytree(REPO_ROOT / "contrib", troot / "contrib", ignore=ign)

            # Standard 2-column pack tamper -> refused at startup
            target_a = troot / "rulepacks" / "SALEXEMP_FY2526" / "SPEC.md"
            orig_a = target_a.read_bytes()
            target_a.write_bytes(orig_a + b"\n# TAMPER\n")
            with self.assertRaises(ManifestVerificationError):
                Orchestrator(repo_root=troot)
            target_a.write_bytes(orig_a)

            # Legacy 3-column pack tamper -> also refused at startup
            target_b = troot / "rulepacks" / "SETOFF_FY2526" / "DECISIONS.md"
            orig_b = target_b.read_bytes()
            target_b.write_bytes(orig_b + b"\n# TAMPER\n")
            with self.assertRaises(ManifestVerificationError):
                Orchestrator(repo_root=troot)


if __name__ == "__main__":
    unittest.main()
