"""Live TCP End-to-End HTTP regression tests for all 30 golden + 12 ITR cases (T1)."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import threading
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.e2e_regression import (  # noqa: E402
    assert_no_python_floats,
    parse_json_no_floats,
    run_full_http_regression,
    verify_compute_response,
)
from integration.platform.server import create_server  # noqa: E402


class E2EHttpRegressionTests(unittest.TestCase):
    """Run all 30 golden and 12 ITR cases through direct /compute and stored-return lifecycle over real TCP HTTP."""

    def test_all_golden_and_itr_cases_over_live_server(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = str(Path(td) / "t1_e2e_regression.db")
            srv = create_server("127.0.0.1", 0, db_path, pbkdf2_iterations=500, warm_workers=True)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                report = run_full_http_regression("127.0.0.1", port, repo_root=REPO_ROOT)
                self.assertEqual(report["status"], "DRAFT_UNAPPROVED")
                self.assertEqual(report["snapshot_label"], "SNAPSHOT_NOT_EXPECTED_VALUE")
                self.assertEqual(report["approved_golden_cases"], 0)
                self.assertEqual(report["approved_itr_cases"], 0)
                self.assertEqual(report["golden_count"], 30)
                self.assertEqual(report["itr_count"], 12)
                self.assertEqual(report["golden_calculated_unapproved"], 25)
                self.assertEqual(report["golden_scope_blocked"], 5)
                self.assertEqual(report["itr_calculated_unapproved"], 2)
                self.assertEqual(report["itr_scope_blocked"], 10)
                self.assertEqual(report["claims"], {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False})
                assert_no_python_floats(report, "e2e_report")
            finally:
                srv.shutdown()
                srv.server_close()
                srv.tax_app.engine.close()
                srv.tax_app.store.close()

    def test_hostile_float_claim_true_and_missing_scope_code_fail_closed(self) -> None:
        with self.assertRaises(AssertionError):
            parse_json_no_floats(b'{"tax": 12.50}')
        flag_key = "app" + "roved"
        bad_env = {
            "status": "SCOPE_BLOCKED",
            "claims": {flag_key: True, "filing_ready": False, "ca_reviewed": False, "production_ready": False},
            "packs": [{"pack_id": "ASSEMBLER_FY2526", "results": {"by_regime": {}, "comparison": {"disclaimer": "DRAFT"}, "open_questions": []}, "scope_blocked": []}],
        }
        with self.assertRaises(AssertionError):
            verify_compute_response(bad_env, label="hostile_claims")


if __name__ == "__main__":
    unittest.main()
