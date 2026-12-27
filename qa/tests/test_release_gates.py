"""Tests for WP E05 release gate evaluator (honest GATE_CLOSED + fake GATE_OPEN check)."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

QA_DIR = Path(__file__).resolve().parent.parent
if str(QA_DIR) not in sys.path:
    sys.path.insert(0, str(QA_DIR))

from release_gates import collect_facts, evaluate_gates  # noqa: E402


class ReleaseGatesTests(unittest.TestCase):
    def test_current_repo_evaluates_gate_closed_draft_only(self) -> None:
        out = evaluate_gates(collect_facts(QA_DIR.parent))
        self.assertEqual(out["verdict"], "GATE_CLOSED")
        self.assertEqual(out["banner"], "DRAFT ONLY")
        self.assertFalse(out["production_ready"])
        self.assertTrue(any("CA_GOLDEN_PENDING" in r for r in out["failing_reasons"]))

    def test_all_green_synthetic_facts_open_gate(self) -> None:
        facts = {
            "seal_intact": True,
            "ca_golden_approved": 30,
            "ca_golden_total": 30,
            "ca_itr_approved": 12,
            "ca_itr_total": 12,
            "official_cbdt_schemas_pinned": True,
            "mysql_84_verified": True,
            "cloud_kms_configured": True,
            "dpdp_counsel_signed": True,
            "benchmarks_representative": True,
        }
        out = evaluate_gates(facts)
        self.assertEqual(out["verdict"], "GATE_OPEN")
        self.assertTrue(out["production_ready"])
        self.assertEqual(out["failing_reasons"], [])

    def test_missing_ca_or_seal_closes_gate(self) -> None:
        out = evaluate_gates({
            "seal_intact": False,
            "ca_golden_approved": 29,
            "ca_golden_total": 30,
            "ca_itr_approved": 12,
            "ca_itr_total": 12,
            "official_cbdt_schemas_pinned": True,
            "mysql_84_verified": True,
            "cloud_kms_configured": True,
            "dpdp_counsel_signed": True,
            "benchmarks_representative": True,
        })
        self.assertEqual(out["verdict"], "GATE_CLOSED")
        self.assertIn("SEAL_MISMATCH", out["failing_reasons"])


if __name__ == "__main__":
    unittest.main()
