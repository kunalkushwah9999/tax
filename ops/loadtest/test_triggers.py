"""Unit tests for ADR-014 Stage B trigger evaluator (WP C14)."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

LT_DIR = Path(__file__).resolve().parent
if str(LT_DIR) not in sys.path:
    sys.path.insert(0, str(LT_DIR))

from evaluate_triggers import evaluate_stage_b_triggers  # noqa: E402


class TriggerEvaluatorTests(unittest.TestCase):
    def test_no_trigger_stays_not_representative_on_dev_box(self) -> None:
        out = evaluate_stage_b_triggers({"sqlite_busy_rate": "0.001", "lock_wait_p95_ms": "12", "sustained_p95_ms": "80", "sustained_duration_minutes": 10})
        self.assertFalse(out["stage_b_recommended"])
        self.assertEqual(out["benchmark_label"], "NOT_REPRESENTATIVE")

    def test_all_three_triggers_fire(self) -> None:
        out = evaluate_stage_b_triggers(
            {"sqlite_busy_rate": "0.01", "lock_wait_p95_ms": "150", "sustained_p95_ms": "350", "sustained_duration_minutes": 6},
            hardware_note="OCI VM.Standard.E4.Flex 2 OCPU 16GB",
        )
        self.assertTrue(out["stage_b_recommended"])
        self.assertEqual(len(out["triggers_fired"]), 3)
        self.assertEqual(out["benchmark_label"], "TARGET_VM_RECORDED")

    def test_sandbox_note_never_drops_not_representative(self) -> None:
        out = evaluate_stage_b_triggers({"sqlite_busy_rate": "0"}, hardware_note="OCI sandbox test")
        self.assertEqual(out["benchmark_label"], "NOT_REPRESENTATIVE")


if __name__ == "__main__":
    unittest.main()
