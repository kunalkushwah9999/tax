"""Tests for ASSEMBLER coverage matrix generator and silent status-drift regression guard."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import coverage_matrix as cm  # noqa: E402


class CoverageMatrixTests(unittest.TestCase):
    """Fail if any G01..G30 or F01..F12 case changes status/scope codes silently or artifacts drift."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.live = cm.build_coverage_matrix(REPO_ROOT)

    def test_no_silent_status_drift_across_golden_and_itr_corpus(self) -> None:
        self.assertEqual(self.live["total_golden_cases"], 30)
        self.assertEqual(self.live["total_itr_cases"], 12)
        self.assertEqual(self.live["approved_golden_cases"], 0)
        self.assertEqual(self.live["approved_itr_cases"], 0)
        self.assertEqual(self.live["golden_calculated_unapproved"], 25)
        self.assertEqual(self.live["golden_scope_blocked"], 5)
        self.assertEqual(self.live["itr_calculated_unapproved"], 2)
        self.assertEqual(self.live["itr_scope_blocked"], 10)
        self.assertTrue(all(v is False for v in self.live["claims"].values()))
        drifts = cm.verify_no_silent_status_drift(self.live)
        self.assertEqual(drifts, [], msg=f"Silent coverage drift: {drifts}")

    def test_drift_detector_flags_status_or_code_flip_or_missing_case(self) -> None:
        tampered = copy.deepcopy(self.live)
        tampered["golden_cases"][0]["status"] = "SCOPE_BLOCKED"
        self.assertGreater(len(cm.verify_no_silent_status_drift(tampered)), 0)

        tampered2 = copy.deepcopy(self.live)
        tampered2["golden_cases"][24]["scope_blocked_codes"] = ["OTHER_CODE"]
        self.assertGreater(len(cm.verify_no_silent_status_drift(tampered2)), 0)

        tampered3 = copy.deepcopy(self.live)
        tampered3["itr_cases"].pop(0)
        self.assertGreater(len(cm.verify_no_silent_status_drift(tampered3)), 0)

    def test_committed_markdown_and_json_match_live_generation(self) -> None:
        md_path = REPO_ROOT / "contrib" / "DEV-11" / "COVERAGE_MATRIX.md"
        js_path = REPO_ROOT / "contrib" / "DEV-11" / "COVERAGE_MATRIX.json"
        self.assertTrue(md_path.is_file(), msg="Missing COVERAGE_MATRIX.md")
        self.assertTrue(js_path.is_file(), msg="Missing COVERAGE_MATRIX.json")

        md_bytes = md_path.read_bytes()
        js_bytes = js_path.read_bytes()
        self.assertNotIn(b"\r\n", md_bytes)
        self.assertNotIn(b"\r\n", js_bytes)
        self.assertEqual(md_bytes, cm.render_markdown(self.live).encode("ascii"))
        self.assertEqual(js_bytes, (json.dumps(self.live, indent=2) + "\n").encode("ascii"))
        md_text = md_bytes.decode("ascii")
        self.assertIn("SNAPSHOT_NOT_EXPECTED_VALUE", md_text)
        self.assertIn("DRAFT_UNAPPROVED", md_text)
        parsed = json.loads(js_bytes.decode("ascii"), parse_float=Decimal)
        self.assertEqual(cm.verify_no_silent_status_drift(parsed), [])

    def test_hostile_and_boundary_inputs_and_check_cli(self) -> None:
        with self.assertRaises(ValueError):
            cm.map_itr_case_to_return_input({})
        with self.assertRaises(ValueError):
            cm.map_itr_case_to_return_input({"facts": "bad"})
        weird_res = cm.map_itr_case_to_return_input({"facts": {"residency": "UNKNOWN_RESIDENCY"}})
        self.assertEqual(weird_res["taxpayer"]["residency"], "NON_RESIDENT")
        self.assertEqual(cm.main(["--check"]), 0)
        orig = cm.BASELINE_GOLDEN_EXPECTATIONS["G01"]
        try:
            cm.BASELINE_GOLDEN_EXPECTATIONS["G01"] = ("SCOPE_BLOCKED", ())
            self.assertEqual(cm.main(["--check"]), 1)
        finally:
            cm.BASELINE_GOLDEN_EXPECTATIONS["G01"] = orig


if __name__ == "__main__":
    unittest.main()
