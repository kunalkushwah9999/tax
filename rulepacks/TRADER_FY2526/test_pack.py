"""Unit, property, oracle, hostile, AST, and contract tests for TRADER_FY2526."""

from __future__ import annotations

import ast
import copy
from decimal import Decimal
from fractions import Fraction
import importlib.util
import json
from pathlib import Path
import random
import sys
import unittest
from typing import Any


PACK_DIR = Path(__file__).resolve().parent
REF_PATH = PACK_DIR / "reference_model.py"
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
SCENARIOS_PATH = PACK_DIR / "scenarios.json"
REPO_ROOT = PACK_DIR.parent.parent
ICI_0_1_REF = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1" / "reference_model.py"

sys.path.insert(0, str(PACK_DIR))
import reference_model as model  # noqa: E402


def _rhu(val: Fraction) -> Decimal:
    s = val * 100
    return Decimal((2 * s.numerator + s.denominator) // (2 * s.denominator)) / Decimal(100)


def _oracle_trader(inp: dict[str, Any]) -> tuple[Decimal, Decimal, Decimal, bool]:
    rds = inp.get("readings") or {}
    rd01 = rds.get("RD-TRAD-01", "ABS_PNL_ONLY")
    rd02 = rds.get("RD-TRAD-02", "TURNOVER_RATIO")
    fno_g = Decimal("0.00")
    fno_t = Decimal("0.00")
    for t in inp.get("fno_trades", []):
        p = Decimal(t["pnl"])
        fno_g += p
        fno_t += abs(p)
        if t["instrument"] == "OPTIONS" and rd01 == "ABS_PNL_PLUS_SALE_PREMIUM":
            fno_t += Decimal(t.get("option_sale_premium") or "0.00")
    int_g = Decimal("0.00")
    int_t = Decimal("0.00")
    for t in inp.get("intraday_equity_trades", []):
        p = Decimal(t["pnl"])
        int_g += p
        int_t += abs(p)
    tot_t = fno_t + int_t
    exp = inp.get("expenses") or {}
    f_d = Decimal(exp.get("fno_direct", "0.00"))
    i_d = Decimal(exp.get("intraday_direct", "0.00"))
    com = Decimal(exp.get("common_overhead", "0.00"))
    if com == 0:
        fc, ic = Decimal("0.00"), Decimal("0.00")
    elif fno_t > 0 and int_t > 0:
        if rd02 == "EQUAL_SPLIT":
            fc = _rhu(Fraction(com) / 2)
        else:
            fc = _rhu(Fraction(com) * Fraction(fno_t) / Fraction(tot_t))
        ic = com - fc
    elif int_t > 0 and fno_t == 0:
        fc, ic = Decimal("0.00"), com
    else:
        fc, ic = com, Decimal("0.00")
    f_net = fno_g - f_d - fc
    s_net = int_g - i_d - ic
    lim = Decimal("10000000.00") if inp.get("cash_receipts_exceed_5pct", False) else Decimal("100000000.00")
    return f_net, s_net, tot_t, (tot_t > lim)


def _fmt(d: Decimal) -> str:
    return "0.00" if d == 0 else f"{d:.2f}"


class TestTraderScenarios(unittest.TestCase):
    scenarios: list[dict[str, Any]] = []

    @classmethod
    def setUpClass(cls) -> None:
        cls.scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))["scenarios"]

    def test_all_scenarios_match_expected_and_oracle(self) -> None:
        self.assertGreaterEqual(len(self.scenarios), 24)
        for sc in self.scenarios:
            with self.subTest(scenario=sc["id"]):
                before = copy.deepcopy(sc["input"])
                res = model.run(sc["input"])
                self.assertEqual(sc["input"], before)
                for k in model.CLAIMS_FALSE:
                    self.assertIs(res["claims"][k], False)
                exp = sc["expected"]
                self.assertEqual(res["status"], exp["status"])
                if exp["status"] == "CALCULATED_UNAPPROVED":
                    r = res["results"]
                    of_net, os_net, o_tot, o_aud = _oracle_trader(sc["input"])
                    self.assertEqual(r["business_net"], exp["business_net"])
                    self.assertEqual(r["speculative_net"], exp["speculative_net"])
                    self.assertEqual(r["total_turnover"], exp["total_turnover"])
                    self.assertEqual(r["tax_audit_44ab_required"], exp["tax_audit_44ab_required"])
                    self.assertEqual(r["business_net"], _fmt(of_net))
                    self.assertEqual(r["speculative_net"], _fmt(os_net))
                    self.assertEqual(r["total_turnover"], _fmt(o_tot))
                    self.assertEqual(r["tax_audit_44ab_required"], o_aud)
                    self.assertEqual(r["order_dependent"], exp["order_dependent"])
                    if "alternative_turnover" in exp:
                        self.assertEqual(r["alternative_turnover"], exp["alternative_turnover"])
                    if "alternative_total" in exp:
                        self.assertEqual(r["alternative_total"], exp["alternative_total"])
                else:
                    self.assertEqual(res["reason_codes"], exp["reason_codes"])

    def test_valid_and_invalid_examples(self) -> None:
        vals = sorted((PACK_DIR / "examples" / "valid").glob("*.json"))
        invs = sorted((PACK_DIR / "examples" / "invalid").glob("*.json"))
        self.assertGreaterEqual(len(vals), 10)
        self.assertGreaterEqual(len(invs), 10)
        for p in vals:
            with self.subTest(valid=p.name):
                self.assertEqual(model.run_json(p.read_bytes())["status"], "CALCULATED_UNAPPROVED")
        for p in invs:
            with self.subTest(invalid=p.name):
                self.assertEqual(model.run_json(p.read_bytes())["status"], "SCOPE_BLOCKED")
                parsed = json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal)
                self.assertEqual(model.run(parsed)["status"], "SCOPE_BLOCKED")


