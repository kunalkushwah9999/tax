"""Unit, property, oracle, hostile, AST, and contract tests for PRES_FY2526."""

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
ICI_0_1_1_SCHEMA = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1_1" / "ici_0_1_1.schema.json"

sys.path.insert(0, str(PACK_DIR))
import reference_model as model  # noqa: E402


def _oracle_quantize(val: Fraction, mode: str) -> Decimal:
    scaled = val * 100
    n, d = scaled.numerator, scaled.denominator
    if mode == "CEILING_PAISE":
        p = (n + d - 1) // d
    else:
        p = (2 * n + d) // (2 * d)
    return Decimal(p) / Decimal(100)


def _oracle_pres(inp: dict[str, Any]) -> Decimal:
    rds = inp.get("readings") or {}
    rd01 = rds.get("RD-PRES-01", "ROUND_HALF_UP")
    rd02 = rds.get("RD-PRES-02", "EXACT_PROPORTIONAL_TONS")
    scheme = inp["scheme"]
    if scheme in ("44AD", "44ADA"):
        dig = Decimal(inp["digital_receipts"])
        cash = Decimal(inp["cash_receipts"])
        if scheme == "44AD":
            floor_f = Fraction(dig) * Fraction(6, 100) + Fraction(cash) * Fraction(8, 100)
        else:
            floor_f = (Fraction(dig) + Fraction(cash)) * Fraction(50, 100)
        floor_d = _oracle_quantize(floor_f, rd01)
        decl = Decimal(inp["declared_profit"]) if inp.get("declared_profit") is not None else floor_d
        return max(floor_d, decl)

    agg_f = Fraction(0)
    sum_v = Decimal("0.00")
    for v in inp["vehicles"]:
        m = v["months_owned"]
        if v["vehicle_kind"] == "HEAVY":
            gvw = Fraction(Decimal(v["gross_vehicle_weight_tons"]))
            tons = Fraction((gvw.numerator + gvw.denominator - 1) // gvw.denominator) if rd02 == "CEIL_WHOLE_TON" else gvw
            vf = tons * Fraction(1000) * m
        else:
            vf = Fraction(7500) * m
        agg_f += vf
        vd = _oracle_quantize(vf, rd01)
        v_decl = Decimal(v["declared_income"]) if v.get("declared_income") is not None else vd
        sum_v += max(vd, v_decl)
    out = max(sum_v, _oracle_quantize(agg_f, rd01))
    if inp.get("declared_profit") is not None:
        out = max(out, Decimal(inp["declared_profit"]))
    return out


class TestPresScenarios(unittest.TestCase):
    scenarios: list[dict[str, Any]] = []

    @classmethod
    def setUpClass(cls) -> None:
        doc = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
        cls.scenarios = doc["scenarios"]

    def test_all_scenarios_match_expected_and_oracle(self) -> None:
        self.assertGreaterEqual(len(self.scenarios), 26)
        for sc in self.scenarios:
            with self.subTest(scenario=sc["id"]):
                inp_before = copy.deepcopy(sc["input"])
                res = model.run(sc["input"])
                self.assertEqual(sc["input"], inp_before)
                for k, v in model.CLAIMS_FALSE.items():
                    self.assertIs(res["claims"][k], False)
                exp = sc["expected"]
                self.assertEqual(res["status"], exp["status"])
                if exp["status"] == "CALCULATED_UNAPPROVED":
                    r = res["results"]
                    self.assertEqual(r["business_net"], exp["business_net"])
                    self.assertEqual(r["business_net"], f"{_oracle_pres(sc['input']):.2f}")
                    self.assertEqual(r["itr_form_hint"], exp["itr_form_hint"])
                    self.assertEqual(r["order_dependent"], exp["order_dependent"])
                    if "alternative_total" in exp:
                        self.assertEqual(r["alternative_total"], exp["alternative_total"])
                else:
                    self.assertEqual(res["reason_codes"], exp["reason_codes"])

    def test_valid_and_invalid_examples(self) -> None:
        val_dir = PACK_DIR / "examples" / "valid"
        inv_dir = PACK_DIR / "examples" / "invalid"
        val_files = sorted(val_dir.glob("*.json"))
        inv_files = sorted(inv_dir.glob("*.json"))
        self.assertGreaterEqual(len(val_files), 12)
        self.assertGreaterEqual(len(inv_files), 12)
        for vf in val_files:
            with self.subTest(valid=vf.name):
                res = model.run_json(vf.read_bytes())
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        for inf in inv_files:
            with self.subTest(invalid=inf.name):
                res_json = model.run_json(inf.read_bytes())
                self.assertEqual(res_json["status"], "SCOPE_BLOCKED")
                parsed = json.loads(inf.read_text(encoding="utf-8"), parse_float=Decimal)
                res_obj = model.run(parsed)
                self.assertEqual(res_obj["status"], "SCOPE_BLOCKED")


class TestPresProperties(unittest.TestCase):
    def test_seeded_300_properties(self) -> None:
        rng = random.Random(12345)
        for idx in range(300):
            tp = {"taxpayer_type": "INDIVIDUAL", "residency": "ROR" if idx % 7 != 0 else "RNOR"}
            mode = idx % 3
            if mode == 0:
                dig = Decimal(rng.randint(0, 15000000)) / Decimal(100)
                cash = Decimal(rng.randint(0, 500000)) / Decimal(100)
                base = {
                    "period": "FY2025-26", "act": "ITA_1961", "regime": "DUAL",
                    "taxpayer": tp, "scheme": "44AD",
                    "digital_receipts": f"{dig:.2f}", "cash_receipts": f"{cash:.2f}",
                }
                res = model.run(base)
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(res["results"]["business_net"], f"{_oracle_pres(base):.2f}")
                self.assertEqual(
                    res["results"]["by_regime"]["NEW"],
                    res["results"]["by_regime"]["OLD"],
                )
                # Monotonicity on adding 100.00 digital receipts
                bumped = copy.deepcopy(base)
                bumped["digital_receipts"] = f"{dig + Decimal('100.00'):.2f}"
                res_b = model.run(bumped)
                self.assertGreaterEqual(Decimal(res_b["results"]["business_net"]), Decimal(res["results"]["business_net"]))
                # Declared profit below floor blocked
                floor_d = Decimal(res["results"]["deemed_floor"])
                if floor_d >= Decimal("0.01"):
                    low = copy.deepcopy(base)
                    low["declared_profit"] = f"{floor_d - Decimal('0.01'):.2f}"
                    self.assertEqual(model.run(low)["status"], "SCOPE_BLOCKED")
            elif mode == 1:
                dig = Decimal(rng.randint(0, 4000000)) / Decimal(100)
                cash = Decimal(rng.randint(0, 200000)) / Decimal(100)
                base = {
                    "period": "FY2025-26", "act": "ITA_1961", "regime": "NEW",
                    "taxpayer": tp, "scheme": "44ADA",
                    "digital_receipts": f"{dig:.2f}", "cash_receipts": f"{cash:.2f}",
                }
                res = model.run(base)
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(res["results"]["business_net"], f"{_oracle_pres(base):.2f}")
                # CEILING_PAISE >= ROUND_HALF_UP invariant
                c_res = model.run(base, readings={"RD-PRES-01": "CEILING_PAISE"})
                self.assertGreaterEqual(Decimal(c_res["results"]["business_net"]), Decimal(res["results"]["business_net"]))
            else:
                n_v = rng.randint(1, 10)
                vehs = []
                for vi in range(n_v):
                    if rng.randint(0, 1) == 0:
                        vehs.append({"id": f"L{vi}", "vehicle_kind": "LIGHT", "months_owned": rng.randint(1, 12)})
                    else:
                        gvw = Decimal(rng.randint(1201, 3500)) / Decimal(100)
                        vehs.append({
                            "id": f"H{vi}", "vehicle_kind": "HEAVY",
                            "gross_vehicle_weight_tons": f"{gvw:.2f}",
                            "months_owned": rng.randint(1, 12),
                        })
                base = {
                    "period": "FY2025-26", "act": "ITA_1961", "regime": "NEW",
                    "taxpayer": tp, "scheme": "44AE", "vehicles": vehs,
                }
                res = model.run(base)
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(res["results"]["business_net"], f"{_oracle_pres(base):.2f}")
                # Permutation invariance of vehicles list
                perm = copy.deepcopy(base)
                rng.shuffle(perm["vehicles"])
                self.assertEqual(
                    model.run(perm)["results"]["business_net"],
                    res["results"]["business_net"],
                )
                # CEIL_WHOLE_TON >= EXACT_PROPORTIONAL_TONS
                ceil_res = model.run(base, readings={"RD-PRES-02": "CEIL_WHOLE_TON"})
                self.assertGreaterEqual(Decimal(ceil_res["results"]["business_net"]), Decimal(res["results"]["business_net"]))


class TestPresSafetyAndContracts(unittest.TestCase):
    def test_hostile_and_boundary_inputs(self) -> None:
        hostiles = [
            None, [], "bad", 42, float("1.5"),  # not money
            {"period": "FY2024-25", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AD", "digital_receipts": "0.00", "cash_receipts": "0.00"},
            {"period": "FY2025-26", "act": "ITA_2025", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AD", "digital_receipts": "0.00", "cash_receipts": "0.00"},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "HUF", "residency": "ROR"}, "scheme": "44AD", "digital_receipts": "0.00", "cash_receipts": "0.00"},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AE", "vehicles": [{"id": "V1", "vehicle_kind": "LIGHT", "gross_vehicle_weight_tons": "12.01", "months_owned": 12}]},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AE", "vehicles": [{"id": "V1", "vehicle_kind": "HEAVY", "gross_vehicle_weight_tons": "12.00", "months_owned": 12}]},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AE", "vehicles": [{"id": "V1", "vehicle_kind": "LIGHT", "months_owned": 0}]},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AE", "vehicles": [{"id": "V1", "vehicle_kind": "LIGHT", "months_owned": 13}]},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AD", "digital_receipts": "-0.00", "cash_receipts": "0.00"},
            {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}, "scheme": "44AD", "digital_receipts": "100000.00", "cash_receipts": "0.00", "opted_out_prior_5y": True},
        ]
        for idx, h in enumerate(hostiles):
            with self.subTest(hostile=idx):
                self.assertEqual(model.run(h)["status"], "SCOPE_BLOCKED")

        # Strict JSON rejections
        for bad_raw in (b'{"a": NaN}', b'{"a": 1.25}', b'{"regime": "NEW", "regime": "OLD"}', b"\xff\xfe"):
            self.assertEqual(model.run_json(bad_raw)["status"], "SCOPE_BLOCKED")

    def test_all_params_deletion_fails_closed(self) -> None:
        base_params = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
        sample = {
            "period": "FY2025-26", "act": "ITA_1961", "regime": "NEW",
            "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"},
            "scheme": "44AD", "digital_receipts": "1000000.00", "cash_receipts": "0.00",
        }
        self.assertGreaterEqual(len(base_params["parameters"]), 26)
        for key in list(base_params["parameters"].keys()):
            with self.subTest(deleted_param=key):
                mut = copy.deepcopy(base_params)
                del mut["parameters"][key]
                self.assertEqual(model.run(sample, params=mut)["status"], "SCOPE_BLOCKED")

    def test_ast_no_float_in_reference_model(self) -> None:
        tree = ast.parse(REF_PATH.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                self.assertNotIsInstance(node.value, float)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotEqual(node.func.id, "float")

    @unittest.skipUnless(ICI_0_1_REF.is_file(), "ICI_0_1 contract dir absent in standalone zip archive")
    def test_return_input_and_ici_contract_adapters(self) -> None:
        spec = importlib.util.spec_from_file_location("ici01_ref_check", ICI_0_1_REF)
        assert spec is not None and spec.loader is not None
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        ret_in = {
            "return_input_version": "1.0",
            "period": {"income_fy": "2025-26", "assessment_year": "2026-27", "act": "ITA_1961"},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1985-06-15"},
            "regime": "BOTH",
            "credits": {"tds": "10000.00", "tcs": "0.00", "advance_tax": "5000.00", "self_assessment_tax": "0.00"},
        }
        # Missing context must fail closed
        self.assertEqual(model.from_return_input(ret_in)["status"], "SCOPE_BLOCKED")

        out = model.from_return_input(ret_in, {"scheme": "44AD", "digital_receipts": "1000000.00", "cash_receipts": "0.00"})
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out["results"]["business_net"], "60000.00")

        ici_01 = model.to_ici_part(out, return_input=ret_in, version="0.1")
        errs = [f for f in ici_mod.validate(ici_01) if f["severity"] == "ERROR"]
        self.assertEqual(errs, [])

        # ICI 0.1.1 flag emission check
        ici_011 = model.to_ici_part(out, return_input=ret_in, version="0.1.1")
        self.assertEqual(ici_011["ici_version"], "0.1.1")
        self.assertEqual(ici_011["by_regime"]["NEW"]["heads"]["business_profession"]["flags"], ["PRESUMPTIVE_44AD"])
        if ICI_0_1_1_SCHEMA.is_file():
            schema_txt = ICI_0_1_1_SCHEMA.read_text(encoding="utf-8")
            self.assertIn("PRESUMPTIVE_44AD", schema_txt)


if __name__ == "__main__":
    unittest.main()
