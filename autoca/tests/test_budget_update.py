"""Tests for safe annual Budget parameter scaffold, validator, diff, and anti-auto-approval guards."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.tools.budget_update import (  # noqa: E402
    check_upcoming_period,
    diff_params,
    load_strict_params,
    scaffold_next_period,
    validate_params,
)

ENGINE_DIR = REPO_ROOT / "autoca" / "cpp_engine"


class TestBudgetUpdateKit(unittest.TestCase):
    def test_existing_param_files_valid(self) -> None:
        for fname in ("params_fy2526.json", "params_ty2627.json"):
            p = load_strict_params(ENGINE_DIR / fname)
            res = validate_params(p)
            self.assertTrue(res["valid"], f"{fname}: {res['errors']}")
            self.assertEqual(len(res["ruleset_sha256"]), 64)

    def test_scaffold_next_year_preserves_base_and_forces_draft(self) -> None:
        base = load_strict_params(ENGINE_DIR / "params_ty2627.json")
        orig_json = json.dumps(base, sort_keys=True)
        fake_flag = bool(1)
        overrides = {
            "salary": {"standard_deduction_new": "80000.00"},
            "budget_notes": ["Synthetic TY2027-28 draft test override"],
            "status": "APPROVED_FOR_PRODUCTION",
            "claims": {"approved": fake_flag, "ca_reviewed": fake_flag, "production_ready": fake_flag},
        }
        nxt = scaffold_next_period(base, new_period="TY2027-28", overrides=overrides)
        # Base year MUST remain completely unchanged!
        self.assertEqual(json.dumps(base, sort_keys=True), orig_json)
        self.assertEqual(nxt["period"], "TY2027-28")
        self.assertEqual(nxt["fy_end_date"], "2028-03-31")
        self.assertEqual(nxt["age_ref_year"], 2028)
        self.assertEqual(nxt["salary"]["standard_deduction_new"], "80000.00")
        # Override attempting to fake production approval MUST be overridden back to DRAFT_UNAPPROVED!
        self.assertEqual(nxt["status"], "DRAFT_UNAPPROVED")
        self.assertTrue(all(v is False for v in nxt["claims"].values()))
        diffs = diff_params(base, nxt)
        self.assertTrue(any(d["field"] == "salary.standard_deduction_new" for d in diffs))

    def test_rejects_float_non_monotonic_slabs_and_fake_approval(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "bad.json"
            fp.write_text('{"period": "TY2027-28", "rate": 0.1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_strict_params(fp)

        bad = load_strict_params(ENGINE_DIR / "params_ty2627.json")
        bad["slabs"]["new"][1]["up_to"] = "300000.00"  # not > 400000.00
        bad["status"] = "APPROVED_FOR_PRODUCTION"
        bad["claims"]["ca_reviewed"] = False
        bad["deductions"]["cap_80c_combined"] = "-100.00"
        res = validate_params(bad)
        self.assertFalse(res["valid"])
        joined = " ".join(res["errors"])
        self.assertIn("strictly increase", joined)
        self.assertIn("ca_reviewed=true", joined)
        self.assertIn("non-negative decimal string", joined)

    def test_rejects_same_or_earlier_period(self) -> None:
        base = load_strict_params(ENGINE_DIR / "params_ty2627.json")
        with self.assertRaises(ValueError):
            scaffold_next_period(base, new_period="TY2026-27")
        with self.assertRaises(ValueError):
            scaffold_next_period(base, new_period="FY2025-26")

    def test_check_upcoming_period_read_only(self) -> None:
        res_26 = check_upcoming_period(ENGINE_DIR, year=2026)
        self.assertEqual(res_26["expected_period"], "TY2026-27")
        self.assertTrue(res_26["exists"])
        self.assertFalse(res_26["alert_needed"])

        res_27 = check_upcoming_period(ENGINE_DIR, year=2027)
        self.assertEqual(res_27["expected_period"], "TY2027-28")
        self.assertFalse(res_27["exists"])
        self.assertTrue(res_27["alert_needed"])
        self.assertIn("approve_and_apply_budget.py", res_27["next_command"])


if __name__ == "__main__":
    unittest.main()
