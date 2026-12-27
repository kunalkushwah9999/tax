"""Tests for WP A15 year-parametric period registry (ADR-018)."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import period_registry as pr  # noqa: E402


class TestPeriodRegistry(unittest.TestCase):
    def test_fy2526_resolves_to_config_json(self) -> None:
        cfg = pr.resolve_period_config({"act": "ITA_1961", "income_fy": "2025-26"})
        self.assertEqual(cfg["period_key"], "FY2025-26")
        self.assertEqual(cfg["act"], "ITA_1961")
        self.assertTrue(cfg["config_path"].is_file())

    def test_ty2627_strictly_blocked_pending_f01(self) -> None:
        with self.assertRaises(pr.PeriodResolutionError) as ctx:
            pr.resolve_period_config({"act": "ITA_2025", "tax_year": "2026-27"})
        self.assertEqual(ctx.exception.code, "PERIOD_NOT_ENABLED_PENDING_F01")

    def test_act_period_mismatch_and_unknown_period(self) -> None:
        with self.assertRaises(pr.PeriodResolutionError) as ctx1:
            pr.resolve_period_config({"act": "ITA_2025", "income_fy": "2025-26"})
        self.assertEqual(ctx1.exception.code, "UNSUPPORTED_PERIOD")
        with self.assertRaises(pr.PeriodResolutionError) as ctx2:
            pr.resolve_period_config("FY2024-25")
        self.assertEqual(ctx2.exception.code, "UNSUPPORTED_PERIOD")
        with self.assertRaises(pr.PeriodResolutionError) as ctx3:
            pr.resolve_period_config({"act": "ITA_1961", "income_fy": "2026-27"})
        self.assertEqual(ctx3.exception.code, "ACT_PERIOD_MISMATCH")


if __name__ == "__main__":
    unittest.main()
