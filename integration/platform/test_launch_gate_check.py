"""Tests for fail-closed Slice 1 launch gate checker (Blocker 5 / SL1-12)."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import launch_gate_check


class LaunchGateCheckTests(unittest.TestCase):
    def test_real_repo_reports_launch_blocked_with_known_blockers(self) -> None:
        rep = launch_gate_check.evaluate_launch_gates()
        self.assertFalse(rep["launch_ready"])
        self.assertEqual(rep["status"], "LAUNCH_BLOCKED")
        codes = {b["code"] for b in rep["blockers"]}
        for expected in (
            "PLACEHOLDER_GRIEVANCE_EMAIL",
            "DRAFT_TERMS_NOT_LAUNCHED",
            "WEB_DRAFT_TERMS_BANNER",
            "WEB_PLACEHOLDER_CONTACT",
            "HINDI_DRAFT_TRANSLATION",
            "PRIVACY_LAWYER_REVIEW_PENDING",
            "PRIVACY_PLACEHOLDER_CONTACT",
            "RETENTION_LAWYER_REVIEW_PENDING",
            "GOLDEN_CA_SIGNOFF_PENDING",
            "ITR_CA_SIGNOFF_PENDING",
            "CLOUD_KMS_UNCONFIGURED",
        ):
            self.assertIn(expected, codes)

    def test_placeholder_email_still_blocks_even_when_ca_and_kms_ready(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            (r / "integration" / "platform").mkdir(parents=True)
            (r / "integration" / "platform" / "store.py").write_text(
                'COMPLAINT_EMAIL_PLACEHOLDER = "grievance@example.invalid"\n"terms_status": "FINAL_SIGNED"\n',
                encoding="utf-8",
            )
            (r / "taxdesk" / "itr_forms").mkdir(parents=True)
            (r / "taxdesk" / "golden_cases_v0.json").write_text(json.dumps({"approved_case_count": 30, "case_count": 30}), encoding="utf-8")
            (r / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").write_text(json.dumps({"approved_case_count": 12, "case_count": 12}), encoding="utf-8")
            rep = launch_gate_check.evaluate_launch_gates(r)
            self.assertFalse(rep["launch_ready"])
            self.assertEqual({b["code"] for b in rep["blockers"]}, {"PLACEHOLDER_GRIEVANCE_EMAIL"})

    def test_clean_synthetic_repo_passes_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            (r / "integration" / "platform").mkdir(parents=True)
            (r / "integration" / "platform" / "store.py").write_text(
                'COMPLAINT_EMAIL_PLACEHOLDER = "grievance@example.org"\n"terms_status": "FINAL_SIGNED"\n',
                encoding="utf-8",
            )
            (r / "web" / "messages").mkdir(parents=True)
            (r / "web" / "index.html").write_text("<html>grievance@example.org</html>", encoding="utf-8")
            (r / "web" / "messages" / "hi.json").write_text(json.dumps({"meta": {"status": "REVIEWED_FINAL"}}), encoding="utf-8")
            (r / "docs" / "privacy").mkdir(parents=True)
            for fn in ("PRIVACY_NOTICE.md", "CONSENT_AND_RIGHTS.md", "BREACH_RESPONSE.md", "RETENTION_POLICY.md"):
                (r / "docs" / "privacy" / fn).write_text("# Counsel Approved\nContact: grievance@example.org\n", encoding="utf-8")
            (r / "docs" / "privacy" / "retention_params.json").write_text(json.dumps({"status": "LAWYER_APPROVED"}), encoding="utf-8")
            (r / "taxdesk" / "itr_forms").mkdir(parents=True)
            (r / "taxdesk" / "golden_cases_v0.json").write_text(json.dumps({"approved_case_count": 30, "case_count": 30}), encoding="utf-8")
            (r / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").write_text(json.dumps({"approved_case_count": 12, "case_count": 12}), encoding="utf-8")
            rep = launch_gate_check.evaluate_launch_gates(r)
            self.assertTrue(rep["launch_ready"], msg=rep)


if __name__ == "__main__":
    unittest.main()
