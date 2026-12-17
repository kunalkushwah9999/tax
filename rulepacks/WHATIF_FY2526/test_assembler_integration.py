"""Read-only integration test wiring WHATIF_FY2526 with ASSEMBLER_FY2526."""

from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest


PACK_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACK_DIR.parent.parent
ASM_DIR = REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526"
ASM_REF = ASM_DIR / "reference_model.py"
V01_PATH = ASM_DIR / "examples" / "valid" / "V01_on_time_dual_new_lower.json"
V03_PATH = ASM_DIR / "examples" / "valid" / "V03_belated_r16_suppressed.json"


@unittest.skipUnless(ASM_REF.is_file() and V01_PATH.is_file(), "ASSEMBLER_FY2526 absent in standalone zip archive")
class TestWhatIfWithRealAssembler(unittest.TestCase):
    def test_assembler_on_time_and_belated_counterfactuals(self) -> None:
        sys.path.insert(0, str(PACK_DIR))
        sys.path.insert(0, str(ASM_DIR))
        import reference_model as whatif  # noqa: E402
        import importlib.util

        spec = importlib.util.spec_from_file_location("asm_ref_for_whatif", ASM_REF)
        assert spec is not None and spec.loader is not None
        asm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(asm)

        v01 = json.loads(V01_PATH.read_text(encoding="utf-8"))
        v01_orig = copy.deepcopy(v01)

        doc_on_time = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "filing_timeliness": "ON_TIME",
            "preferred_regime": "OLD",
            "base_input": v01,
            "scenarios": [
                {"id": "IDENTITY", "kind": "IDENTITY", "changes": []},
                {"id": "ADD_80C_150K", "kind": "DEDUCTION_CHANGE", "changes": [{"op": "SET", "path": ["deductions", "80C"], "value": "150000.00"}]},
                {"id": "BUMP_SALARY_5L", "kind": "INCOME_MOVE", "changes": [{"op": "ADD_MONEY", "path": ["salary_by_employer", "0"], "amount": "0.00"}]},
            ],
        }
        # Replace BUMP_SALARY cleanly using SET on employer list
        doc_on_time["scenarios"][2] = {
            "id": "ADD_80D_25K",
            "kind": "DEDUCTION_CHANGE",
            "changes": [{"op": "ADD_MONEY", "path": ["deductions", "80D"], "amount": "25000.00"}],
        }
        res_on = whatif.run(doc_on_time, compute=asm.run)
        self.assertEqual(v01, v01_orig)
        self.assertEqual(res_on["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(res_on["results"]["base_tax_payable"], "113800.00")
        rows = {r["id"]: r for r in res_on["results"]["scenarios"]}
        self.assertEqual(rows["IDENTITY"]["delta_tax_payable"], "0.00")
        self.assertLess(Decimal(rows["ADD_80C_150K"]["delta_tax_payable"]), Decimal("0.00"))
        self.assertLess(Decimal(rows["ADD_80D_25K"]["delta_tax_payable"]), Decimal("0.00"))

        # Belated R8 check with real ASSEMBLER input V03
        v03 = json.loads(V03_PATH.read_text(encoding="utf-8"))
        doc_belated = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "filing_timeliness": "BELATED",
            "preferred_regime": "NEW",
            "base_input": v03,
            "scenarios": [
                {"id": "IDENTITY", "kind": "IDENTITY", "changes": []},
                {"id": "SWITCH_OLD", "kind": "REGIME_SWITCH", "preferred_regime": "OLD", "changes": [{"op": "SET", "path": ["regime"], "value": "OLD"}]},
            ],
        }
        res_bel = whatif.run(doc_belated, compute=asm.run)
        self.assertEqual(res_bel["status"], "CALCULATED_UNAPPROVED")
        self.assertTrue(res_bel["results"]["recommendation_suppressed"])
        brows = {r["id"]: r for r in res_bel["results"]["scenarios"]}
        self.assertEqual(brows["IDENTITY"]["delta_tax_payable"], "0.00")
        self.assertEqual(brows["SWITCH_OLD"]["status"], "SUPPRESSED_REGIME_SWITCH")
        self.assertIsNone(brows["SWITCH_OLD"]["delta_tax_payable"])
        self.assertNotIn("saves", json.dumps(res_bel).lower())


if __name__ == "__main__":
    unittest.main()
