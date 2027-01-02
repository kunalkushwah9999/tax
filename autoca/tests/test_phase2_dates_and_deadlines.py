"""Phase 2 P0 regression tests: dates, deadlines, s.234B/234F, and late-return guards.

Covers:
- Bug 4: No hardcoded 2026-07-15 / 2026-07-31 defaults in web/index.html or web/src/app.js;
         server supplies server_date_ist and period_deadlines via /api/v2/presets;
         no s.234B interest on a tax year that has not ended.
- Bug 5: Finance Act 2026 non-audit business/profession due date = 31 August;
         salaried = 31 July; audit (s.44AB) = 31 October.
- Bug 6: Any filing after due date is treated as belated (no OLD regime recommendation,
         even when return_type='ORIGINAL'); FY2025-26 belated window closed after 2026-12-31
         (ITR-U only, no refund; revised open till 2027-03-31).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "autoca" / "backend"
CPP_DIR = REPO_ROOT / "autoca" / "cpp_engine"
WEB_DIR = REPO_ROOT / "autoca" / "web"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.intelligence import optimize_return  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402

CPP_BIN = CPP_DIR / "tax_engine"
PARAMS_FY2526 = CPP_DIR / "params_fy2526.json"
PARAMS_TY2627 = CPP_DIR / "params_ty2627.json"


def _run_cpp(payload: dict, params_path: Path = PARAMS_FY2526) -> dict:
    proc = subprocess.run(
        [str(CPP_BIN), "--params", str(params_path)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"C++ engine exited {proc.returncode}: stdout={proc.stdout!r} stderr={proc.stderr!r}")
    out = json.loads(proc.stdout)
    claims = out.get("claims") or {}
    for k, v in claims.items():
        if v is not False:
            raise AssertionError(f"claims.{k} must remain False")
    return out


class TestPhase2DatesAndDeadlines(unittest.TestCase):
    # --- Bug 4: No hardcoded dates in UI + server IST date + no 234B before tax year ends ---
    def test_bug4_web_has_no_hardcoded_2026_filing_or_due_dates(self) -> None:
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        app_js = (WEB_DIR / "src" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn('id="in-filing-date" type="text" value="2026-07-15"', html)
        self.assertNotIn('id="in-due-date" type="text" value="2026-07-31"', html)
        self.assertNotIn('|| "2026-07-15"', app_js)
        self.assertNotIn('|| "2026-07-31"', app_js)
        self.assertIn("server_date_ist", app_js)
        self.assertIn("period_deadlines", app_js)

    def test_bug4_server_presets_supplies_ist_date_and_period_deadlines(self) -> None:
        ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
        with tempfile.TemporaryDirectory() as td:
            srv = create_server("127.0.0.1", 0, str(Path(td) / "test.db"), pool_size=1, secure_cookies=False)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v2/presets", timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            finally:
                srv.shutdown()
                srv.server_close()
                srv.registry.close()
        self.assertEqual(data.get("server_date_ist"), ist_now)
        pdl = data.get("period_deadlines") or {}
        self.assertIn("FY2025-26", pdl)
        self.assertIn("TY2026-27", pdl)
        self.assertEqual(pdl["FY2025-26"]["default_due_date_non_audit"], "2026-07-31")
        self.assertEqual(pdl["FY2025-26"]["default_due_date_non_audit_business"], "2026-08-31")
        self.assertEqual(pdl["FY2025-26"]["default_due_date_audit"], "2026-10-31")
        self.assertEqual(pdl["FY2025-26"]["belated_deadline"], "2026-12-31")
        self.assertEqual(pdl["FY2025-26"]["revised_deadline"], "2027-03-31")
        self.assertEqual(pdl["TY2026-27"]["fy_end_date"], "2027-03-31")
        self.assertEqual(pdl["TY2026-27"]["default_due_date_non_audit"], "2027-07-31")
        self.assertEqual(pdl["TY2026-27"]["default_due_date_non_audit_business"], "2027-08-31")
        self.assertEqual(pdl["TY2026-27"]["default_due_date_audit"], "2027-10-31")

    def test_bug4_no_234b_on_unended_tax_year(self) -> None:
        base = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "1800000.00"}],
        }
        # TY2026-27 ends 2027-03-31 -> filing on 2027-01-02 or 2027-03-31 MUST have 234B == 0.00
        for fd in ("2027-01-02", "2027-03-31"):
            p = {**base, "filing": {"return_type": "ORIGINAL", "filing_date": fd}}
            out = _run_cpp(p, PARAMS_TY2627)
            self.assertEqual(out["by_regime"]["NEW"]["interest_234b"], "0.00", fd)
        # On 2027-04-01 (tax year has ended), 1 month of 234B applies u/s 234B(1)
        out_apr = _run_cpp({**base, "filing": {"return_type": "ORIGINAL", "filing_date": "2027-04-01"}}, PARAMS_TY2627)
        self.assertGreater(Decimal(out_apr["by_regime"]["NEW"]["interest_234b"]), Decimal("0.00"))

    # --- Bug 5: Finance Act 2026 due dates (31 Jul salaried, 31 Aug non-audit biz, 31 Oct audit) ---
    def test_bug5_44ada_filed_2026_08_20_fy2526_no_234f(self) -> None:
        # 44ADA non-audit: gross receipts 20L -> presumptive 10L (>5L 234F threshold)
        # Due date = 2026-08-31 (Finance Act 2026), filed 2026-08-20 => timely, NO 234F!
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-08-20"},
            "business": {"ada_gross_receipts": "2000000.00", "ada_cash_receipts": "0.00"},
        }
        out = _run_cpp(payload, PARAMS_FY2526)
        self.assertEqual(out["by_regime"]["NEW"]["fee_234f"], "0.00")
        self.assertEqual(out["by_regime"]["NEW"]["interest_234a"], "0.00")
        self.assertEqual(out.get("due_date"), "2026-08-31")
        self.assertFalse(out.get("is_belated"))
        self.assertEqual(out.get("filing_window_status"), "TIMELY")

        # Filed 1 day late (2026-09-01) -> belated, 234F == 5,000.00
        payload_late = {**payload, "filing": {"return_type": "ORIGINAL", "filing_date": "2026-09-01"}}
        out_late = _run_cpp(payload_late, PARAMS_FY2526)
        self.assertTrue(out_late.get("is_belated"))
        self.assertEqual(out_late.get("filing_window_status"), "BELATED")
        self.assertEqual(out_late["by_regime"]["NEW"]["fee_234f"], "5000.00")

    def test_bug5_salaried_july31_and_audit_oct31_and_ty2627_aug31(self) -> None:
        # Salaried filed 2026-08-20 -> due 2026-07-31 -> belated, 234F = 5,000.00
        out_sal = _run_cpp({
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-08-20"},
            "employers": [{"gross_salary": "1500000.00"}],
        }, PARAMS_FY2526)
        self.assertEqual(out_sal.get("due_date"), "2026-07-31")
        self.assertTrue(out_sal.get("is_belated"))
        self.assertEqual(out_sal["by_regime"]["NEW"]["fee_234f"], "5000.00")

        # Audit (s.44AB: F&O turnover 12Cr > 10Cr) filed 2026-10-20 -> due 2026-10-31 -> timely
        out_aud = _run_cpp({
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-10-20"},
            "business": {"fno_turnover": "120000000.00", "fno_net_profit": "2000000.00"},
        }, PARAMS_FY2526)
        self.assertEqual(out_aud.get("due_date"), "2026-10-31")
        self.assertFalse(out_aud.get("is_belated"))
        self.assertEqual(out_aud["by_regime"]["NEW"]["fee_234f"], "0.00")

        # TY2026-27 44ADA filed 2027-08-20 -> due 2027-08-31 -> timely
        out_ty = _run_cpp({
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2027-08-20"},
            "business": {"ada_gross_receipts": "2000000.00", "ada_cash_receipts": "0.00"},
        }, PARAMS_TY2627)
        self.assertEqual(out_ty.get("due_date"), "2027-08-31")
        self.assertFalse(out_ty.get("is_belated"))
        self.assertEqual(out_ty["by_regime"]["NEW"]["fee_234f"], "0.00")

    # --- Bug 6: Late returns suppress OLD regime rec + belated window closed after 2026-12-31 ---
    def test_bug6_original_after_due_date_suppresses_old_regime_rec(self) -> None:
        # Taxpayer where OLD is cheaper than NEW (salary 15L + HRA + 80C + 80CCD_1B + 80D)
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "BOTH",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-10-15"},
            "employers": [{
                "gross_salary": "2400000.00",
                "basic_plus_da": "1200000.00",
                "hra_received": "600000.00",
                "rent_paid": "660000.00",
                "metro_city": True,
            }],
            "deductions": {
                "80C": "150000.00",
                "80CCD_1B": "50000.00",
                "80D": "25000.00",
                "80D_parents": "50000.00",
                "parents_senior": True,
                "80E": "100000.00",
            },
        }
        out = _run_cpp(payload, PARAMS_FY2526)
        self.assertLess(Decimal(out["by_regime"]["OLD"]["total_tax"]), Decimal(out["by_regime"]["NEW"]["total_tax"]))
        self.assertTrue(out.get("is_belated"))
        self.assertEqual(out.get("filing_window_status"), "BELATED")
        self.assertTrue(out["comparison"]["recommendation_suppressed"])
        self.assertIsNone(out["comparison"]["cheaper_regime"])
        self.assertEqual(out["comparison"]["suppression_reason"], "BELATED_REGIME_CHOICE_NEEDS_CA")

        reg = CppEngineRegistry()
        try:
            opt = optimize_return(payload, out, reg.get("FY2025-26"))
        finally:
            reg.close()
        opp_ids = {o["id"] for o in opt["opportunities"]}
        self.assertNotIn("OPT_80C", opp_ids)
        self.assertNotIn("OPT_80CCD1B", opp_ids)

    def test_bug6_fy2526_filing_2027_01_05_belated_window_closed(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "BOTH",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2027-01-05"},
            "employers": [{"gross_salary": "1500000.00"}],
            "deductions": {"80C": "150000.00", "80CCD_1B": "50000.00", "80D": "25000.00"},
        }
        out = _run_cpp(payload, PARAMS_FY2526)
        self.assertTrue(out.get("is_belated"))
        self.assertEqual(out.get("filing_window_status"), "BELATED_WINDOW_CLOSED")
        self.assertTrue(out["comparison"]["recommendation_suppressed"])
        self.assertIsNone(out["comparison"]["cheaper_regime"])
        self.assertEqual(out["comparison"]["suppression_reason"], "BELATED_WINDOW_CLOSED_ITRU_ONLY")
        joined_warns = " ".join(out.get("warnings") or [])
        self.assertIn("closed", joined_warns.lower())
        self.assertIn("ITR-U", joined_warns)
        self.assertIn("refund", joined_warns.lower())
        self.assertIn("2027-03-31", joined_warns)

        # Revised return window stays open till 2027-03-31 (closed on 2027-04-01)
        out_rev_open = _run_cpp({**payload, "filing": {"return_type": "REVISED", "filing_date": "2027-01-05"}}, PARAMS_FY2526)
        self.assertEqual(out_rev_open.get("filing_window_status"), "REVISED_WINDOW_OPEN")
        self.assertTrue(out_rev_open["comparison"]["recommendation_suppressed"])
        self.assertIsNone(out_rev_open["comparison"]["cheaper_regime"])

        out_rev_closed = _run_cpp({**payload, "filing": {"return_type": "REVISED", "filing_date": "2027-04-01"}}, PARAMS_FY2526)
        self.assertEqual(out_rev_closed.get("filing_window_status"), "REVISED_WINDOW_CLOSED")
        self.assertTrue(out_rev_closed["comparison"]["recommendation_suppressed"])
        self.assertIsNone(out_rev_closed["comparison"]["cheaper_regime"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
