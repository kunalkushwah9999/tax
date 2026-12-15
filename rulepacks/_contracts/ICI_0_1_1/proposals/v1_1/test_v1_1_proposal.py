"""Tests for ICI_0_1_1 additive v1.1 (0.1.2) contract extension proposal."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

PROPOSAL_DIR = Path(__file__).resolve().parent
CONTRACT_DIR = PROPOSAL_DIR.parent.parent
ICI_01_DIR = CONTRACT_DIR.parent / "ICI_0_1"
if str(PROPOSAL_DIR) not in sys.path:
    sys.path.insert(0, str(PROPOSAL_DIR))

from proposal_validator import _core_mod, validate_v1_1  # noqa: E402


class Ici011V11ProposalTests(unittest.TestCase):
    """Ensure 100% compatibility with existing 0.1.1 & upgraded 0.1 fixtures plus M2 additive checks."""

    def test_existing_0_1_1_and_upgraded_0_1_stay_valid(self) -> None:
        core = _core_mod()
        v11 = sorted((CONTRACT_DIR / "examples" / "valid").glob("*.json"))
        self.assertGreaterEqual(len(v11), 16)
        for p in v11:
            doc = json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal)
            ok, errs, _ = validate_v1_1(doc)
            self.assertTrue(ok, msg=f"{p.name}: {errs}")

        v01 = sorted((ICI_01_DIR / "examples" / "valid").glob("*.json"))
        self.assertEqual(len(v01), 17)
        for p in v01:
            up = core.upgrade_from_0_1(json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal))
            ok, errs, _ = validate_v1_1(up)
            self.assertTrue(ok, msg=f"upgrade {p.name}: {errs}")

    def test_additive_0_1_2_fields_and_rejections(self) -> None:
        base = json.loads((CONTRACT_DIR / "examples" / "valid" / "V01_minimal_single_new_0_1_1.json").read_text(encoding="utf-8"))
        # New block rejected under 0.1.1
        bad_ver = copy.deepcopy(base)
        bad_ver["compliance_context"] = {"filing_date": "2026-07-31", "due_date": "2026-07-31"}
        ok0, _, _ = validate_v1_1(bad_ver)
        self.assertFalse(ok0)

        # Valid under 0.1.2
        v12 = copy.deepcopy(base)
        v12["ici_version"] = "0.1.2"
        v12["compliance_context"] = {
            "filing_date": "2026-07-31",
            "due_date": "2026-07-31",
            "installment_quarters": {"q1": "1000.00", "q2": "2000.00"},
        }
        v12["heads"]["salary"]["perquisites_17_2_total"] = "25000.00"
        v12["heads"]["business_profession"]["opt_out_10iea"] = False
        v12["heads"]["capital_gains"]["pre_post_cutoff_20240723"] = {"pre": "0.00", "post": "50000.00"}
        ok1, errs1, _ = validate_v1_1(v12)
        self.assertTrue(ok1, msg=errs1)

        # Float in additive installment rejected
        bad_flt = copy.deepcopy(v12)
        bad_flt["compliance_context"]["installment_quarters"]["q1"] = 1000.0  # not money
        ok2, _, _ = validate_v1_1(bad_flt)
        self.assertFalse(ok2)


if __name__ == "__main__":
    unittest.main()
