"""Unit tests for autoca/deploy/env_check.py (fail-closed OCI preflight validator)."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location("env_check", REPO_ROOT / "autoca" / "deploy" / "env_check.py")
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class TestEnvCheck(unittest.TestCase):
    def _valid_base(self) -> dict[str, str]:
        # Synthetic non-secret test hex alternating 01..ef (never a real key)
        kek = "0123456789abcdef" * 4
        return {
            "AUTOCA_HOST": "127.0.0.1",
            "AUTOCA_PORT": "8795",
            "AUTOCA_WORKERS": "4",
            "AUTOCA_ALLOWED_HOSTS": "app.example.org",
            "AUTOCA_KEK_HEX": kek,
            "LAUNCH_ENABLED": "false",
            "LIVE_FILING_ENABLED": "false",
            "LIVE_PAYMENTS_ENABLED": "false",
            "WHATSAPP_ENABLED": "false",
        }

    def test_valid_env_passes(self) -> None:
        self.assertEqual(_MOD.validate_env(self._valid_base()), [])

    def test_rejects_placeholders_public_bind_and_low_entropy(self) -> None:
        bad = self._valid_base()
        bad["AUTOCA_HOST"] = "0.0.0.0"
        bad["AUTOCA_ALLOWED_HOSTS"] = "tax.example.invalid"
        bad["AUTOCA_KEK_HEX"] = "0" * 64
        bad["AUTOCA_WORKERS"] = "999"
        issues = _MOD.validate_env(bad)
        self.assertGreaterEqual(len(issues), 4)
        joined = "\n".join(issues)
        self.assertNotIn("0" * 64, joined)  # never echoes secret value

    def test_live_flags_fail_closed_without_creds(self) -> None:
        env = self._valid_base()
        env["LAUNCH_ENABLED"] = "true"
        env["GRIEVANCE_EMAIL"] = "grievance-placeholder@example.invalid"
        env["LIVE_FILING_ENABLED"] = "true"
        env["LIVE_PAYMENTS_ENABLED"] = "true"
        env["WHATSAPP_ENABLED"] = "true"
        env["TAXDESK_DB_HOST"] = "10.0.0.5"
        env["TAXDESK_DB_PASSWORD"] = "short"
        issues = _MOD.validate_env(env)
        self.assertEqual(len(issues), 5)


if __name__ == "__main__":
    unittest.main()