class TestTraderProperties(unittest.TestCase):
    def test_seeded_260_properties(self) -> None:
        rng = random.Random(12345)
        tp = {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}
        for idx in range(260):
            n_f = rng.randint(0, 6)
            n_i = rng.randint(0, 6)
            fno = []
            for j in range(n_f):
                inst = "OPTIONS" if rng.randint(0, 1) else "FUTURES"
                pnl = Decimal(rng.randint(-50000000, 50000000)) / Decimal(100)
                item: dict[str, Any] = {"id": f"F{idx}_{j}", "instrument": inst, "pnl": _fmt(pnl)}
                if inst == "OPTIONS" and rng.randint(0, 1):
                    item["option_sale_premium"] = _fmt(Decimal(rng.randint(0, 50000000)) / Decimal(100))
                fno.append(item)
            intra = [{"id": f"E{idx}_{j}", "pnl": _fmt(Decimal(rng.randint(-30000000, 30000000)) / Decimal(100))} for j in range(n_i)]
            exp = {
                "fno_direct": _fmt(Decimal(rng.randint(0, 500000)) / Decimal(100)),
                "intraday_direct": _fmt(Decimal(rng.randint(0, 500000)) / Decimal(100)),
                "common_overhead": _fmt(Decimal(rng.randint(0, 500000)) / Decimal(100)),
            }
            doc = {
                "period": "FY2025-26", "act": "ITA_1961", "regime": "DUAL",
                "taxpayer": tp, "fno_trades": fno, "intraday_equity_trades": intra,
                "expenses": exp, "cash_receipts_exceed_5pct": bool(idx % 5 == 0),
            }
            res = model.run(doc)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
            r = res["results"]
            of_net, os_net, o_tot, o_aud = _oracle_trader(doc)
            self.assertEqual(r["business_net"], _fmt(of_net))
            self.assertEqual(r["speculative_net"], _fmt(os_net))
            self.assertEqual(r["total_turnover"], _fmt(o_tot))
            self.assertEqual(r["tax_audit_44ab_required"], o_aud)
            self.assertEqual(r["by_regime"]["NEW"], r["by_regime"]["OLD"])
            # Sign / non-aggregation conservation: sum(net) == fno_gross + intra_gross - sum(all expenses)
            sum_all_exp = Decimal(exp["fno_direct"]) + Decimal(exp["intraday_direct"]) + Decimal(exp["common_overhead"])
            gross_fno = sum((Decimal(t["pnl"]) for t in fno), Decimal("0.00"))
            gross_int = sum((Decimal(t["pnl"]) for t in intra), Decimal("0.00"))
            self.assertEqual(Decimal(r["business_net"]) + Decimal(r["speculative_net"]), gross_fno + gross_int - sum_all_exp)

            # Permutation invariance
            perm = copy.deepcopy(doc)
            rng.shuffle(perm["fno_trades"])
            rng.shuffle(perm["intraday_equity_trades"])
            pres = model.run(perm)["results"]
            self.assertEqual(pres["business_net"], r["business_net"])
            self.assertEqual(pres["speculative_net"], r["speculative_net"])
            self.assertEqual(pres["total_turnover"], r["total_turnover"])


