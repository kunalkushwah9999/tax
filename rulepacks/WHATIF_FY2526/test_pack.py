"""Unit, property, oracle, hostile, AST, and immutability tests for WHATIF_FY2526."""

from __future__ import annotations

import ast
import copy
from decimal import Decimal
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

sys.path.insert(0, str(PACK_DIR))
import reference_model as model  # noqa: E402


def _fmt(d: Decimal) -> str:
    return "0.00" if d == 0 else f"{d:.2f}"


def _pure_fake_tax_engine(doc: dict[str, Any]) -> dict[str, Any]:
    """Deterministic flat-20% oracle engine AND intentionally mutates passed arg to verify defensive copies."""
    # Mutate input dict copy aggressively: caller base_input must stay completely untouched!
    doc["__mutated_inside_compute__"] = True
    sal = Decimal(doc["salary"])
    if sal > Decimal("5000000.00"):
        return {"status": "SCOPE_BLOCKED", "reason_codes": ["TEST_CAP_EXCEEDED"]}
    d80c = min(Decimal(doc["deductions"]["80C"]), Decimal("150000.00"))
    tds = Decimal(doc["credits"]["tds"])
    if doc["regime"] == "OLD":
        taxable = max(Decimal("0.00"), sal - d80c - Decimal("50000.00"))
        gross = taxable * Decimal("0.20")
    else:
        taxable = max(Decimal("0.00"), sal - Decimal("75000.00"))
        gross = taxable * Decimal("0.15")
    net = max(Decimal("0.00"), gross - tds)
    return {
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "regime": doc["regime"],
            "net_tax_payable": _fmt(net),
            "gross_tax_before_credits": _fmt(gross),
        },
    }


def _contains_forbidden_save_word(obj: Any) -> bool:
    text = json.dumps(obj).lower()
    for word in ("saves", "save ", " save"):
        if word in text:
            return True
    return False


class TestWhatIfScenarios(unittest.TestCase):
    scenarios: list[dict[str, Any]] = []

    @classmethod
    def setUpClass(cls) -> None:
        cls.scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))["scenarios"]

    def test_all_20_scenarios(self) -> None:
        self.assertGreaterEqual(len(self.scenarios), 20)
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
                    self.assertEqual(r["advisory_label"], "DRAFT - not reviewed by a CA")
                    self.assertEqual(r["base_tax_payable"], exp["base_tax_payable"])
                    self.assertEqual(r["recommendation_suppressed"], exp["recommendation_suppressed"])
                    got_deltas = [(row["id"], row["delta_tax_payable"]) for row in r["scenarios"]]
                    self.assertEqual(got_deltas, [tuple(x) for x in exp["deltas"]])
                    self.assertEqual(r["order_dependent"], exp["order_dependent"])
                    if "alternative_total" in exp:
                        self.assertEqual(r["alternative_total"], exp["alternative_total"])
                    if sc["input"]["filing_timeliness"] == "BELATED":
                        self.assertFalse(_contains_forbidden_save_word(res))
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


class TestWhatIfPropertiesAndLiveCompute(unittest.TestCase):
    def test_seeded_240_live_compute_and_r8_belated_invariants(self) -> None:
        rng = random.Random(12345)
        timeliness_choices = ("ON_TIME", "BELATED", "UNKNOWN")
        for idx in range(240):
            sal = Decimal(rng.randint(30000000, 300000000)) / Decimal(100)
            d80c = Decimal(rng.randint(0, 10000000)) / Decimal(100)
            tds = Decimal(rng.randint(0, 5000000)) / Decimal(100)
            tl = timeliness_choices[idx % 3]
            base_inp = {
                "regime": "NEW",
                "salary": _fmt(sal),
                "deductions": {"80C": _fmt(d80c)},
                "credits": {"tds": _fmt(tds)},
            }
            add_inc = Decimal(rng.randint(100000, 5000000)) / Decimal(100)
            doc = {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "filing_timeliness": tl,
                "base_input": base_inp,
                "scenarios": [
                    {"id": "IDENTITY", "kind": "IDENTITY", "changes": []},
                    {"id": "BUMP_SAL", "kind": "INCOME_MOVE", "changes": [{"op": "ADD_MONEY", "path": ["salary"], "amount": _fmt(add_inc)}]},
                    {"id": "SWITCH_OLD", "kind": "REGIME_SWITCH", "changes": [{"op": "SET", "path": ["regime"], "value": "OLD"}]},
                ],
            }
            snapshot_before = copy.deepcopy(doc)
            res = model.run(doc, compute=_pure_fake_tax_engine)
            self.assertEqual(doc, snapshot_before)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

            r = res["results"]
            rows = {row["id"]: row for row in r["scenarios"]}
            self.assertEqual(rows["IDENTITY"]["delta_tax_payable"], "0.00")

            if rows["BUMP_SAL"]["status"] == "CALCULATED_UNAPPROVED":
                self.assertEqual(
                    Decimal(rows["BUMP_SAL"]["delta_tax_payable"]),
                    Decimal(rows["BUMP_SAL"]["scenario_tax_payable"]) - Decimal(r["base_tax_payable"]),
                )
                self.assertGreaterEqual(Decimal(rows["BUMP_SAL"]["delta_tax_payable"]), Decimal("0.00"))

            if tl in ("BELATED", "UNKNOWN"):
                self.assertTrue(r["recommendation_suppressed"])
                self.assertEqual(rows["SWITCH_OLD"]["status"], "SUPPRESSED_REGIME_SWITCH")
                self.assertIsNone(rows["SWITCH_OLD"]["delta_tax_payable"])
                self.assertFalse(_contains_forbidden_save_word(res))
            else:
                self.assertFalse(r["recommendation_suppressed"])
                self.assertEqual(rows["SWITCH_OLD"]["status"], "CALCULATED_UNAPPROVED")


class TestWhatIfSafety(unittest.TestCase):
    def test_hostile_and_param_deletion_and_ast(self) -> None:
        for h in (None, [], "bad", 42, float("1.5"), {"period": "FY2024-25"}):  # not money
            self.assertEqual(model.run(h)["status"], "SCOPE_BLOCKED")
        self.assertEqual(model.run({"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": {}, "scenarios": []}, compute="not_fn")["status"], "SCOPE_BLOCKED")
        for raw in (b'{"a": NaN}', b'{"a": 1.25}', b'{"a": 1, "a": 2}'):
            self.assertEqual(model.run_json(raw)["status"], "SCOPE_BLOCKED")

        base_params = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
        sample = {
            "period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME",
            "base_input": {"regime": "NEW"}, "scenarios": [],
            "precomputed": {"base": {"net_tax_payable": "0.00"}, "by_scenario": {}},
        }
        for k in list(base_params["parameters"].keys()):
            with self.subTest(deleted=k):
                m = copy.deepcopy(base_params)
                del m["parameters"][k]
                self.assertEqual(model.run(sample, params=m)["status"], "SCOPE_BLOCKED")

        tree = ast.parse(REF_PATH.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                self.assertNotIsInstance(node.value, float)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotEqual(node.func.id, "float")


if __name__ == "__main__":
    unittest.main()
