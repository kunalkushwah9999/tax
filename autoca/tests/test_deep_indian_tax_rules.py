"""Regression tests locking in real-world Indian statutory rules, fail-closed batch caps & deploy hygiene."""
from __future__ import annotations

from decimal import Decimal
import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.advanced_tax_ai import check_15g_15h_and_197  # noqa: E402
from autoca.backend.complex_solver import _hist_slab_tax_with_cess  # noqa: E402
from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.gst_engine import build_tds_draft_statement_text, prepare_gstr1, reconcile_gstr2b_and_3b  # noqa: E402
from autoca.backend.intelligence import optimize_return  # noqa: E402
from autoca.backend.planners import build_advance_tax_schedule  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.tds_recon import _to_paise_pos  # noqa: E402
from autoca.backend.verifier import cross_verify_return  # noqa: E402


class TestDeepIndianTaxRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=1)
        cls.reg.warm()
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()
        cls.reg.close()

    def test_01_nr_senior_and_super_senior_get_basic_250k_old_slab(self) -> None:
        for dob in ("1958-01-01", "1945-01-01"):
            out = cross_verify_return(
                {"taxpayer": {"dob": dob, "residency": "NR"}, "regime": "OLD", "employers": [{"gross_salary": "400000.00"}]},
                self.reg,
                period="FY2025-26",
            )
            self.assertTrue(out["verification"]["dual_engine_matched"])
            self.assertEqual(out["verification"]["discrepancies"], [])
            r_old = out["engine_result"]["by_regime"]["OLD"]
            # TI=3,50,000 -> 5% * (3,50,000 - 2,50,000) = 5,000 + 4% cess = 5,200 (NO senior/super-senior slab for NR)
            self.assertEqual(r_old["slab_tax"], "5000.00")
            self.assertEqual(r_old["total_tax"], "5200.00")
        # Resident super-senior STILL gets Rs 5L exemption
        ror = cross_verify_return(
            {"taxpayer": {"dob": "1945-01-01", "residency": "ROR"}, "regime": "OLD", "employers": [{"gross_salary": "550000.00"}]},
            self.reg,
            period="FY2025-26",
        )
        self.assertEqual(ror["engine_result"]["by_regime"]["OLD"]["total_tax"], "0.00")
        # Historical Rule 21A helper respects NR residency (no senior slab & no s.87A rebate for NR)
        self.assertEqual(_hist_slab_tax_with_cess(Decimal("350000"), "FY2024-25", "OLD", "SENIOR", "NR"), Decimal("5200"))
        self.assertGreater(_hist_slab_tax_with_cess(Decimal("700000"), "FY2024-25", "NEW", "BELOW_60", "NR"), Decimal("0"))
        self.assertGreater(_hist_slab_tax_with_cess(Decimal("1200000"), "FY2025-26", "NEW", "BELOW_60", "NR"), Decimal("0"))

    def test_02_nr_barred_from_80ttb_80d_senior_80u_80dd_80ddb_and_207_2_waiver(self) -> None:
        req = {
            "taxpayer": {"dob": "1958-01-01", "residency": "NR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "400000.00"}],
            "other_sources": {"interest_savings": "20000.00", "interest_deposits": "40000.00"},
            "deductions": {"80D": "50000.00", "80U": "100000.00", "80DD": "75000.00", "80DDB": "80000.00"},
        }
        out = cross_verify_return(req, self.reg, period="FY2025-26")
        self.assertTrue(out["verification"]["dual_engine_matched"])
        self.assertEqual(out["verification"]["discrepancies"], [])
        r_old = out["engine_result"]["by_regime"]["OLD"]
        # Allowed ONLY Rs 25,000 (80D self base) + Rs 10,000 (80TTA savings) = Rs 35,000 (NOT 80TTB/80U/80DD/80DDB/80D-senior)
        self.assertEqual(r_old["chapter_via_deductions"], "35000.00")
        self.assertEqual(r_old["total_income_rounded"], "375000.00")
        self.assertEqual(r_old["total_tax"], "6500.00")
        # NR senior with FD interest and zero advance tax MUST accrue 234B/234C (s.207(2) is resident-only!)
        adv_req = {
            "taxpayer": {"dob": "1958-01-01", "residency": "NR"},
            "regime": "OLD",
            "other_sources": {"interest_deposits": "1000000.00"},
        }
        adv_out = cross_verify_return(adv_req, self.reg, period="FY2025-26")
        self.assertTrue(adv_out["verification"]["dual_engine_matched"])
        self.assertGreater(Decimal(adv_out["engine_result"]["by_regime"]["OLD"]["interest_234b"]), Decimal("0.00"))
        self.assertGreater(Decimal(adv_out["engine_result"]["by_regime"]["OLD"]["interest_234c"]), Decimal("0.00"))
        sched = build_advance_tax_schedule(adv_req, adv_out["engine_result"])
        self.assertTrue(sched["applicable"])
        # Form 15G / 15H barred for Non-Residents (s.197A(1A)/(1C))
        f15 = check_15g_15h_and_197({"residency": "NR", "age_category": "SENIOR", "by_regime": {"OLD": {"total_income_rounded": "200000.00", "total_tax": "0.00"}}}, "5000.00", "OLD")
        self.assertFalse(f15["form_15g_eligible"])
        self.assertFalse(f15["form_15h_eligible"])
        # Optimizer caps NR senior 80D headroom at Rs 25,000 (not Rs 50,000)
        opt = optimize_return(
            {"taxpayer": {"dob": "1958-01-01", "residency": "NR"}, "regime": "OLD", "employers": [{"gross_salary": "1000000.00"}]},
            cross_verify_return({"taxpayer": {"dob": "1958-01-01", "residency": "NR"}, "regime": "OLD", "employers": [{"gross_salary": "1000000.00"}]}, self.reg, period="FY2025-26")["engine_result"],
            self.reg.get("FY2025-26"),
        )
        d80_items = [o for o in opt["opportunities"] if o["id"] == "OPT_80D_SELF"]
        self.assertEqual(len(d80_items), 1)
        self.assertEqual(d80_items[0]["action_amount"], "25000.00")

    def test_03_lowercase_residency_matches_dual_engine(self) -> None:
        out = cross_verify_return(
            {"taxpayer": {"dob": "1958-01-01", "residency": "ror"}, "regime": "OLD", "employers": [{"gross_salary": "400000.00"}]},
            self.reg,
            period="FY2025-26",
        )
        self.assertTrue(out["verification"]["dual_engine_matched"])
        self.assertEqual(out["verification"]["discrepancies"], [])
        self.assertEqual(out["engine_result"]["residency"], "ROR")
        self.assertEqual(out["engine_result"]["by_regime"]["OLD"]["total_tax"], "0.00")

    def test_04_gst_gold_diamond_slabs_and_fail_closed_batch_limits(self) -> None:
        for slab in ("0.25", "3"):
            body = json.dumps({"sales_taxable": "100000.00", "gst_rate_pct": slab, "inter_state": True}).encode("utf-8")
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request("POST", "/api/v2/gst/dukaan-monthly", body=body, headers={"Content-Type": "application/json", "X-Requested-With": "AutoCA"})
            r = c.getresponse()
            data = json.loads(r.read().decode("utf-8"))
            c.close()
            self.assertEqual(r.status, 200, f"Slab {slab}% failed: {data}")
        # Fail closed rather than silently dropping rows past statutory caps
        with self.assertRaises(ValueError):
            prepare_gstr1("27AAAAA0000A1Z5", [{}] * 10_001)
        with self.assertRaises(ValueError):
            reconcile_gstr2b_and_3b({}, [{}] * 20_001, [])
        with self.assertRaises(ValueError):
            reconcile_gstr2b_and_3b({}, [], [{}] * 20_001)
        with self.assertRaises(ValueError):
            build_tds_draft_statement_text("AAAA00000A", [{}] * 5_001, [])
        with self.assertRaises(ValueError):
            build_tds_draft_statement_text("AAAA00000A", [], [{}] * 20_001)
        # ROUND_HALF_UP (not banker's rounding) on >2dp TDS values
        self.assertEqual(_to_paise_pos("100.005"), 10001)
        self.assertEqual(_to_paise_pos("100.025"), 10003)

    def test_05_sw_caches_all_app_js_es_modules(self) -> None:
        sw = (REPO_ROOT / "autoca" / "web" / "sw.js").read_text(encoding="utf-8")
        for mod in ("/src/app.js", "/src/format.js", "/src/i18n.js", "/src/render.js", "/src/render_v3.js", "/src/render_v8.js"):
            self.assertIn(f'"{mod}"', sw)


if __name__ == "__main__":
    unittest.main()
