"""Tests for COMPUTE_RESULT v1.1 additive contract proposal."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

PROPOSAL_DIR = Path(__file__).resolve().parent
CONTRACT_DIR = PROPOSAL_DIR.parent.parent
if str(PROPOSAL_DIR) not in sys.path:
    sys.path.insert(0, str(PROPOSAL_DIR))

from proposal_validator import validate_v1_1  # noqa: E402


class ComputeResultV11ProposalTests(unittest.TestCase):
    """Ensure all existing 1.0 fixtures stay valid and additive v1.1 M2 output fields validate strictly."""

    def test_existing_valid_fixtures_stay_valid(self) -> None:
        vfiles = sorted((CONTRACT_DIR / "examples" / "valid").glob("*.json"))
        self.assertGreaterEqual(len(vfiles), 14)
        for p in vfiles:
            doc = json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal)
            ok, errs, _ = validate_v1_1(doc)
            self.assertTrue(ok, msg=f"{p.name}: {errs}")

    def test_additive_v1_1_fields_and_rejections(self) -> None:
        base = json.loads((CONTRACT_DIR / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8"))
        # Additive output rejected under 1.0
        bad_ver = copy.deepcopy(base)
        bad_ver["form_selection"] = {"recommended_form": "ITR-1", "disqualifiers": [], "draft_only": True}
        ok0, _, _ = validate_v1_1(bad_ver)
        self.assertFalse(ok0)

        # Valid under 1.1
        v11 = copy.deepcopy(base)
        v11["compute_result_version"] = "1.1"
        v11["form_selection"] = {"recommended_form": "ITR-1", "disqualifiers": [], "draft_only": True}
        v11["side_checks"] = {"checklist": {"ready": False, "missing": ["bank_statement"]}}
        v11["by_regime"]["NEW"]["surcharge_detail"] = {"slab_rate": "0.10", "cap_111a_112_applied": False, "marginal_relief_surcharge": "0.00"}
        v11["by_regime"]["NEW"]["compliance_234"] = {"interest_234a": "0.00", "interest_234b": "0.00", "interest_234c": "0.00", "fee_234f": "0.00", "refund_interest_244a": "0.00"}
        ok1, errs1, _ = validate_v1_1(v11)
        self.assertTrue(ok1, msg=errs1)

        # Float inside compliance_234 rejected
        bad_flt = copy.deepcopy(v11)
        bad_flt["by_regime"]["NEW"]["compliance_234"]["fee_234f"] = 5000.0  # not money
        ok2, _, _ = validate_v1_1(bad_flt)
        self.assertFalse(ok2)

        # draft_only=False rejected
        bad_flag = copy.deepcopy(v11)
        bad_flag["form_selection"]["draft_only"] = False
        ok3, _, _ = validate_v1_1(bad_flag)
        self.assertFalse(ok3)


if __name__ == "__main__":
    unittest.main()
