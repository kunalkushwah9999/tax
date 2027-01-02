"""Phase 3 P1 regression tests: TY2026-27 CII=384 and HRA 50% 8-city dropdown.

Covers:
- Bug 7: params_ty2627.json uses CII=384 (CBDT Notification 85/2026); FY2025-26 stays 376.
- Bug 8: TY2026-27 HRA 50% applies to Mumbai, Delhi, Kolkata, Chennai, Bengaluru, Hyderabad, Pune, Ahmedabad
         (Income-tax Rules 2026); FY2025-26 stays at the first four. UI replaces metro checkbox with city dropdown.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "autoca" / "backend"
CPP_DIR = REPO_ROOT / "autoca" / "cpp_engine"
WEB_DIR = REPO_ROOT / "autoca" / "web"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from py_verifier_v2 import _clear_params_cache, compute_independent_py_v2  # noqa: E402

CPP_BIN = CPP_DIR / "tax_engine"
PARAMS_FY2526 = CPP_DIR / "params_fy2526.json"
PARAMS_TY2627 = CPP_DIR / "params_ty2627.json"


def _run_cpp(payload: dict, params_path: Path) -> dict:
    proc = subprocess.run(
        [str(CPP_BIN), "--params", str(params_path)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"C++ exited {proc.returncode}: {proc.stdout!r} {proc.stderr!r}")
    out = json.loads(proc.stdout)
    for k, v in (out.get("claims") or {}).items():
        if v is not False:
            raise AssertionError(f"claims.{k} must stay False")
    return out


class TestPhase3Ty2627Params(unittest.TestCase):
    def setUp(self) -> None:
        _clear_params_cache()

    def test_bug7_ty2627_cii_384_and_fy2526_376(self) -> None:
        fy = json.loads(PARAMS_FY2526.read_text(encoding="utf-8"))
        ty = json.loads(PARAMS_TY2627.read_text(encoding="utf-8"))
        self.assertEqual(fy["capital_gains"]["cii_fy2526"], 376)
        self.assertEqual(ty["capital_gains"]["cii_fy2526"], 384)
        self.assertEqual(ty["cii_table"].get("2026"), 384)
        self.assertIn("85/2026", ty["capital_gains"].get("cii_notification", ""))

        prop_payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "capital_gains": {
                "pre_2024_properties": [
                    {"sale_price": "12000000.00", "cost_actual": "5000000.00", "purchase_fy_start": 2010}
                ]
            },
        }
        # FY2025-26: floor(50L * 376 / 167) = 1,12,57,485.02 -> gain 7,42,514.98 @ 20% = 1,48,503.00
        out_fy = _run_cpp(prop_payload, PARAMS_FY2526)["by_regime"]["NEW"]
        self.assertEqual(out_fy["cg_ltcg_112_indexed"], "742514.98")
        self.assertEqual(out_fy["cg_prop_indexed_tax"], "148503.00")

        # TY2026-27: floor(50L * 384 / 167) = 1,14,97,005.98 -> gain 5,02,994.02 @ 20% = 1,00,598.80
        out_ty_cpp = _run_cpp(prop_payload, PARAMS_TY2627)["by_regime"]["NEW"]
        out_ty_py = compute_independent_py_v2(prop_payload, period="TY2026-27")["by_regime"]["NEW"]
        self.assertEqual(out_ty_cpp["cg_ltcg_112_indexed"], "502994.02")
        self.assertEqual(out_ty_cpp["cg_prop_indexed_tax"], "100598.80")
        self.assertEqual(out_ty_py["total_tax"], out_ty_cpp["total_tax"])

    def test_bug8_hra_metro_cities_fy2526_four_vs_ty2627_eight(self) -> None:
        first_four = ("MUMBAI", "DELHI", "KOLKATA", "CHENNAI")
        new_four = ("BENGALURU", "HYDERABAD", "PUNE", "AHMEDABAD")

        def _check(city: str, params_path: Path, period: str, expected_hra: str) -> None:
            payload = {
                "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
                "regime": "OLD",
                "employers": [{
                    "gross_salary": "2000000.00",
                    "basic_plus_da": "1000000.00",
                    "hra_received": "600000.00",
                    "rent_paid": "700000.00",
                    "city": city,
                }],
            }
            r_cpp = _run_cpp(payload, params_path)["by_regime"]["OLD"]
            r_py = compute_independent_py_v2(payload, period=period)["by_regime"]["OLD"]
            self.assertEqual(r_cpp["hra_exempt"], expected_hra, f"{period} {city} cpp")
            self.assertEqual(r_py["total_tax"], r_cpp["total_tax"], f"{period} {city} parity")

        for c in first_four:
            _check(c, PARAMS_FY2526, "FY2025-26", "500000.00")
            _check(c, PARAMS_TY2627, "TY2026-27", "500000.00")
        for c in new_four:
            _check(c, PARAMS_FY2526, "FY2025-26", "400000.00")
            _check(c, PARAMS_TY2627, "TY2026-27", "500000.00")
        # Non-metro city & legacy alias
        _check("OTHER", PARAMS_FY2526, "FY2025-26", "400000.00")
        _check("OTHER", PARAMS_TY2627, "TY2026-27", "400000.00")
        _check("Bangalore", PARAMS_TY2627, "TY2026-27", "500000.00")
        _check("Bangalore", PARAMS_FY2526, "FY2025-26", "400000.00")

    def test_bug8_web_replaces_metro_checkbox_with_city_dropdown(self) -> None:
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        app_js = (WEB_DIR / "src" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn('id="in-sal-metro"', html)
        self.assertNotIn('id="in-sal2-metro"', html)
        self.assertIn('<select id="in-sal-city"', html)
        self.assertIn('<select id="in-sal2-city"', html)
        for city in ("MUMBAI", "DELHI", "KOLKATA", "CHENNAI", "BENGALURU", "HYDERABAD", "PUNE", "AHMEDABAD", "OTHER"):
            self.assertIn(f'value="{city}"', html)
        self.assertIn("in-sal-city", app_js)
        self.assertIn("in-sal2-city", app_js)
        self.assertNotIn('$("in-sal-metro")', app_js)
        self.assertNotIn('$("in-sal2-metro")', app_js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
