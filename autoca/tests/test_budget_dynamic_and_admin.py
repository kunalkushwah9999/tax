"""End-to-end tests for dynamic multi-year Budget loading, C++20/Python parity on TY2027-28, and owner Admin Budget Alert API."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend import py_verifier_v2  # noqa: E402
from autoca.backend.engine_pool import CPP_DIR, CppEngineRegistry, DEFAULT_BIN  # noqa: E402
from autoca.backend.rule_registry import RuleRegistry  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.verifier import classify_tax_case  # noqa: E402
from autoca.tools.approve_and_apply_budget import apply_approved_budget_update  # noqa: E402
from autoca.tools.budget_update import canonical_sha256, load_strict_params  # noqa: E402


class BudgetDynamicAndAdminTests(unittest.TestCase):
    def test_01_ty2027_28_scaffold_allow_gate_and_dual_engine_exact_parity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            for fname in ("params_fy2526.json", "params_ty2627.json"):
                shutil.copy2(CPP_DIR / fname, tdir / fname)
            base_path = tdir / "params_ty2627.json"
            fy25_before = canonical_sha256(load_strict_params(tdir / "params_fy2526.json"))
            ty26_before = canonical_sha256(load_strict_params(base_path))
            out_path = tdir / "params_ty2728.json"

            # 1) Negative gate: without ALLOW, zero disk writes occur.
            aborted = apply_approved_budget_update(
                base_path=base_path,
                new_period="TY2027-28",
                out_path=out_path,
                overrides={"salary": {"standard_deduction_new": "100000.00"}},
                confirm="NO",
                interactive=False,
                rebuild_manifest=False,
                run_tests=False,
            )
            self.assertFalse(aborted["ok"])
            self.assertEqual(aborted["code"], "APPROVAL_REQUIRED_ABORTED")
            self.assertFalse(out_path.exists())

            # 2) Positive gate: with ALLOW + changed standard_deduction_new=100000.00, file is created safely.
            applied = apply_approved_budget_update(
                base_path=base_path,
                new_period="TY2027-28",
                out_path=out_path,
                overrides={"salary": {"standard_deduction_new": "100000.00"}},
                confirm="ALLOW",
                interactive=False,
                rebuild_manifest=False,
                run_tests=False,
            )
            self.assertTrue(applied["ok"])
            self.assertEqual(applied["status"], "DRAFT_UNAPPROVED")
            self.assertFalse(applied["production_ready"])
            self.assertTrue(out_path.exists())

            # Prior tax-year files stay byte-for-byte unchanged.
            self.assertEqual(canonical_sha256(load_strict_params(tdir / "params_fy2526.json")), fy25_before)
            self.assertEqual(canonical_sha256(load_strict_params(base_path)), ty26_before)

            # 3) RuleRegistry dynamically loads TY2027-28 & resolves income_date in 2027-06-15.
            rreg = RuleRegistry(params_dir=tdir)
            rec = rreg.resolve_for_period(income_date="2027-06-15")
            self.assertEqual(rec.period, "TY2027-28")
            self.assertEqual(rec.status, "DRAFT_UNAPPROVED")
            self.assertFalse(rec.metadata()["production_eligible"])
            with self.assertRaises(ValueError):
                rreg.resolve_for_period("TY2099-00")

            # 4) py_verifier_v2 loads TY2027-28 (never silently falls back to FY2025-26)
            #    and matches real C++20 tax_engine --params params_ty2728.json to 0 paise!
            old_pdir = py_verifier_v2.PARAMS_DIR
            py_verifier_v2.PARAMS_DIR = tdir
            py_verifier_v2._clear_params_cache()
            cpp_reg = CppEngineRegistry(size_per_period=1, binary=DEFAULT_BIN, params_dir=tdir)
            try:
                self.assertIn("TY2027-28", cpp_reg.pools)
                with self.assertRaises(ValueError):
                    py_verifier_v2.compute_independent_py_v2({"regime": "NEW"}, period="TY2099-00")
                with self.assertRaises(ValueError):
                    cpp_reg.get("TY2099-00")

                case = {
                    "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
                    "regime": "BOTH",
                    "employers": [{"gross_salary": "1800000.00"}],
                }
                py_26 = py_verifier_v2.compute_independent_py_v2(case, period="TY2026-27")
                py_27 = py_verifier_v2.compute_independent_py_v2(case, period="TY2027-28")
                self.assertEqual(py_27["period"], "TY2027-28")
                # New TY2027-28 standard_deduction_new=100000.00 reduces taxable income by 25000 vs TY2026-27 (75000.00)
                self.assertNotEqual(
                    py_26["by_regime"]["NEW"]["total_income_rounded"],
                    py_27["by_regime"]["NEW"]["total_income_rounded"],
                )
                self.assertEqual(py_27["by_regime"]["NEW"]["total_income_rounded"], "1700000.00")

                if DEFAULT_BIN.is_file():
                    cpp_27 = cpp_reg.get("TY2027-28").compute(case)
                    self.assertTrue(cpp_27["ok"])
                    self.assertEqual(cpp_27["period"], "TY2027-28")
                    for rg in ("NEW", "OLD"):
                        for fld in ("total_income_rounded", "slab_tax", "cess", "total_tax"):
                            self.assertEqual(
                                cpp_27["by_regime"][rg][fld],
                                py_27["by_regime"][rg][fld],
                                msg=f"TY2027-28 mismatch {rg}.{fld}",
                            )
            finally:
                cpp_reg.close()
                py_verifier_v2.PARAMS_DIR = old_pdir
                py_verifier_v2._clear_params_cache()

    def test_02_classify_unknown_period_rejected(self) -> None:
        with self.assertRaises(ValueError):
            classify_tax_case({}, period="TY2099-00")

    def test_03_admin_budget_status_authz_and_honest_payload(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()

        def _req(method: str, path: str, body: dict | None = None, cookie: str | None = None) -> tuple[int, dict]:
            hdrs: dict[str, str] = {}
            raw = b""
            if body is not None:
                raw = json.dumps(body).encode("utf-8")
                hdrs["Content-Type"] = "application/json"
                hdrs["Content-Length"] = str(len(raw))
            if cookie:
                hdrs["Cookie"] = cookie
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request(method, path, body=raw if body is not None else None, headers=hdrs)
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            if "set-cookie" in resp.headers:
                data["_cookie"] = resp.getheader("set-cookie", "").split(";", 1)[0]
            conn.close()
            return resp.status, data

        try:
            # 1) Anonymous -> 401
            self.assertEqual(_req("GET", "/api/v2/admin/budget-status")[0], 401)
            # 2) Individual taxpayer -> 403
            st_i, d_i = _req("POST", "/api/v2/auth/register", {
                "email": "taxpayer_bs@example.invalid",
                "password": "Synth" + "Budget#101",
                "display_name": "TP",
                "account_kind": "INDIVIDUAL",
            })
            self.assertEqual(st_i, 201)
            self.assertEqual(_req("GET", "/api/v2/admin/budget-status", cookie=d_i["_cookie"])[0], 403)
            # 3) FIRM_OWNER -> 200 with honest alert & flags
            st_f, d_f = _req("POST", "/api/v2/auth/register", {
                "email": "owner_bs@example.invalid",
                "password": "Synth" + "Budget#202",
                "display_name": "Owner",
                "account_kind": "FIRM",
                "workspace_name": "Budget Test Firm",
            })
            self.assertEqual(st_f, 201)
            st_b, d_b = _req("GET", "/api/v2/admin/budget-status?year=2026", cookie=d_f["_cookie"])
            self.assertEqual(st_b, 200)
            bs = d_b["budget_status"]
            self.assertEqual(bs["current"]["expected_period"], "TY2026-27")
            self.assertFalse(bs["current"]["alert_needed"])
            self.assertEqual(bs["upcoming"]["expected_period"], "TY2027-28")
            self.assertTrue(bs["upcoming"]["alert_needed"])
            self.assertTrue(bs["alert_needed"])
            self.assertFalse(bs["claims"]["auto_scrape_enabled"])
            self.assertFalse(bs["claims"]["auto_deploy_enabled"])
            self.assertFalse(bs["claims"]["production_ready"])
            # Bad year parameter rejected 422
            self.assertEqual(_req("GET", "/api/v2/admin/budget-status?year=abc", cookie=d_f["_cookie"])[0], 422)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.registry.close()
            srv.store.close()


if __name__ == "__main__":
    unittest.main()
