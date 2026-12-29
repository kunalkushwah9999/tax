"""Tests for approval-gated budget update script (decline = zero writes, ALLOW = atomic draft + validate)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.tools.approve_and_apply_budget import (  # noqa: E402
    apply_approved_budget_update,
    period_to_filename,
)
from autoca.tools.budget_update import load_strict_params  # noqa: E402

BASE_TY2627 = REPO_ROOT / "autoca" / "cpp_engine" / "params_ty2627.json"


class TestApproveAndApplyBudget(unittest.TestCase):
    def test_period_to_filename(self) -> None:
        self.assertEqual(period_to_filename("TY2027-28"), "params_ty2728.json")
        self.assertEqual(period_to_filename("FY2028-29"), "params_fy2829.json")
        with self.assertRaises(ValueError):
            period_to_filename("../evil")

    def test_declined_or_missing_approval_makes_zero_writes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "params_ty2728.json"
            for tok in ("NO", "allow", "", None):
                res = apply_approved_budget_update(
                    base_path=BASE_TY2627,
                    new_period="TY2027-28",
                    out_path=out,
                    confirm=tok,
                    interactive=False,
                    rebuild_manifest=False,
                    run_tests=False,
                )
                self.assertFalse(res["ok"])
                self.assertFalse(res["applied"])
                self.assertEqual(res["code"], "APPROVAL_REQUIRED_ABORTED")
                self.assertFalse(out.exists())

    def test_allow_writes_validated_draft_and_preserves_base(self) -> None:
        orig_base = BASE_TY2627.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "params_ty2728.json"
            res = apply_approved_budget_update(
                base_path=BASE_TY2627,
                new_period="TY2027-28",
                out_path=out,
                overrides={"salary": {"standard_deduction_new": "80000.00"}},
                confirm="ALLOW",
                ca_ref="REF-SYNTH-2027",
                rebuild_manifest=False,
                run_tests=False,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["applied"])
            self.assertFalse(res["production_ready"])
            self.assertEqual(res["status"], "DRAFT_UNAPPROVED")
            self.assertTrue(out.is_file())
            written = load_strict_params(out)
            self.assertEqual(written["period"], "TY2027-28")
            self.assertEqual(written["salary"]["standard_deduction_new"], "80000.00")
            self.assertEqual(written["status"], "DRAFT_UNAPPROVED")
            self.assertTrue(all(v is False for v in written["claims"].values()))
            self.assertTrue(any("REF-SYNTH-2027" in n for n in written["budget_notes"]))
            # Base tax-year file MUST remain byte-for-byte untouched!
            self.assertEqual(BASE_TY2627.read_text(encoding="utf-8"), orig_base)

    def test_refuses_overwrite_of_base_file(self) -> None:
        with self.assertRaises(ValueError):
            apply_approved_budget_update(
                base_path=BASE_TY2627,
                new_period="TY2027-28",
                out_path=BASE_TY2627,
                confirm="ALLOW",
                rebuild_manifest=False,
                run_tests=False,
            )

    def test_float_override_rejected_before_approval(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_ov = Path(td) / "bad.json"
            bad_ov.write_text('{"salary": {"standard_deduction_new": 80000' + '.5}}', encoding="utf-8")
            out = Path(td) / "params_ty2728.json"
            with self.assertRaises(ValueError):
                apply_approved_budget_update(
                    base_path=BASE_TY2627,
                    new_period="TY2027-28",
                    out_path=out,
                    overrides=load_strict_params(bad_ov),
                    confirm="ALLOW",
                    rebuild_manifest=False,
                    run_tests=False,
                )
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
