"""Semantic mutation checks for integration/engine orchestrator and worker (stdlib only)."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import shutil
import tempfile
import types
import sys

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
ORCH_PATH = ENGINE_DIR / "orchestrator.py"
WORKER_PATH = ENGINE_DIR / "worker.py"

ORCH_MUTANTS = [
    ("01_skip_verify_repo_bindings", "if not ok:\n            raise ManifestVerificationError(\"MANIFEST_MISMATCH\", errors)", "if False:\n            raise ManifestVerificationError(\"MANIFEST_MISMATCH\", errors)"),
    ("02_skip_check_manifest", "chk_ok, _cnt, issues = self.mm_mod.check_manifest(target)\n                if not chk_ok:", "chk_ok, _cnt, issues = True, 0, []\n                if not chk_ok:"),
    ("03_break_bundle_sha_hash", "return hashlib.sha256(payload).hexdigest()", "return '0' * 64"),
    ("04_set_claims_true_manifest", '"claims": {k: False for k in self.pm_mod.CLAIMS_KEYS},', '"claims": {k: (k == "approved") for k in self.pm_mod.CLAIMS_KEYS},'),
    ("05_skip_include_workings_false", 'if not include_workings and "workings" in res:', 'if False and not include_workings and "workings" in res:'),
    ("06_drop_openapi_projection", "if openapi:\n            return self.asm_mod.to_openapi_envelope(res, run_id=run_id, duration_ms=elapsed_ms)", "if False:\n            return self.asm_mod.to_openapi_envelope(res, run_id=run_id, duration_ms=elapsed_ms)"),
    ("07_drop_assembler_manifest_pin", "asm_sha = hashlib.sha256(asm_manifest.read_bytes()).hexdigest()", "asm_sha = 'a' * 64"),
    ("08_skip_compute_bundle_sha", 'doc["bundle_sha256"] = self.pm_mod.compute_bundle_sha256(doc)', 'doc["bundle_sha256"] = "0" * 64'),
    ("09_break_compute_str_branch", 'res = self.asm_mod.run_json(payload) if isinstance(payload, (str, bytes)) else self.asm_mod.run(payload)', 'res = self.asm_mod.run(payload)'),
    ("10_drop_error_return", 'if res.get("status") == "INPUT_REJECTED":\n            return res', 'if False:\n            return res'),
    ("23_skip_compute_elapsed_nonneg", 'elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))  # not money', 'elapsed_ms = -1'),
    ("24_skip_startup_pack_preload", '        self.asm_mod._mods()', '        pass'),
]

WORKER_MUTANTS = [
    ("11_skip_bundle_mismatch", "if req_bundle is not None and req_bundle != expected_bundle:", "if False:"),
    ("12_skip_input_rejected_err", 'if res.get("status") == "INPUT_REJECTED":', 'if False:'),
    ("13_force_include_workings_true", 'include_workings=bool(req.get("include_workings", True)),', 'include_workings=True,'),
    ("14_skip_recycle_worker", 'if self.ep_mod.should_recycle_worker(self._calls_served, self._ep_params):', 'if False:'),
    ("15_skip_correlate_exchange", 'ok, errs = self.ep_mod.correlate_exchange(req, resp)', 'ok, errs = True, []'),
    ("16_break_next_req_id_unique", 'self._seq += 1', 'self._seq = 1'),
    ("17_break_ping_op", '"op": "PING"', '"op": "COMPUTE"'),
    ("18_skip_calls_served_inc", 'self._calls_served += 1', 'self._calls_served += 0'),
    ("19_wrong_shutdown_op", '"op": "SHUTDOWN"', '"op": "PING"'),
    ("20_drop_worker_force_kill", 'proc.kill()', 'pass'),
    ("21_skip_resp_none_guard", 'if resp is None:', 'if False:'),
    ("22_accept_wrong_period_in_req", '"period": "FY2025-26",', '"period": "FY2020-21",'),
    ("25_disable_timeout_guard", 'if self.request_timeout_ms is not None and self.request_timeout_ms > 0:', 'if False:'),
    ("26_skip_timeout_force_kill", '            if t.is_alive():\n                self.close(force=True)\n                t.join(timeout=0.5)  # not money\n                raise self.ep_mod.ProtocolError("WORKER_TIMEOUT", "$", f"Worker exceeded {self.request_timeout_ms}ms deadline")', '            if t.is_alive():\n                t.join(timeout=0.5)  # not money\n                raise self.ep_mod.ProtocolError("WORKER_TIMEOUT", "$", "timeout")'),
]


def main() -> int:
    orch_src = ORCH_PATH.read_text(encoding="utf-8")
    worker_src = WORKER_PATH.read_text(encoding="utf-8")
    v01_path = REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json"
    v01_raw = v01_path.read_text(encoding="utf-8")
    v01_doc = json.loads(v01_raw, parse_float=Decimal)

    planted = len(ORCH_MUTANTS) + len(WORKER_MUTANTS)
    killed = 0
    survived: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        troot = Path(td)
        shutil.copytree(REPO_ROOT / "rulepacks", troot / "rulepacks")
        shutil.copytree(REPO_ROOT / "integration", troot / "integration")
        shutil.copytree(REPO_ROOT / "contrib", troot / "contrib")
        tamper_root = troot

        # Prepare clean tampered tree copy for 01/02/07
        def test_orch_mutant(name: str, mut_src: str) -> None:
            mod = types.ModuleType(f"orch_mut_{name}")
            mod.__file__ = str(ORCH_PATH)
            sys.modules[mod.__name__] = mod
            exec(compile(mut_src, str(ORCH_PATH), "exec"), mod.__dict__)
            orch = mod.Orchestrator(repo_root=REPO_ROOT)
            assert len(orch.bundle_sha256) == 64 and orch.bundle_sha256 != "0" * 64
            # Must compute raw string & openapi & include_workings=False & error return
            r_raw = orch.compute(v01_raw)
            assert r_raw["status"] == "CALCULATED_UNAPPROVED"
            r_no_w = orch.compute(v01_doc, include_workings=False)
            assert r_no_w["workings"] == []
            r_oa = orch.compute(v01_doc, openapi=True)
            assert "packs" in r_oa and "by_regime" not in r_oa and r_oa["duration_ms"] >= 0
            assert len(getattr(orch.asm_mod, "_MODS_CACHE", {})) >= 10
            assert orch.compute({"bad": 1}, openapi=True)["status"] == "INPUT_REJECTED"
            # Must detect: (a) unlisted file (killed by 02 check_manifest), (b) claim drift with updated manifest (killed by 01 verify_repo_bindings), (c) assembler tamper (killed by 07)
            unlisted = tamper_root / "rulepacks" / "ASSEMBLER_FY2526" / "rogue_unlisted.txt"
            asm_spec = tamper_root / "rulepacks" / "ASSEMBLER_FY2526" / "SPEC.md"
            orig_a = asm_spec.read_bytes()
            hpos_pj = tamper_root / "rulepacks" / "HPOS_FY2526" / "pack.json"
            orig_pj = hpos_pj.read_bytes()
            hpos_mf = tamper_root / "rulepacks" / "HPOS_FY2526" / "MANIFEST.sha256"
            orig_mf = hpos_mf.read_bytes()
            try:
                if name == "07_drop_assembler_manifest_pin":
                    asm_spec.write_bytes(orig_a + b"\n# tamper\n")
                elif name == "01_skip_verify_repo_bindings":
                    pj_obj = json.loads(orig_pj.decode("utf-8"))
                    pj_obj["claims"]["approved"] = not False
                    hpos_pj.write_bytes((json.dumps(pj_obj, indent=2) + "\n").encode("utf-8"))
                    mod._load_mod("re_mm", tamper_root / "integration" / "make_manifest.py").write_manifest(tamper_root / "rulepacks" / "HPOS_FY2526")
                    try:
                        mod.Orchestrator(repo_root=tamper_root)
                        raise AssertionError("Missed claim flag flip")
                    except mod.ManifestVerificationError:
                        pass
                else:
                    unlisted.write_bytes(b"rogue\n")
                    try:
                        mod.Orchestrator(repo_root=tamper_root)
                        raise AssertionError("Missed unlisted file")
                    except mod.ManifestVerificationError:
                        pass
            finally:
                if unlisted.exists():
                    unlisted.unlink()
                if asm_spec.read_bytes() != orig_a:
                    asm_spec.write_bytes(orig_a)
                if hpos_pj.read_bytes() != orig_pj:
                    hpos_pj.write_bytes(orig_pj)
                if hpos_mf.read_bytes() != orig_mf:
                    hpos_mf.write_bytes(orig_mf)
            # For 07 also confirm assembler_sha256 matches real MANIFEST
            import hashlib
            real_asm_sha = hashlib.sha256((REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "MANIFEST.sha256").read_bytes()).hexdigest()
            assert orch.assembler_sha256 == real_asm_sha

        for name, old, new in ORCH_MUTANTS:
            assert old in orch_src, f"Target missing: {name}"
            try:
                test_orch_mutant(name, orch_src.replace(old, new, 1))
                survived.append(name)
            except BaseException:
                killed += 1

        # Test worker mutants fast via in-memory BytesIO streams & mock client assertions
        import io
        sys.path.insert(0, str(REPO_ROOT / "rulepacks" / "_contracts" / "ENGINE_PROTOCOL_V1"))
        import reference_model as ep_mod  # type: ignore

        real_worker_mod = types.ModuleType("real_w")
        real_worker_mod.__file__ = str(WORKER_PATH)
        sys.modules[real_worker_mod.__name__] = real_worker_mod
        exec(compile(worker_src, str(WORKER_PATH), "exec"), real_worker_mod.__dict__)
        real_orch_bundle = real_worker_mod._load_local("tmp_o", ORCH_PATH).Orchestrator(REPO_ROOT).bundle_sha256

        def test_worker_mutant(name: str, mut_src: str) -> None:
            mod = types.ModuleType(f"worker_mut_{name}")
            mod.__file__ = str(WORKER_PATH)
            sys.modules[mod.__name__] = mod
            exec(compile(mut_src, str(WORKER_PATH), "exec"), mod.__dict__)

            # Test serve_stdio in memory for 11, 12, 13
            reqs = [
                {"protocol_version": "1.0", "request_id": "req_mut_0001", "op": "COMPUTE", "period": "FY2025-26", "include_workings": False, "expected_bundle_sha256": "0" * 64 if real_orch_bundle != "0" * 64 else "f" * 64, "payload": v01_doc},
                {"protocol_version": "1.0", "request_id": "req_mut_0002", "op": "COMPUTE", "period": "FY2025-26", "include_workings": False, "expected_bundle_sha256": real_orch_bundle, "payload": {"bad": 1}},
                {"protocol_version": "1.0", "request_id": "req_mut_0003", "op": "COMPUTE", "period": "FY2025-26", "include_workings": False, "expected_bundle_sha256": real_orch_bundle, "payload": v01_doc},
                {"protocol_version": "1.0", "request_id": "req_mut_0004", "op": "SHUTDOWN"},
            ]
            in_buf = io.BytesIO(b"".join(ep_mod.encode_frame(r) for r in reqs))
            out_buf = io.BytesIO()
            mod.serve_stdio(in_stream=in_buf, out_stream=out_buf, repo_root=REPO_ROOT)
            out_buf.seek(0)
            r1 = ep_mod.read_frame(out_buf)
            r2 = ep_mod.read_frame(out_buf)
            r3 = ep_mod.read_frame(out_buf)
            assert r1 is not None and r1["status"] == "ERROR" and r1["error"]["code"] == "MANIFEST_MISMATCH"
            assert r2 is not None and r2["status"] == "ERROR" and r2["error"]["code"] == "INPUT_REJECTED"
            assert r3 is not None and r3["status"] == "OK" and r3["result"]["workings"] == []

            # Test client class behaviors for 14..22 via live or unit inspection
            if name in (
                "14_skip_recycle_worker",
                "15_skip_correlate_exchange",
                "16_break_next_req_id_unique",
                "17_break_ping_op",
                "18_skip_calls_served_inc",
                "19_wrong_shutdown_op",
                "20_drop_worker_force_kill",
                "21_skip_resp_none_guard",
                "22_accept_wrong_period_in_req",
                "25_disable_timeout_guard",
                "26_skip_timeout_force_kill",
            ):
                # Verify source invariants / client execution
                cli = mod.EngineWorkerClient(repo_root=REPO_ROOT, max_calls_per_worker=1)
                id1 = cli._next_req_id("x")
                id2 = cli._next_req_id("x")
                assert id1 != id2
                # Inject fake proc to test client checks synchronously without extra process overhead
                class FakePipe:
                    def __init__(self, data=b""):
                        self.buf = io.BytesIO(data)
                        self.written = bytearray()
                    def write(self, b): self.written.extend(b)
                    def flush(self): pass
                    def read(self, n): return self.buf.read(n)
                class FakeProc:
                    def __init__(self, out_bytes=b""):
                        self.stdin = FakePipe()
                        self.stdout = FakePipe(out_bytes)
                        self.killed = False
                    def poll(self): return None
                    def kill(self): self.killed = True
                    def wait(self, timeout=None): return 0

                if name == "17_break_ping_op":
                    bad_ping_resp = ep_mod.encode_frame({"protocol_version": "1.0", "request_id": "ping_00000001", "op": "PING", "status": "OK", "pack_manifest_sha256": "0" * 64, "calls_served": 0, "claims": {k: False for k in ep_mod.CLAIMS_KEYS}})
                    cli._proc = FakeProc(bad_ping_resp)
                    cli.ping()
                elif name == "15_skip_correlate_exchange":
                    mismatched = ep_mod.encode_frame({"protocol_version": "1.0", "request_id": "other_00000001", "op": "PING", "status": "OK", "pack_manifest_sha256": "0" * 64, "calls_served": 0, "claims": {k: False for k in ep_mod.CLAIMS_KEYS}})
                    cli._proc = FakeProc(mismatched)
                    try:
                        cli.ping()
                        raise AssertionError("Should reject mismatched request_id")
                    except ep_mod.ProtocolError:
                        pass
                elif name == "21_skip_resp_none_guard":
                    cli._proc = FakeProc(b"")
                    try:
                        cli.ping()
                        raise AssertionError("Should reject EOF")
                    except ep_mod.ProtocolError:
                        pass
                elif name in ("14_skip_recycle_worker", "18_skip_calls_served_inc", "22_accept_wrong_period_in_req"):
                    p_resp = ep_mod.encode_frame({"protocol_version": "1.0", "request_id": "comp_00000001", "op": "COMPUTE", "status": "OK", "result": {"status": "CALCULATED_UNAPPROVED"}, "error": None, "pack_manifest": [{"pack_id": "HPOS_FY2526", "pack_version": "0.1.0"}], "duration_ms": 1, "claims": {k: False for k in ep_mod.CLAIMS_KEYS}})
                    cli._proc = FakeProc(p_resp)
                    cli.compute(v01_doc, request_id="comp_00000001")
                    assert cli._calls_served == 1
                    # Second call must trigger recycle (which calls close() and start())
                    recycled = {"flag": False}
                    orig_close = cli.close
                    def spy_close(force=False):
                        recycled["flag"] = True
                        cli._proc = FakeProc(p_resp)
                    cli.close = spy_close
                    cli.start = lambda: None
                    cli.compute(v01_doc, request_id="comp_00000001")
                    assert recycled["flag"] is True
                elif name in ("19_wrong_shutdown_op", "20_drop_worker_force_kill"):
                    fp = FakeProc()
                    cli._proc = fp
                    cli.close(force=False)
                    sent = ep_mod.decode_frame(bytes(fp.stdin.written))
                    assert sent["op"] == "SHUTDOWN"
                    fp2 = FakeProc()
                    cli._proc = fp2
                    cli.close(force=True)
                    assert fp2.killed is True
                elif name in ("25_disable_timeout_guard", "26_skip_timeout_force_kill"):
                    import threading as _th
                    block_ev = _th.Event()
                    class SlowPipe(FakePipe):
                        def read(self, n):
                            block_ev.wait(timeout=1.5)  # not money
                            return b""
                    class SlowProc:
                        def __init__(self):
                            self.stdin = FakePipe()
                            self.stdout = SlowPipe()
                            self.killed = False
                        def poll(self): return None
                        def kill(self):
                            self.killed = True
                            block_ev.set()
                        def wait(self, timeout=None): return 0
                    sp = SlowProc()
                    cli.request_timeout_ms = 50
                    cli._proc = sp
                    try:
                        cli.ping()
                        raise AssertionError("Should timeout")
                    except ep_mod.ProtocolError as exc:
                        assert exc.code == "WORKER_TIMEOUT"
                    finally:
                        block_ev.set()
                    assert sp.killed is True and cli._proc is None

        for name, old, new in WORKER_MUTANTS:
            assert old in worker_src, f"Target missing: {name}"
            try:
                test_worker_mutant(name, worker_src.replace(old, new, 1))
                survived.append(name)
            except BaseException:
                killed += 1

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
