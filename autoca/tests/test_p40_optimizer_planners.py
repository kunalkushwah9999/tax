"""Phase 40 regression tests: 112A harvest 4% cess, regime-split potential, multi-employer rent checklist & comma advance tax."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.intelligence import optimize_return  # noqa: E402
from autoca.backend.planners import build_advance_tax_schedule, generate_document_checklist  # noqa: E402


class Phase40OptimizerPlannersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=2)
        cls.reg.warm()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.reg.close()

    def test_01_ltcg_112a_harvest_includes_4pct_cess_and_regime_split(self) -> None:
        pool = self.reg.get("FY2025-26")
        req = {
            "taxpayer": {"dob": "1992-05-01", "residency": "ROR"},
            "regime": "BOTH",
            "employers": [{"gross_salary": "1800000.00", "basic_plus_da": "900000.00"}],
            "capital_gains": {"ltcg_112a": "25000.00"},
        }
        base = pool.compute(req)
        opt = optimize_return(req, base, pool)
        lt = next(o for o in opt["opportunities"] if o["id"] == "OPT_LTCG_112A_HARVEST")
        # Unused = 125000 - 25000 = 100000; 12.5% + 4% cess = 13.0% => 13000.00 (NOT 12500.00!)
        self.assertEqual(lt["estimated_saving"], "13000.00")
        self.assertEqual(set(opt["potential_by_regime"].keys()), {"NEW", "OLD", "BOTH"})
        tot_split = sum(Decimal(v) for v in opt["potential_by_regime"].values())
        self.assertEqual(f"{tot_split:.2f}", opt["total_identified_potential"])

    def test_02_multi_employer_rent_checklist_and_194ib_26qc(self) -> None:
        req_pan = {
            "employers": [
                {"gross_salary": "600000.00", "hra_received": "120000.00", "rent_paid": "60000.00"},
                {"gross_salary": "600000.00", "hra_received": "0.00", "rent_paid": "60000.00"},
            ]
        }
        chk1 = generate_document_checklist(req_pan, {"by_regime": {}})
        self.assertTrue(any("Landlord PAN" in it["doc"] for it in chk1))
        self.assertFalse(any("26QC" in it["doc"] for it in chk1))

        req_26qc = {
            "employers": [
                {"gross_salary": "1200000.00", "hra_received": "240000.00", "rent_paid": "350000.00"},
                {"gross_salary": "1200000.00", "hra_received": "240000.00", "rent_paid": "350000.00"},
            ]
        }
        chk2 = generate_document_checklist(req_26qc, {"by_regime": {}})
        self.assertTrue(any("Form 26QC" in it["doc"] and it["section"] == "s.194-IB" for it in chk2))

    def test_03_advance_tax_comma_grouping_and_presumptive_cg_note(self) -> None:
        req = {
            "business": {"ada_gross_receipts": "40,00,000.00"},
            "capital_gains": {"stcg_111a": "1,00,000.00"},
            "credits": {"tds": "1,00,000.00"},
        }
        eng = {"period": "FY2025-26", "age_category": "BELOW_60", "comparison": {"cheaper_regime": "NEW"}, "by_regime": {"NEW": {"total_tax": "2,50,000.00"}}}
        sch = build_advance_tax_schedule(req, eng)
        self.assertTrue(sch["applicable"])
        self.assertEqual(sch["assessed_tax"], "150000.00")
        self.assertIn("capital gains", sch["rule"].lower())

        for bad in ("abc", "NaN", "Infinity", True):
            with self.assertRaises(ValueError):
                build_advance_tax_schedule({"business": {"ada_gross_receipts": bad}}, eng)


if __name__ == "__main__":
    unittest.main()
