"""Comprehensive tests for Dual-Engine Differential Verifier, Case-State Machine & Escalation Telemetry (DR-022)."""
from __future__ import annotations

import copy
from decimal import Decimal
import http.client
import json
from pathlib import Path
import random
import sys
import threading
import unittest
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.verifier import (  # noqa: E402
    EscalationLedger,
    cross_verify_return,
    transition_case_state,
)
from integration.engine.orchestrator import Orchestrator  # noqa: E402
from rulepacks._contracts.RETURN_INPUT_V1.reference_model import from_golden_case  # noqa: E402

GOLDEN_PATH = REPO_ROOT / "taxdesk" / "golden_cases_v0.json"


class DualEngineVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=2)
        cls.reg.warm()
        cls.orch = Orchestrator(repo_root=REPO_ROOT)
        cls.golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()
        cls.reg.close()

    def test_01_state_machine_enforces_valid_and_blocks_illegal_transitions(self) -> None:
        hist: list[str] = []
        self.assertEqual(transition_case_state(hist, "INTAKE_PENDING"), "INTAKE_PENDING")
        self.assertEqual(transition_case_state(hist, "CALCULATION_READY"), "CALCULATION_READY")
        self.assertEqual(transition_case_state(hist, "CALCULATING"), "CALCULATING")
        self.assertEqual(transition_case_state(hist, "INDEPENDENT_VERIFICATION_PENDING"), "INDEPENDENT_VERIFICATION_PENDING")
        self.assertEqual(transition_case_state(hist, "VERIFICATION_FAILED"), "VERIFICATION_FAILED")
        # CRITICAL INVARIANT: cannot jump from VERIFICATION_FAILED to VERIFIED_AUTOMATED or READY_FOR_NEXT_AUTHORIZED_STEP!
        with self.assertRaises(ValueError):
            transition_case_state(hist, "VERIFIED_AUTOMATED")
        with self.assertRaises(ValueError):
            transition_case_state(hist, "READY_FOR_NEXT_AUTHORIZED_STEP")
        self.assertEqual(transition_case_state(hist, "CA_REVIEW_REQUIRED"), "CA_REVIEW_REQUIRED")
        with self.assertRaises(ValueError):
            transition_case_state([], "NOT_A_REAL_STATE")

    def test_02_all_30_golden_cases_dual_verified_with_zero_fake_approvals(self) -> None:
        ledger = EscalationLedger()
        v1_matched = 0
        v2_matched = 0
        incomplete_escalated = 0
        for c in self.golden["cases"]:
            cid = str(c.get("case_id", c.get("id", "")))
            ri = from_golden_case(c)
            out = cross_verify_return({}, self.reg, return_input_v1=ri, py_orchestrator=self.orch, ledger=ledger)
            # Honesty invariant: human CA approval / filing / production flags are ALWAYS False!
            self.assertFalse(out["claims"]["independent_ca_approved"], msg=cid)
            self.assertFalse(out["claims"]["approved"], msg=cid)
            self.assertFalse(out["claims"]["filing_ready"], msg=cid)
            self.assertFalse(out["claims"]["production_ready"], msg=cid)
            self.assertTrue(out["claims"]["human_signoff_required"], msg=cid)
            self.assertEqual(out["verification"]["discrepancies"], [], msg=f"{cid}: {out['verification']['discrepancies']}")
            if cid == "G29":
                # G29 has unknown interest amount -> MUST NEVER be promoted to VERIFIED_AUTOMATED!
                incomplete_escalated += 1
                self.assertEqual(out["case_state"], "CA_REVIEW_REQUIRED", msg=cid)
                self.assertFalse(out["verification"]["dual_engine_matched"], msg=cid)
            elif cid == "G30":
                # BUG-P29-01: G30 has unknown OLD deduction inventory -> math cross-checks, comparison MUST be suppressed & escalated!
                incomplete_escalated += 1
                self.assertEqual(out["case_state"], "CA_REVIEW_REQUIRED", msg=cid)
                self.assertIsNone(out["engine_result"]["comparison"]["cheaper_regime"], msg=cid)
                self.assertTrue(out["engine_result"]["comparison"]["recommendation_suppressed"], msg=cid)
                self.assertTrue(out["verification"]["dual_engine_matched"], msg=cid)
            elif out["verification"]["path_b_engine"] == "ASSEMBLER_FY2526_RULEPACKS" and out["verification"]["dual_engine_matched"]:
                v1_matched += 1
                self.assertEqual(out["case_state"], "VERIFIED_AUTOMATED", msg=cid)
                self.assertGreaterEqual(out["verification"]["fields_checked"], 8, msg=cid)
            elif out["verification"]["path_b_engine"] == "PY_VERIFIER_V2_DECIMAL" and out["verification"]["dual_engine_matched"]:
                v2_matched += 1
                self.assertEqual(out["case_state"], "VERIFIED_AUTOMATED", msg=cid)
                self.assertGreaterEqual(out["verification"]["fields_checked"], 14, msg=cid)
            else:
                self.fail(f"Unexpected golden outcome {cid}: {out}")

        # r9 ASSEMBLER fix (CENTRAL_STATE_GOVT employer) moved one golden case from the v2 fallback
        # to the independent rule-pack path: 25 via ASSEMBLER_FY2526_RULEPACKS, 3 via PY_VERIFIER_V2_DECIMAL.
        self.assertEqual(v1_matched, 25)
        self.assertEqual(v2_matched, 3)
        self.assertEqual(incomplete_escalated, 2)
        snap = ledger.snapshot()
        self.assertEqual(snap["total_eligible_processed_cases"], 30)
        self.assertEqual(snap["dual_engine_verified_count"], 28)
        self.assertEqual(snap["cases_requiring_ca_review"], 2)
        self.assertEqual(snap["verification_failed_count"], 0)
        self.assertEqual(snap["measurement_label"], "MEASURED_FROM_LIVE_REQUESTS_NOT_A_MARKETING_CLAIM")

    def test_03_fault_injected_one_rupee_discrepancy_blocks_verification(self) -> None:
        ri = from_golden_case(self.golden["cases"][29])
        real_compute = self.orch.compute

        def _tampered_compute(*args, **kwargs):
            env = copy.deepcopy(real_compute(*args, **kwargs))
            orig_tax = Decimal(str(env["by_regime"]["NEW"]["total_tax"]))
            env["by_regime"]["NEW"]["total_tax"] = f"{orig_tax + Decimal('1.00'):.2f}"
            return env

        fake_orch = mock.Mock()
        fake_orch.compute.side_effect = _tampered_compute
        out = cross_verify_return({}, self.reg, return_input_v1=ri, py_orchestrator=fake_orch)
        self.assertFalse(out["ok"])
        self.assertEqual(out["case_state"], "VERIFICATION_FAILED")
        self.assertTrue(out["escalation"]["required"])
        self.assertEqual(out["escalation"]["reasons"][0]["code"], "CROSS_ENGINE_DISCREPANCY")
        self.assertEqual(out["verification"]["discrepancies"][0]["delta"], "-1.00")
        self.assertFalse(out["claims"]["dual_engine_matched"])
        self.assertFalse(out["claims"]["independent_ca_approved"])

    def test_04_metamorphic_properties_and_unknown_completeness(self) -> None:
        pool = self.reg.get("FY2025-26")

        # Monotonicity: increasing gross salary never reduces rounded total income
        prev_ti = Decimal("-1.00")
        for gross in (400000, 600000, 1200000, 1275000, 1600000, 2800000):
            r = pool.compute({"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": f"{gross}.00"}]})
            self.assertTrue(r["ok"])
            ti = Decimal(r["by_regime"]["NEW"]["total_income_rounded"])
            self.assertGreaterEqual(ti, prev_ti)
            prev_ti = ti

        # Employer reordering invariance: [E1, E2] == [E2, E1] exact paisa equality
        e1 = {"gross_salary": "900000.00", "basic_plus_da": "450000.00", "hra_received": "120000.00", "rent_paid": "180000.00", "metro_city": True, "professional_tax": "1200.00"}
        e2 = {"gross_salary": "1400000.00", "basic_plus_da": "700000.00", "hra_received": "0.00", "rent_paid": "0.00", "metro_city": False, "professional_tax": "1300.00"}
        r_ab = cross_verify_return({"taxpayer": {"dob": "1992-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [e1, e2]}, self.reg)
        r_ba = cross_verify_return({"taxpayer": {"dob": "1992-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [e2, e1]}, self.reg)
        self.assertEqual(r_ab["engine_result"]["by_regime"]["NEW"]["total_tax"], r_ba["engine_result"]["by_regime"]["NEW"]["total_tax"])
        self.assertEqual(r_ab["engine_result"]["by_regime"]["OLD"]["total_tax"], r_ba["engine_result"]["by_regime"]["OLD"]["total_tax"])

        # Determinism: identical inputs produce identical input_sha256 & tax
        r_det = cross_verify_return({"taxpayer": {"dob": "1992-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [e1, e2]}, self.reg)
        self.assertEqual(r_ab["input_sha256"], r_det["input_sha256"])

        # Unknown completeness MUST never coerce to 0.00 -> routes to CA_REVIEW_REQUIRED
        unk = cross_verify_return({"screening": {"income_completeness": "UNKNOWN"}, "employers": [e1]}, self.reg)
        self.assertFalse(unk["ok"])
        self.assertEqual(unk["case_state"], "CA_REVIEW_REQUIRED")
        self.assertEqual(unk["state_history"], ["INTAKE_PENDING", "DATA_INCOMPLETE", "CA_REVIEW_REQUIRED"])
        self.assertEqual(unk["escalation"]["reasons"][0]["code"], "CORE_INCOME_COMPLETENESS_UNKNOWN")

    def test_05_seeded_dual_engine_differential_fuzz_50(self) -> None:
        base_ri = copy.deepcopy(from_golden_case(self.golden["cases"][29]))
        base_ri["fact_status"]["deductions"] = "CONFIRMED"
        base_ri["completeness"]["deduction_inventory_complete"] = True
        base_ri["deductions"]["80CCD_1B"] = "0.00"
        rng = random.Random(20261224)
        for i in range(50):
            ri = copy.deepcopy(base_ri)
            gross = rng.choice([0, 400000, 750000, 1200000, 1275000, 1275010, 1500000, 2400000, 4999990])
            sav = rng.choice([0, 5000, 15000])
            fd = rng.choice([0, 10000, 60000])
            ri["taxpayer"]["dob"] = rng.choice(["1995-06-15", "1966-03-31", "1966-04-01", "1946-03-31", "1946-04-01"])
            ri["salary_by_employer"][0]["gross_salary_before_standard_deduction"] = f"{gross}.00"
            ri["other_sources"]["interest_savings"] = f"{sav}.00"
            ri["other_sources"]["interest_deposits"] = f"{fd}.00"
            ri["interest"]["eligible_savings"] = f"{sav}.00"
            ri["interest"]["eligible_bank_fd"] = f"{fd}.00"
            ri["deductions"]["80C"] = f"{rng.choice([0, 50000, 150000, 200000])}.00"
            ri["deductions"]["80D"] = f"{rng.choice([0, 25000, 60000])}.00"
            out = cross_verify_return({}, self.reg, return_input_v1=ri, py_orchestrator=self.orch)
            self.assertEqual(out["verification"]["discrepancies"], [], msg=f"case {i}: {out['verification']}")
            self.assertIn(out["case_state"], ("VERIFIED_AUTOMATED", "CALCULATED_UNAPPROVED"))

    def test_06_live_http_verified_endpoint_and_metrics_zero_pii(self) -> None:
        ri = copy.deepcopy(from_golden_case(self.golden["cases"][29]))
        ri["fact_status"]["deductions"] = "CONFIRMED"
        ri["completeness"]["deduction_inventory_complete"] = True
        ri["deductions"] = {"80C": "0.00", "80D": "0.00", "80CCD_1B": "0.00"}
        body = json.dumps({"return_input_v1": ri}).encode("utf-8")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v2/compute/verified", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
        r = c.getresponse()
        data = json.loads(r.read().decode("utf-8"))
        c.close()
        self.assertEqual(r.status, 200)
        self.assertEqual(data["case_state"], "VERIFIED_AUTOMATED")
        self.assertTrue(data["verification"]["dual_engine_matched"])
        self.assertFalse(data["claims"]["independent_ca_approved"])

        # Metrics endpoint returns real measured counts & zero PII
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", "/api/v2/verifier/metrics")
        rm = c.getresponse()
        mtxt = rm.read().decode("utf-8")
        m = json.loads(mtxt)
        c.close()
        self.assertEqual(rm.status, 200)
        self.assertGreaterEqual(m["total_eligible_processed_cases"], 1)
        self.assertGreaterEqual(m["dual_engine_verified_count"], 1)
        self.assertNotIn("@", mtxt)

    def test_07_path_b_v2_surcharge_cg_44ad_44ada_ty2627_and_fault_injection(self) -> None:
        scenarios = [
            ("surcharge_50L_marginal", "FY2025-26", {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "5125000.00"}]}),
            ("surcharge_1Cr_marginal", "FY2025-26", {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "10200000.00"}]}),
            ("surcharge_2Cr_marginal", "FY2025-26", {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "20300000.00"}]}),
            ("surcharge_5Cr_marginal", "FY2025-26", {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "50500000.00"}]}),
            ("surcharge_15cap_cg_div", "FY2025-26", {"taxpayer": {"dob": "1985-05-05", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "18000000.00"}], "capital_gains": {"stcg_111a": "5000000.00", "ltcg_112a": "8000000.00"}, "other_sources": {"dividends": "4000000.00"}}),
            ("cg_111a_112a_vda_loss", "FY2025-26", {"taxpayer": {"dob": "1995-02-02", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "900000.00"}], "capital_gains": {"stcg_111a": "250000.00", "ltcg_112a": "350000.00", "ltcg_112_no_index": "100000.00", "vda_proceeds": "500000.00", "vda_cost": "200000.00"}}),
            ("cg_pre2024_prop_cii", "FY2025-26", {"taxpayer": {"dob": "1980-03-31", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "1500000.00"}], "capital_gains": {"pre_2024_properties": [{"sale_price": "12000000.00", "cost_actual": "3000000.00", "purchase_fy_start": 2010, "exemption_54_54ec": "0.00"}]}}),
            ("presumptive_44ad_mix", "FY2025-26", {"taxpayer": {"dob": "1988-06-10", "residency": "ROR"}, "regime": "BOTH", "business": {"ad_digital_turnover": "15000000.00", "ad_cash_turnover": "500000.00"}}),
            ("presumptive_44ada", "FY2025-26", {"taxpayer": {"dob": "1992-09-12", "residency": "ROR"}, "regime": "BOTH", "business": {"ada_gross_receipts": "6000000.00", "ada_cash_receipts": "100000.00"}}),
            ("buyback_fy2526_div", "FY2025-26", {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "1600000.00"}], "capital_gains": {"buyback_proceeds": "300000.00", "buyback_cost": "100000.00", "buyback_is_ltcg": True}}),
            ("buyback_ty2627_cg", "TY2026-27", {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "1600000.00"}], "capital_gains": {"buyback_proceeds": "300000.00", "buyback_cost": "100000.00", "buyback_is_ltcg": True}}),
            ("ty2627_44ad_cg_sc", "TY2026-27", {"taxpayer": {"dob": "1975-03-31", "residency": "ROR"}, "regime": "BOTH", "business": {"ad_digital_turnover": "20000000.00", "ad_cash_turnover": "800000.00"}, "capital_gains": {"stcg_111a": "4000000.00", "ltcg_112a": "2500000.00", "vda_proceeds": "1000000.00", "vda_cost": "400000.00"}}),
        ]
        for lbl, per, req in scenarios:
            out = cross_verify_return(req, self.reg, period=per)
            self.assertTrue(out["verification"]["dual_engine_matched"], msg=f"{lbl}: {out['verification']}")
            self.assertEqual(out["verification"]["status"], "DUAL_ENGINE_MATCH_EXTENDED", msg=lbl)
            self.assertEqual(out["verification"]["path_b_engine"], "PY_VERIFIER_V2_DECIMAL", msg=lbl)
            self.assertEqual(out["verification"]["fields_checked"], 28, msg=lbl)
            self.assertEqual(out["verification"]["discrepancies"], [], msg=lbl)
            self.assertEqual(out["case_state"], "VERIFIED_AUTOMATED", msg=lbl)
            self.assertFalse(out["claims"]["independent_ca_approved"], msg=lbl)

        # Fault injection on Path B v2 surcharge MUST trip VERIFICATION_FAILED & CA_REVIEW_REQUIRED
        from autoca.backend import verifier as vmod
        real_v2 = vmod.compute_independent_py_v2

        def _tamper_v2(req, period="FY2025-26"):
            res = copy.deepcopy(real_v2(req, period=period))
            orig = Decimal(res["by_regime"]["NEW"]["surcharge"])
            res["by_regime"]["NEW"]["surcharge"] = f"{orig + Decimal('10.00'):.2f}"
            return res

        with mock.patch.object(vmod, "compute_independent_py_v2", side_effect=_tamper_v2):
            bad = cross_verify_return(scenarios[0][2], self.reg, period="FY2025-26")
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["case_state"], "VERIFICATION_FAILED")
        self.assertTrue(bad["escalation"]["required"])
        self.assertFalse(bad["claims"]["dual_engine_matched"])
        self.assertEqual(bad["verification"]["discrepancies"][0]["field"], "NEW.surcharge")

    def test_08_phase23_regressions_unsupported_period_and_negative_salary(self) -> None:
        # BUG-P23-01: Unsupported period MUST raise ValueError (HTTP 422), NEVER silently fall back to FY2025-26!
        with self.assertRaises(ValueError):
            cross_verify_return({}, self.reg, period="FY2099-00")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        for ep, payload in (
            ("/api/v2/compute/verified", {"period": "FY2099-00", "return_data": {}}),
            ("/api/v2/compute", {"period": "FY2025-26", "return_data": {"employers": [{"gross_salary": "-100.00"}]}}),
            ("/api/v2/compute/verified", {"period": "FY2025-26", "return_data": {"employers": [{"gross_salary": "-100.00"}]}}),
            ("/api/v2/dag/execute", {"period": "FY2025-26", "return_data": {"employers": [{"gross_salary": "-100.00"}]}}),
        ):
            raw = json.dumps(payload).encode("utf-8")
            c.request("POST", ep, body=raw, headers={"Content-Type": "application/json", "Content-Length": str(len(raw))})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, 422, msg=f"{ep} {payload} returned {r.status}")
        c.close()


if __name__ == "__main__":
    unittest.main()
