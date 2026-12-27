"""Cross-check tests: independent calculator + routing + fuzzer vs real Orchestrator (WP A04/A05/A06)."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

ASSURANCE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = ASSURANCE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.assurance.calc.runner import compute_independent  # noqa: E402
from integration.assurance.fuzz.fuzzer import run_fuzz  # noqa: E402
from integration.assurance.routing import DISCLAIMER_TEXT, route_assurance  # noqa: E402
from integration.engine.orchestrator import Orchestrator  # noqa: E402


def _golden_to_input(case: dict) -> dict:
    return {
        "return_input_version": "1.0",
        "period": case["period"],
        "taxpayer": {"type": case["taxpayer_type"], "residency": case["residency"], "dob": case["dob"]},
        "regime": case["regime"],
        "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
        "salary_by_employer": case["salary_by_employer"],
        "interest": case["interest"],
        "house_properties": [],
        "other_sources": {
            "interest_savings": "0.00", "interest_deposits": "0.00", "interest_refund": "0.00",
            "dividends": "0.00", "family_pension": "0.00", "gifts_non_relative_total": "0.00", "winnings": "0.00",
        },
        "deductions": case["deductions"],
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        "fact_status": {
            "salary": case["fact_status"].get("salary", "UNKNOWN"),
            "interest": case["fact_status"].get("interest", "UNKNOWN"),
            "house_property": "CONFIRMED",
            "other_sources": "CONFIRMED",
            "deductions": case["fact_status"].get("deductions", "UNKNOWN"),
            "credits": "CONFIRMED",
        },
        "completeness": {
            "income_completeness": case["income_completeness"],
            "deduction_inventory_complete": case["deduction_inventory_complete"],
        },
        "screening": case["screening"],
        "unmodelled_income": None,
    }


class TestAssuranceVsEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.orch = Orchestrator(repo_root=REPO_ROOT)
        cls.golden = json.loads((REPO_ROOT / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"), parse_float=Decimal)
        cls.schema = json.loads((ASSURANCE_DIR / "contract" / "assurance_result_v1.schema.json").read_text(encoding="utf-8"))

    def _assert_closed_envelope(self, env: dict) -> None:
        self.assertEqual(set(env.keys()), set(self.schema["required"]))
        self.assertEqual(env["assurance_version"], "1.0")
        self.assertEqual(env["disclaimer"], DISCLAIMER_TEXT)
        self.assertEqual(env["claims"], {"ca_approved": False, "filing_ready": False, "externally_verified": False})

    def test_all_30_golden_cases_match_or_route_honestly(self) -> None:
        auto = needs = expert = 0
        for case in self.golden["cases"]:
            eng = self.orch.asm_mod.run_golden_case(case)
            inp = _golden_to_input(case)
            indep = compute_independent(inp)
            env = route_assurance(inp, eng, engine_bundle_sha256=self.orch.bundle_sha256, independent_result=indep)
            self._assert_closed_envelope(env)
            if env["route"] == "AUTO_CLEARED":
                auto += 1
                for cmp in env["comparisons"]:
                    self.assertEqual(cmp["status"], "MATCH", msg=case["case_id"])
                    self.assertEqual(cmp["diff"], "0.00", msg=case["case_id"])
            elif env["route"] == "NEEDS_INFO":
                needs += 1
            else:
                expert += 1
        self.assertEqual(auto, 20)
        self.assertEqual(needs, 0)
        # 5 warning-note boundary cases (G05, G08, G09, G19, G21: 25/25 exact math!) + G26-G30
        self.assertEqual(expert, 10)

    def test_routing_precedence_and_belated_h8(self) -> None:
        c = self.golden["cases"][1]  # G02 NEW
        eng = self.orch.asm_mod.run_golden_case(c)
        inp = _golden_to_input(c)
        # Belated filer gets no regime recommendation even when BOTH requested
        inp_both = dict(inp, regime="BOTH", filing={"return_type": "BELATED", "filing_date": "2026-10-01", "due_date": "2026-07-31"})
        c_both = dict(c, regime="BOTH")
        eng_both = self.orch.asm_mod.run_golden_case(c_both)
        env_bel = route_assurance(inp_both, eng_both, engine_bundle_sha256=self.orch.bundle_sha256)
        self.assertIsNone(env_bel["cheaper_regime_safe"])

        # Synthetic mismatch -> EXPERT_REVIEW beats NEEDS_INFO (using OLD/incomplete inventory)
        eng_tampered = json.loads(json.dumps(eng))
        eng_tampered["by_regime"]["NEW"]["total_tax"] = "999.00"
        inp_ni = json.loads(json.dumps(inp))
        inp_ni["fact_status"]["credits"] = "UNKNOWN"
        env_mm = route_assurance(inp_ni, eng_tampered, engine_bundle_sha256=self.orch.bundle_sha256)
        self.assertEqual(env_mm["route"], "EXPERT_REVIEW")

        # Statutory trigger -> CA_REQUIRED_BY_LAW beats EXPERT_REVIEW
        env_ca = route_assurance(
            inp_ni,
            eng_tampered,
            engine_bundle_sha256=self.orch.bundle_sha256,
            statutory_ca_triggers=[{"code": "SYNTH_STAT", "message": "test", "rule_id": "R1"}],
        )
        self.assertEqual(env_ca["route"], "CA_REQUIRED_BY_LAW")

        # Missing fact alone (when engine status is CALCULATED_UNAPPROVED) -> NEEDS_INFO
        inp_unk = dict(inp, completeness={"income_completeness": "UNKNOWN", "deduction_inventory_complete": True})
        env_ni = route_assurance(inp_unk, eng, engine_bundle_sha256=self.orch.bundle_sha256)
        self.assertEqual(env_ni["route"], "NEEDS_INFO")

    def test_differential_fuzz_300_cases_zero_mismatches(self) -> None:
        rep = run_fuzz(count=300, seed=20261227)
        self.assertEqual(rep["mismatch"], 0, msg=str(rep["mismatches"][:2]))
        self.assertEqual(rep["match"] + rep["not_modelled"], 300)
        self.assertGreater(rep["boundary_hits"]["near_12l"], 0)
        self.assertGreater(rep["boundary_hits"]["near_50l"], 0)
        self.assertGreater(rep["boundary_hits"]["senior_edge"], 0)
        self.assertGreater(rep["boundary_hits"]["super_senior_edge"], 0)


if __name__ == "__main__":
    unittest.main()
