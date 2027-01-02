"""Unit tests for autoca/deploy/env_check.py (fail-closed OCI preflight validator)."""
from __future__ import annotations

import base64
import importlib.util
import os
from pathlib import Path
import secrets
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from autoca.backend.kms_envelope import KmsError, LocalEnvKekProvider  # noqa: E402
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
            "AUTOCA_TRUST_PROXY_IP": "true",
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

    def test_all_7_adapter_flags_https_tan_smtp_and_kms_preflight(self) -> None:
        env = self._valid_base()
        env.update({
            "LIVE_FILING_ENABLED": "true",
            "CBDT_ERI_LICENSE_ID": "ERI001",
            "CBDT_ERI_API_BASE_URL": "http://insecure.unit.test",
            "CBDT_ERI_CERT_PATH": "/etc/autoca/eri.pem",
            "LIVE_GST_FILING_ENABLED": "true",
            "GSP_PROVIDER": "unitgsp",
            "GSP_CLIENT_ID": "cid",
            "GSP_CLIENT_SECRET": "csec",
            "GSP_BASE_URL": "http://insecure.unit.test",
            "LIVE_TDS_FILING_ENABLED": "true",
            "TRACES_TAN": "BAD_TAN",
            "TRACES_USER": "tuser",
            "TRACES_API_KEY": "tkey",
            "LIVE_PAYMENTS_ENABLED": "true",
            "PG_KEY_ID": "kid",
            "PG_KEY_SECRET": "REPLACE_SECRET",
            "PG_WEBHOOK_SECRET": "whsec",
            "WHATSAPP_ENABLED": "true",
            "WABA_PHONE_NUMBER_ID": "not_digits",
            "WABA_TOKEN": "tok",
            "SMTP_ENABLED": "true",
            "SMTP_HOST": "smtp.unit.test",
            "SMTP_PORT": "99999",
            "SMTP_USER": "mailer",
            "SMTP_PASSWORD": "unit-value-only",
            "SMTP_FROM": "noreply@unit.test",
            "CLOUD_KMS_ENABLED": "true",
            "KMS_PROVIDER": "OCI_VAULT",
            "KMS_KEY_URI": "bad-uri",
        })
        issues = _MOD.validate_env(env)
        self.assertEqual(len(issues), 7)
        joined = "\n".join(issues)
        self.assertNotIn("unit-value-only", joined)
        self.assertNotIn("csec", joined)
        self.assertIn("https:// CBDT_ERI_API_BASE_URL", joined)
        self.assertIn("https:// GSP_BASE_URL", joined)
        self.assertIn("TRACES_TAN", joined)
        self.assertIn("PG_KEY_SECRET", joined)
        self.assertIn("WABA_PHONE_NUMBER_ID", joined)
        self.assertIn("SMTP_PORT", joined)
        self.assertIn("KMS_KEY_URI", joined)

    def test_kms_from_env_accepts_autoca_kek_hex_and_rejects_ambiguous_dual_kek(self) -> None:
        kek_hex = "0123456789abcdef" * 4
        with patch.dict(os.environ, {"AUTOCA_KEK_HEX": kek_hex, "AUTOCA_KEK_ID": "oci-beta-v1"}, clear=True):
            prov = LocalEnvKekProvider.from_env()
            self.assertIsNotNone(prov)
            assert prov is not None
            self.assertEqual(prov.key_id, "oci-beta-v1")
            dek = secrets.token_bytes(32)
            wrapped = prov.wrap_dek(dek, "ten_alpha")
            self.assertEqual(prov.unwrap_dek(wrapped, "ten_alpha"), dek)
            with self.assertRaises(KmsError):
                prov.unwrap_dek(wrapped, "ten_beta")

        with patch.dict(os.environ, {"AUTOCA_KEK_HEX": "a" * 64}, clear=True):
            with self.assertRaises(KmsError):
                LocalEnvKekProvider.from_env()

        kek_b64 = base64.b64encode(bytes.fromhex(kek_hex)).decode("ascii")
        with patch.dict(os.environ, {"AUTOCA_KEK_HEX": kek_hex, "AUTOCA_MASTER_KEK_B64": kek_b64}, clear=True):
            with self.assertRaises(KmsError):
                LocalEnvKekProvider.from_env()

    def test_server_main_rejects_invalid_env_port_and_workers(self) -> None:
        from autoca.backend import server as srv_mod
        with patch.dict(os.environ, {"AUTOCA_PORT": "99999"}, clear=True):
            with self.assertRaises(SystemExit):
                srv_mod.main([])
        with patch.dict(os.environ, {"AUTOCA_WORKERS": "0"}, clear=True):
            with self.assertRaises(SystemExit):
                srv_mod.main([])


if __name__ == "__main__":
    unittest.main()
