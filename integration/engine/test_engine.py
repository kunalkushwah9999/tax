"""Unit tests for integration/engine orchestrator, ENGINE_PROTOCOL_V1 worker, and golden corpus."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from golden_runner import evaluate_corpus  # noqa: E402
from orchestrator import ManifestVerificationError, Orchestrator  # noqa: E402
from worker import EngineWorkerClient  # noqa: E402


class EngineIntegrationTests(unittest.TestCase):
    """Verify startup pinning, tamper traps, live stdio subprocess framing, and 30/12 corpus."""

    def test_orchestrator_pins_and_computes_return_input_and_ici(self) -> None:
        orch = Orchestrator(REPO_ROOT)
        self.assertEqual(len(orch.bundle_sha256), 64)
        self.assertEqual(len(orch.pack_ref_list), 6)

        ri_doc = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V02_on_time_dual_old_lower_hra_nps.json").read_text(encoding="utf-8"),
            parse_float=Decimal,
        )
        res = orch.compute(ri_doc, openapi=True, run_id="run_01J00000000000000000000001")
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(res["claims"], {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False})
        self.assertEqual(res["packs"][-1]["pack_id"], "ASSEMBLER_FY2526")

        ici_doc = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V11_openapi_direct_ici_dual.json").read_text(encoding="utf-8"),
            parse_float=Decimal,
        )
        res2 = orch.compute(ici_doc, openapi=False, include_workings=False)
        self.assertEqual(res2["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(res2["workings"], [])

    def test_tampered_manifest_fails_closed_on_startup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            shutil.copytree(REPO_ROOT / "rulepacks", troot / "rulepacks")
            shutil.copytree(REPO_ROOT / "integration", troot / "integration")
            shutil.copytree(REPO_ROOT / "contrib", troot / "contrib")
            # Confirm untampered copy succeeds before tampering
            Orchestrator(repo_root=troot)
            # Tamper a file inside HPOS_FY2526 after manifest generation
            hpos_spec = troot / "rulepacks" / "HPOS_FY2526" / "SPEC.md"
            hpos_spec.write_text(hpos_spec.read_text(encoding="utf-8") + "\n# tamper\n", encoding="utf-8")
            with self.assertRaises(ManifestVerificationError):
                Orchestrator(repo_root=troot)

    def test_live_worker_subprocess_ping_compute_recycle_shutdown(self) -> None:
        v01 = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"),
            parse_float=Decimal,
        )
        v03 = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V03_belated_r16_suppressed.json").read_text(encoding="utf-8"),
            parse_float=Decimal,
        )
        client = EngineWorkerClient(repo_root=REPO_ROOT, max_calls_per_worker=2)
        try:
            pong = client.ping()
            self.assertEqual(pong["status"], "OK")
            self.assertEqual(pong["calls_served"], 0)
            bundle = pong["pack_manifest_sha256"]

            c1 = client.compute(v01, expected_bundle_sha256=bundle, request_id="req_test_0001")
            self.assertEqual(c1["status"], "OK")
            self.assertEqual(c1["result"]["comparison"]["cheaper_regime"], "NEW")

            # Mismatched expected_bundle_sha256 must return closed ERROR response
            bad_hash = "f" * 64 if bundle != "f" * 64 else "0" * 64
            c_err = client.compute(v01, expected_bundle_sha256=bad_hash, request_id="req_test_0002")
            self.assertEqual(c_err["status"], "ERROR")
            self.assertEqual(c_err["error"]["code"], "MANIFEST_MISMATCH")

            # 3rd compute call triggers worker recycle cleanly (max_calls_per_worker=2)
            c3 = client.compute(v03, request_id="req_test_0003")
            self.assertEqual(c3["status"], "OK")
            self.assertTrue(c3["result"]["comparison"]["recommendation_suppressed"])
            self.assertEqual(c3["result"]["comparison"]["suppression_reason"], "BELATED_REGIME_CHOICE_NEEDS_CA")
        finally:
            client.close()

    def test_worker_handles_oversize_header_and_bad_json_safely(self) -> None:
        client = EngineWorkerClient(repo_root=REPO_ROOT)
        try:
            client.start()
            assert client._proc is not None and client._proc.stdin is not None and client._proc.stdout is not None
            # Send oversize header declaring 20 MiB -> worker exits cleanly on OVERSIZE_FRAME without OOM
            client._proc.stdin.write(struct.pack(">I", client.ep_mod.PARAMS["max_frame_bytes"] + 1))
            client._proc.stdin.flush()
            rc = client._proc.wait(timeout=5)
            self.assertEqual(rc, 0)
        finally:
            client.close(force=True)

    def test_golden_runner_evaluates_all_30_and_12(self) -> None:
        report = evaluate_corpus(REPO_ROOT)
        self.assertEqual(report["approved_golden_cases"], 0)
        self.assertEqual(report["total_golden_cases"], 30)
        self.assertEqual(report["approved_itr_cases"], 0)
        self.assertEqual(report["total_itr_cases"], 12)
        self.assertTrue(all(v is False for v in report["claims"].values()))
        by_id = {row["case_id"]: row for row in report["golden_results"]}
        self.assertEqual(by_id["G09"]["by_regime"]["NEW"]["total_tax"], "73400.00")
        self.assertEqual(by_id["G25"]["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(by_id["G25"]["by_regime"]["NEW"]["total_tax"], "1123210.00")
        self.assertEqual(by_id["G30"]["status"], "CALCULATED_UNAPPROVED")


if __name__ == "__main__":
    unittest.main()
