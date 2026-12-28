"""Tests for WP C04 KeyProvider (0600 mode, repo refusal, HMAC rotation, KMS hook)."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import unittest

SEC_DIR = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("c04_key_provider", SEC_DIR / "key_provider.py")
assert _spec and _spec.loader
_kp = importlib.util.module_from_spec(_spec)
sys.modules["c04_key_provider"] = _kp
_spec.loader.exec_module(_kp)
CloudKmsProvider = _kp.CloudKmsProvider
FileKeyProvider = _kp.FileKeyProvider
KeyProviderError = _kp.KeyProviderError


def _write_key(path: Path, mode: int = 0o600) -> None:
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        os.write(fd, json.dumps({"active_version": 1, "keys": {"1": secrets.token_hex(32)}}).encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, mode)


class KeyProviderTests(unittest.TestCase):
    def test_refuses_insecure_mode_and_path_inside_repo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            kp = Path(td) / "k.json"
            _write_key(kp, mode=0o644)
            with self.assertRaises(KeyProviderError) as cm:
                FileKeyProvider(kp)
            self.assertIn("INSECURE_KEY_MODE", str(cm.exception))

            os.chmod(kp, 0o600)
            with self.assertRaises(KeyProviderError) as cm2:
                FileKeyProvider(kp, repo_root=Path(td))
            self.assertIn("KEY_INSIDE_REPO_FORBIDDEN", str(cm2.exception))

    def test_hmac_rotation_keeps_old_version_verifiable(self) -> None:
        sample_a = b"AAAAA" + b"0000A"
        sample_z = b"ZZZZZ" + b"9999Z"
        with tempfile.TemporaryDirectory() as td:
            kp = Path(td) / "k.json"
            _write_key(kp, mode=0o600)
            prov = FileKeyProvider(kp)
            v1, mac1 = prov.compute_hmac(sample_a)
            self.assertEqual(v1, 1)
            self.assertTrue(prov.verify_hmac(sample_a, mac1, version=1))

            v2 = prov.rotate()
            self.assertEqual(v2, 2)
            v2_used, mac2 = prov.compute_hmac(sample_a)
            self.assertEqual(v2_used, 2)
            self.assertNotEqual(mac1, mac2)
            self.assertTrue(prov.verify_hmac(sample_a, mac1, version=1))
            self.assertTrue(prov.verify_hmac(sample_a, mac2, version=2))
            self.assertFalse(prov.verify_hmac(sample_z, mac2, version=2))

    def test_cloud_kms_honestly_unconfigured(self) -> None:
        with self.assertRaises(KeyProviderError) as cm:
            CloudKmsProvider().active_key()
        self.assertIn("CLOUD_KMS_NOT_CONFIGURED", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