class TestTraderSafetyAndContracts(unittest.TestCase):
    def test_hostile_and_boundary_inputs(self) -> None:
        hostiles = [
            None, [], "bad", 99, float("1.5"),  # not money
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "BOGUS"}, "fno_trades": []},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "fno_trades": [{"id": "F1", "instrument": "COMMODITY", "pnl": "10.00"}]},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "fno_trades": [], "readings": {"RD-TRAD-99": "X"}},
        ]
        for h in hostiles:
            self.assertEqual(model.run(h)["status"], "SCOPE_BLOCKED")
        for raw in (b'{"x": Infinity}', b'{"x": 2.5}', b'{"a": 1, "a": 2}'):
            self.assertEqual(model.run_json(raw)["status"], "SCOPE_BLOCKED")

    def test_all_params_deletion_fails_closed(self) -> None:
        base_params = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
        sample = {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "100.00"}]}
        for k in list(base_params["parameters"].keys()):
            with self.subTest(deleted_param=k):
                m = copy.deepcopy(base_params)
                del m["parameters"][k]
                self.assertEqual(model.run(sample, params=m)["status"], "SCOPE_BLOCKED")

    def test_ast_no_float_in_reference_model(self) -> None:
        tree = ast.parse(REF_PATH.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                self.assertNotIsInstance(node.value, float)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotEqual(node.func.id, "float")

    @unittest.skipUnless(ICI_0_1_REF.is_file(), "ICI_0_1 contract dir absent in standalone zip")
    def test_return_input_and_ici_contract_with_losses(self) -> None:
        spec = importlib.util.spec_from_file_location("ici01_trad_check", ICI_0_1_REF)
        assert spec is not None and spec.loader is not None
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        ret_in = {
            "return_input_version": "1.0",
            "period": {"income_fy": "2025-26", "assessment_year": "2026-27", "act": "ITA_1961"},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1990-01-01"},
            "regime": "BOTH",
            "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        }
        self.assertEqual(model.from_return_input(ret_in)["status"], "SCOPE_BLOCKED")
        out = model.from_return_input(
            ret_in,
            {
                "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "-50000.00"}],
                "intraday_equity_trades": [{"id": "E1", "pnl": "-25000.00"}],
            },
        )
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        ici_01 = model.to_ici_part(out, return_input=ret_in, version="0.1")
        errs = [f for f in ici_mod.validate(ici_01) if f["severity"] == "ERROR"]
        self.assertEqual(errs, [])
        self.assertEqual(ici_01["by_regime"]["NEW"]["heads"]["business_profession"]["net"], "-50000.00")
        self.assertEqual(ici_01["by_regime"]["NEW"]["heads"]["business_profession"]["speculative_net"], "-25000.00")


if __name__ == "__main__":
    unittest.main()
