"""Round 3: 600-case deterministic differential fuzz (C++20 vs Python Decimal) & deploy smoke_check tests."""
from __future__ import annotations

from decimal import Decimal
import os
from pathlib import Path
import random
import sys
import tempfile
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.verifier import cross_verify_return  # noqa: E402
from autoca.deploy.smoke_check import run_smoke_check  # noqa: E402


def _inr(paise: int) -> str:
    d = Decimal(max(0, paise)) / Decimal(100)
    return f"{d:.2f}"


def _build_random_return(rng: random.Random, period: str, idx: int) -> dict:
    age_cat = rng.choice(["NORMAL", "NORMAL", "NORMAL", "SENIOR", "SUPER_SENIOR"])
    # Mix exact boundary neighborhoods with wide random income profiles.
    if idx % 5 == 0:
        sal = rng.choice([0, 75000, 475000, 1275000, 1275010, 1275100, 5075000, 5075500, 10075000, 20075000, 50075000])
        sal_p = sal * 100 + rng.choice([0, 1, 49, 50, 99])
    else:
        sal_p = rng.randint(0, 6_000_000) * 100 + rng.randint(0, 99)

    basic_p = (sal_p * rng.randint(30, 55)) // 100
    emp = {
        "gross_salary": _inr(sal_p),
        "perquisites": _inr(rng.randint(0, 200_000) * 100 if rng.random() < 0.35 else 0),  # not money
        "basic_plus_da": _inr(basic_p),
        "hra_received": _inr((basic_p * rng.randint(0, 50)) // 100 if rng.random() < 0.5 else 0),  # not money
        "rent_paid": _inr(rng.randint(0, 600_000) * 100 if rng.random() < 0.5 else 0),  # not money
        "professional_tax": _inr(rng.choice([0, 200, 2400, 2500]) * 100),
        "employer_nps_80ccd2": _inr((basic_p * rng.randint(0, 14)) // 100 if rng.random() < 0.3 else 0),  # not money
    }
    emps = [emp]
    if rng.random() < 0.25:  # not money
        emps.append({"gross_salary": _inr(rng.randint(0, 1_500_000) * 100 + rng.randint(0, 99))})

    hps = []
    if rng.random() < 0.4:  # not money
        kind = rng.choice(["SELF_OCCUPIED", "LET_OUT"])
        hps.append({
            "kind": kind,
            "annual_rent": _inr(rng.randint(0, 1_200_000) * 100 if kind == "LET_OUT" else 0),
            "municipal_taxes": _inr(rng.randint(0, 80_000) * 100 if kind == "LET_OUT" else 0),
            "interest_paid": _inr(rng.randint(0, 450_000) * 100),
        })

    cg: dict[str, str] = {}
    if rng.random() < 0.45:  # not money
        cg["stcg_111a"] = _inr(rng.randint(0, 5_000_000) * 100)
        cg["ltcg_112a"] = _inr(rng.randint(0, 5_000_000) * 100)
        cg["ltcg_112_no_index"] = _inr(rng.randint(0, 2_000_000) * 100)
    if rng.random() < 0.2:  # not money
        v_cost = rng.randint(0, 400_000) * 100
        cg["vda_proceeds"] = _inr(v_cost + rng.randint(0, 600_000) * 100)
        cg["vda_cost"] = _inr(v_cost)
    if period == "TY2026-27" and rng.random() < 0.2:  # not money
        b_cost = rng.randint(0, 300_000) * 100
        cg["buyback_proceeds"] = _inr(b_cost + rng.randint(0, 400_000) * 100)
        cg["buyback_cost"] = _inr(b_cost)

    biz: dict[str, str] = {}
    if rng.random() < 0.3:  # not money
        biz["ad_digital_turnover"] = _inr(rng.randint(0, 8_000_000) * 100)
        biz["ad_cash_turnover"] = _inr(rng.randint(0, 500_000) * 100)
    if rng.random() < 0.25:  # not money
        biz["ada_gross_receipts"] = _inr(rng.randint(0, 5_000_000) * 100)

    os_in = {
        "interest_savings": _inr(rng.randint(0, 80_000) * 100),
        "interest_deposits": _inr(rng.randint(0, 400_000) * 100),
        "dividends": _inr(rng.randint(0, 800_000) * 100 if rng.random() < 0.4 else 0),  # not money
        "winnings_115bb": _inr(rng.randint(0, 100_000) * 100 if rng.random() < 0.15 else 0),  # not money
        "online_games_115bbj": _inr(rng.randint(0, 100_000) * 100 if rng.random() < 0.15 else 0),  # not money
    }
    ded = {
        "80C": _inr(rng.randint(0, 200_000) * 100),
        "80D": _inr(rng.randint(0, 75_000) * 100),
        "80D_parents": _inr(rng.randint(0, 75_000) * 100),
        "parents_senior": rng.choice([True, False]),
        "80CCD_1B": _inr(rng.randint(0, 60_000) * 100),
        "80E": _inr(rng.randint(0, 120_000) * 100 if rng.random() < 0.25 else 0),  # not money
    }
    if age_cat in ("SENIOR", "SUPER_SENIOR"):
        ded["80TTB"] = _inr(rng.randint(0, 60_000) * 100)

    return {
        "period": period,
        "taxpayer": {"age_category": age_cat, "residency": "ROR"},
        "employers": emps,
        "house_properties": hps,
        "business": biz,
        "capital_gains": cg,
        "other_sources": os_in,
        "deductions": ded,
    }


class TestRound3DifferentialFuzzAndSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = CppEngineRegistry(size_per_period=2)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.registry.close()

    def test_600_random_multi_head_returns_zero_paise_parity(self) -> None:
        rng = random.Random(20270102)
        mismatches: list[str] = []
        for period in ("FY2025-26", "TY2026-27"):
            for idx in range(300):
                payload = _build_random_return(rng, period, idx)
                res = cross_verify_return(payload, self.registry, period=period)
                ver = res.get("verification") or {}
                if not ver.get("dual_engine_matched") or ver.get("discrepancies"):
                    mismatches.append(f"{period}#{idx}: {ver.get('discrepancies')}")
                    if len(mismatches) >= 5:
                        break
        self.assertEqual(mismatches, [], msg="\n".join(mismatches))

    def test_deploy_smoke_check_against_live_loopback_server(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            srv = create_server(
                host="127.0.0.1",
                port=0,
                db_path=os.path.join(td, "smoke.db"),
                pool_size=1,
                pbkdf2_iterations=1000,
                secure_cookies=False,
            )
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                base = f"http://127.0.0.1:{srv.server_address[1]}"
                # Plain HTTP refused by default unless --allow-http is passed
                with self.assertRaises(ValueError):
                    run_smoke_check(base, allow_http=False)
                rep = run_smoke_check(base, allow_http=True, expect_hsts=False)
                self.assertTrue(rep["ok"], msg=f"smoke_check failed: {rep}")
                self.assertEqual(rep["passed"], rep["total"])
            finally:
                srv.shutdown()
                srv.server_close()
                srv.registry.close()
                srv.store.close()


if __name__ == "__main__":
    unittest.main()
