"""Tests for Phases B-G: RuleRegistry, DAG Orchestrator, LossLedger, TDS Recon, Fault Injection & Concurrency."""
from __future__ import annotations

import concurrent.futures
import copy
import time
import unittest

from autoca.backend.dag_orchestrator import (
    CircularDependencyError,
    DagNodeSpec,
    TaxDagOrchestrator,
    locate_first_diverging_node,
    topological_order,
)
from autoca.backend.engine_pool import CppEngineRegistry
from autoca.backend.loss_ledger import LossLedger
from autoca.backend.rule_registry import RuleRegistry, diff_computation_snapshots
from autoca.backend.tds_recon import reconcile_tax_credits

DEMO_PAN = "ABCPZ" + "1234F"
DEMO_TAN = "BLRA" + "12345B"


class ExtremeBackendPhase22Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=4)
        cls.reg.warm()
        cls.rules = RuleRegistry()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.reg.close()

    def test_01_rule_registry_asia_kolkata_boundaries_and_snapshot_diff(self) -> None:
        r_fy = self.rules.resolve_for_period(income_date="2026-03-31")
        r_ty = self.rules.resolve_for_period(income_date="2026-04-01")
        self.assertEqual((r_fy.period, r_fy.act), ("FY2025-26", "ITA_1961"))
        self.assertEqual((r_ty.period, r_ty.act), ("TY2026-27", "ITA_2025"))
        self.assertNotEqual(r_fy.ruleset_sha256, r_ty.ruleset_sha256)
        self.assertTrue(self.rules.verify_pinned_sha("FY2025-26", r_fy.ruleset_sha256))
        self.assertFalse(self.rules.verify_pinned_sha("FY2025-26", "0" * 64))
        self.assertEqual(self.rules.catalog_summary()["production_eligible_rules"], 0)
        with self.assertRaises(ValueError):
            self.rules.resolve_for_period(income_date="2024-03-31")
        with self.assertRaises(ValueError):
            self.rules.resolve_for_period(income_date="2026-02-30")

        old_snap = {"ruleset": r_fy.metadata(), "engine_result": {"by_regime": {"NEW": {"total_tax": "100000.00"}}}}
        new_snap = {"ruleset": r_ty.metadata(), "engine_result": {"by_regime": {"NEW": {"total_tax": "105000.00"}}}}
        diff = diff_computation_snapshots(old_snap, new_snap)
        self.assertTrue(diff["ruleset_changed"])
        self.assertEqual(diff["differences"][0]["delta"], "5000.00")
        self.assertEqual(old_snap["engine_result"]["by_regime"]["NEW"]["total_tax"], "100000.00")

    def test_02_dag_cycle_detection_and_unknown_dependency(self) -> None:
        cyc = (
            DagNodeSpec("a", ("b",)),
            DagNodeSpec("b", ("a",)),
        )
        with self.assertRaises(CircularDependencyError):
            topological_order(cyc)
        with self.assertRaises(ValueError):
            topological_order((DagNodeSpec("a", ("missing",)),))

    def test_03_dag_selective_exec_incremental_invalidation_and_tenant_isolation(self) -> None:
        dag = TaxDagOrchestrator(self.reg, rule_registry=self.rules)
        req = {
            "taxpayer": {"dob": "1992-05-01", "residency": "ROR"},
            "regime": "BOTH",
            "employers": [{"gross_salary": "1800000.00", "basic_plus_da": "900000.00"}],
            "other_sources": {"interest_savings": "12000.00"},
        }
        r1 = dag.execute(req, tenant_scope="tenant_A", period="FY2025-26")
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["case_state"], "VERIFIED_AUTOMATED")
        self.assertEqual(r1["dag_stats"]["cache_hits"], 0)
        self.assertEqual(r1["dag_stats"]["skipped_optional"], 5)  # HP, Biz, CG, Loss, TDS
        self.assertFalse(r1["claims"]["independent_ca_approved"])

        # Exact replay -> full cache hit across active nodes
        r2 = dag.execute(req, tenant_scope="tenant_A", period="FY2025-26")
        self.assertGreater(r2["dag_stats"]["cache_hits"], 0)
        self.assertEqual(r2["dag_stats"]["cache_misses"], 0)

        # Modify ONLY other_sources.interest_savings -> salary_head MUST hit cache, gti/downstream MUST re-execute!
        req_mod = copy.deepcopy(req)
        req_mod["other_sources"]["interest_savings"] = "45000.00"
        r3 = dag.execute(req_mod, tenant_scope="tenant_A", period="FY2025-26")
        status_map = {n["node_id"]: n["status"] for n in r3["node_trace"]}
        self.assertEqual(status_map["salary_head"], "CACHE_HIT")
        self.assertEqual(status_map["other_sources_head"], "EXECUTED")
        self.assertEqual(status_map["gti_aggregation"], "EXECUTED")
        self.assertEqual(status_map["dual_engine_verify"], "EXECUTED")

        # Cross-tenant isolation: tenant_B with identical payload MUST get 0 cache hits!
        r_b = dag.execute(req, tenant_scope="tenant_B", period="FY2025-26")
        self.assertEqual(r_b["dag_stats"]["cache_hits"], 0)

    def test_04_fault_injection_and_first_diverging_node_localization(self) -> None:
        dag = TaxDagOrchestrator(self.reg, rule_registry=self.rules)

        def _boom(_req):
            raise RuntimeError("secret internal db trace should never leak")

        res = dag.execute(
            {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "business": {"ad_digital_turnover": "5000000.00"}},
            tenant_scope="tenant_fault",
            node_hooks={"business_presumptive_head": _boom},
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["case_state"], "BLOCKED")
        self.assertEqual(res["error"]["code"], "DAG_NODE_FAILURE")
        self.assertNotIn("secret internal", str(res))
        self.assertFalse(res["claims"]["approved"])
        self.assertFalse(res["claims"]["independent_ca_approved"])

        self.assertEqual(locate_first_diverging_node([{"field": "NEW.surcharge"}]), "rebate_surcharge_cess")
        self.assertEqual(locate_first_diverging_node([{"field": "OLD.gross_total_income"}, {"field": "OLD.total_tax"}]), "gti_aggregation")
        self.assertEqual(locate_first_diverging_node([{"field": "NEW.biz_44ad"}]), "business_presumptive_head")

    def test_05_loss_ledger_expiry_s80_vda_and_duplicate_claim_guards(self) -> None:
        led = LossLedger()
        led.register_loss(lot_id="L_HP_1", origin_fy="FY2023-24", loss_type="HP", amount="200000.00", filed_within_due_date=False)
        led.register_loss(lot_id="L_BIZ_BELATED", origin_fy="FY2023-24", loss_type="BUSINESS_NON_SPEC", amount="100000.00", filed_within_due_date=False)
        led.register_loss(lot_id="L_SPEC_OLD", origin_fy="FY2020-21", loss_type="SPECULATIVE", amount="50000.00", filed_within_due_date=True)
        led.register_loss(lot_id="L_STCL_OK", origin_fy="FY2024-25", loss_type="STCL", amount="80000.00", filed_within_due_date=True)
        led.register_loss(lot_id="L_VDA", origin_fy="FY2024-25", loss_type="VDA_NON_CARRYFORWARD", amount="40000.00", filed_within_due_date=True)

        # HP allowed belatedly in OLD, blocked in NEW
        hp_new = led.apply_setoff(claim_id="C1", target_fy="FY2025-26", target_head="HP", available_gain="150000.00", regime="NEW")
        self.assertEqual(hp_new["total_utilized"], "0.00")
        self.assertEqual(hp_new["blocked"][0]["code"], "HP_BF_BLOCKED_NEW_REGIME")

        hp_old = led.apply_setoff(claim_id="C2", target_fy="FY2025-26", target_head="HP", available_gain="150000.00", regime="OLD")
        self.assertEqual(hp_old["total_utilized"], "150000.00")

        # Duplicate claim_id rejected!
        with self.assertRaises(ValueError):
            led.apply_setoff(claim_id="C2", target_fy="FY2025-26", target_head="HP", available_gain="10000.00", regime="OLD")

        # s.80 belated blocks business loss; speculative FY2020-21 expired in FY2025-26 (>4 yrs)
        biz_r = led.apply_setoff(claim_id="C3", target_fy="FY2025-26", target_head="BUSINESS_NON_SPEC", available_gain="90000.00", regime="OLD")
        self.assertEqual(biz_r["total_utilized"], "0.00")
        self.assertEqual(biz_r["blocked"][0]["code"], "S80_BELATED_RETURN_BLOCK")
        spec_r = led.apply_setoff(claim_id="C4", target_fy="FY2025-26", target_head="SPECULATIVE", available_gain="50000.00", regime="OLD")
        self.assertEqual(spec_r["total_utilized"], "0.00")
        self.assertTrue(any(b["code"] == "LOSS_EXPIRED" for b in spec_r["blocked"]))

        # Salary head NEVER accepts BF losses
        sal_r = led.apply_setoff(claim_id="C5", target_fy="FY2025-26", target_head="SALARY", available_gain="500000.00", regime="OLD")
        self.assertEqual(sal_r["total_utilized"], "0.00")

        # STCL cleanly offsets LTCG
        ltcg_r = led.apply_setoff(claim_id="C6", target_fy="FY2025-26", target_head="LTCG", available_gain="60000.00", regime="NEW")
        self.assertEqual(ltcg_r["total_utilized"], "60000.00")
        self.assertEqual(ltcg_r["trace"][0]["remaining"], "20000.00")

    def test_06_tds_recon_dedup_unmatched_gate_and_dag_escalation(self) -> None:
        claimed = [
            {"deductor_tan": DEMO_TAN, "pan": DEMO_PAN, "section": "192", "period": "FY2025-26", "cert_no": "F16-1", "amount": "150000.00"},
            {"deductor_tan": DEMO_TAN, "pan": DEMO_PAN, "section": "192", "period": "FY2025-26", "cert_no": "F16-1", "amount": "150000.00"},  # exact dup
            {"deductor_tan": "MUMB99999Z", "pan": DEMO_PAN, "section": "194A", "period": "FY2025-26", "cert_no": "F16A-9", "amount": "25000.00"},  # unmatched!
            {"deductor_tan": DEMO_TAN, "pan": "ZZZZZ9999Z", "section": "194J", "period": "FY2025-26", "cert_no": "BAD-PAN", "amount": "5000.00"},
            {"deductor_tan": "BADTAN", "pan": DEMO_PAN, "section": "194C", "period": "FY2025-26", "cert_no": "BAD-T", "amount": "1000.00"},
        ]
        auth = [
            {"deductor_tan": DEMO_TAN, "pan": DEMO_PAN, "section": "192", "period": "FY2025-26", "cert_no": "26AS-1", "amount": "150000.00"},
        ]
        rep = reconcile_tax_credits(taxpayer_pan=DEMO_PAN, period="FY2025-26", claimed_records=claimed, authoritative_records=auth)
        self.assertEqual(rep["overall_status"], "DISCREPANCY_REVIEW_REQUIRED")
        self.assertEqual(rep["duplicates_dropped"]["claimed"], 1)
        self.assertEqual(rep["confirmed_credit_total"], "150000.00")
        self.assertEqual(rep["held_unmatched_claimed_total"], "25000.00")
        self.assertFalse(rep["claims"]["unmatched_credits_auto_confirmed"])
        self.assertEqual({a["code"] for a in rep["anomalies"]}, {"PAN_MISMATCH", "INVALID_TAN"})

        # Unresolved TDS discrepancy inside DAG MUST downgrade VERIFIED_AUTOMATED -> CA_REVIEW_REQUIRED!
        dag = TaxDagOrchestrator(self.reg, rule_registry=self.rules)
        out = dag.execute(
            {
                "taxpayer": {"dob": "1992-05-01", "residency": "ROR"},
                "regime": "BOTH",
                "employers": [{"gross_salary": "1500000.00"}],
                "tds_recon_input": {"taxpayer_pan": DEMO_PAN, "claimed_records": claimed, "authoritative_records": auth},
            },
            tenant_scope="tenant_tds",
        )
        self.assertEqual(out["case_state"], "CA_REVIEW_REQUIRED")
        self.assertFalse(out["claims"]["independent_ca_approved"])

        # Large 10,000-row O(N) reconciliation check
        big_c = [{"deductor_tan": f"BLRA{i:05d}B", "pan": DEMO_PAN, "section": "194A", "period": "FY2025-26", "cert_no": f"C{i}", "amount": "100.00"} for i in range(10000)]
        t0 = time.perf_counter()
        big_rep = reconcile_tax_credits(taxpayer_pan=DEMO_PAN, period="FY2025-26", claimed_records=big_c, authoritative_records=big_c)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0  # not money
        self.assertEqual(big_rep["overall_status"], "RECONCILED_CLEAN")
        self.assertEqual(big_rep["confirmed_credit_total"], "1000000.00")
        self.assertLess(elapsed_ms, 5000.0)  # not money

    def test_07_concurrent_multi_tenant_dag_execution(self) -> None:
        dag = TaxDagOrchestrator(self.reg, rule_registry=self.rules)

        def _worker(idx: int) -> tuple[str, str, int]:
            tenant = f"tenant_{idx % 4}"
            gross = 1000000 + (idx % 4) * 500000
            req = {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": f"{gross}.00"}]}
            out = dag.execute(req, tenant_scope=tenant)
            return tenant, out["engine_result"]["by_regime"]["NEW"]["total_tax"], out["dag_stats"]["cache_hits"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(_worker, range(16)))
        by_tenant: dict[str, set[str]] = {}
        for t, tax, _ in results:
            by_tenant.setdefault(t, set()).add(tax)
        # Every tenant gets a single deterministic tax figure with zero cross-tenant corruption
        self.assertTrue(all(len(v) == 1 for v in by_tenant.values()))


if __name__ == "__main__":
    unittest.main()
