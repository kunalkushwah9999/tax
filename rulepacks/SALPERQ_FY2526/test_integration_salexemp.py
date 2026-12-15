"""Separate sibling integration test feeding SALPERQ output into SALEXEMP_FY2526 run()."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as salperq


class TestSalPerqIntoSalExemp(unittest.TestCase):
    """Loads SALEXEMP read-only when present; skips cleanly in isolated fresh unzip."""

    def test_salperq_feeds_salexemp_run_without_editing_salexemp(self) -> None:
        salexemp_path = PACK_DIR.parent / "SALEXEMP_FY2526" / "reference_model.py"
        if not salexemp_path.is_file():
            self.skipTest("Sibling pack SALEXEMP_FY2526 absent in isolated pack copy")

        spec = importlib.util.spec_from_file_location("sibling_salexemp", salexemp_path)
        assert spec is not None and spec.loader is not None
        salexemp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(salexemp)

        perq_doc = json.loads((PACK_DIR / "examples" / "valid" / "V11_mixed_three_perks_with_base_salary.json").read_text(encoding="utf-8"))
        pq_out = salperq.run(perq_doc)
        self.assertEqual(pq_out["status"], "CALCULATED_UNAPPROVED")

        # OLD: fund_excess 150000 + meal 1500 + gift 2000 = 153500 -> gross 1153500.00 -> net 1103500.00
        old_emp_rows = [
            {
                "id": row["id"],
                "gross_salary_before_standard_deduction": row["gross_salary_before_standard_deduction"],
                "form16_details": {
                    "salary_17_1": "1000000.00",
                    "perquisites_17_2": row["perquisites_17_2"],
                    "profits_in_lieu_17_3": "0.00",
                    "tds_deducted": "0.00",
                },
            }
            for row in pq_out["results"]["by_regime"]["OLD"]["salary_by_employer"]
        ]
        sal_old = salexemp.run({"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "salary_by_employer": old_emp_rows})
        self.assertEqual(sal_old["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(sal_old["results"]["by_regime"]["OLD"]["gross_total"], "1153500.00")
        self.assertEqual(sal_old["results"]["by_regime"]["OLD"]["salary_net"], "1103500.00")

        # NEW: fund_excess 150000 + meal 6500 + gift 2000 = 158500 -> gross 1158500.00 -> net 1083500.00
        new_emp_rows = [
            {
                "id": row["id"],
                "gross_salary_before_standard_deduction": row["gross_salary_before_standard_deduction"],
                "form16_details": {
                    "salary_17_1": "1000000.00",
                    "perquisites_17_2": row["perquisites_17_2"],
                    "profits_in_lieu_17_3": "0.00",
                    "tds_deducted": "0.00",
                },
            }
            for row in pq_out["results"]["by_regime"]["NEW"]["salary_by_employer"]
        ]
        sal_new = salexemp.run({"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": new_emp_rows})
        self.assertEqual(sal_new["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(sal_new["results"]["by_regime"]["NEW"]["gross_total"], "1158500.00")
        self.assertEqual(sal_new["results"]["by_regime"]["NEW"]["salary_net"], "1083500.00")


if __name__ == "__main__":
    unittest.main()
