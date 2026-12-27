"""WP A07 Contract v1.1 version-negotiation and backward-compatibility tests."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from contract_version import (  # noqa: E402
    ENGINE_ACCEPT_V1_1,
    ContractVersionError,
    resolve_contract_version,
)


class TestContractV11Freeze(unittest.TestCase):
    def test_feature_flag_defaults_off(self) -> None:
        self.assertFalse(ENGINE_ACCEPT_V1_1)

    def test_version_negotiation_matrix(self) -> None:
        self.assertEqual(resolve_contract_version({"return_input_version": "1.0"}), "1.0")
        with self.assertRaises(ContractVersionError) as dis_ctx:
            resolve_contract_version({"return_input_version": "1.1"}, accept_v1_1=False)
        self.assertEqual(dis_ctx.exception.code, "CONTRACT_V1_1_DISABLED")

        self.assertEqual(resolve_contract_version({"return_input_version": "1.1"}, accept_v1_1=True), "1.1")

        for bad in (None, "0.9", "1.2", "2.0", 1.0, True):
            with self.assertRaises(ContractVersionError) as bad_ctx:
                resolve_contract_version({"return_input_version": bad}, accept_v1_1=True)
            self.assertEqual(bad_ctx.exception.code, "UNSUPPORTED_CONTRACT_VERSION")


if __name__ == "__main__":
    unittest.main()
