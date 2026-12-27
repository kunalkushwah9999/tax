"""WP E07 dependency policy, lock-file, SBOM, and core stdlib-only tests."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

TOOLS_DIR = Path(__file__).resolve().parent
INT_DIR = TOOLS_DIR.parent
REPO_ROOT = INT_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from check_deps import check_core_stdlib_only, check_package_lock_json, check_requirements_text, load_policy  # noqa: E402
from make_sbom import DEFAULT_OUT, build_sbom  # noqa: E402

SAMPLE_HASH = "a" * 64
FAKE_POLICY = {
    "allowed_spdx_licenses": ["MIT", "Apache-2.0"],
    "banned_packages": ["evilpkg"],
    "allow": {"python": ["goodlib"], "node": ["okjs"]},
    "approved_packages": [
        {"ecosystem": "python", "name": "goodlib", "version": "1.2.3", "license": "MIT", "sha256": SAMPLE_HASH, "component": "test", "adr": "ADR-014"}
    ],
}


class TestDependencyTools(unittest.TestCase):
    def test_requirements_pinned_unpinned_unlisted_banned_license_hash(self) -> None:
        ok_txt = f"goodlib==1.2.3 --hash=sha256:{SAMPLE_HASH}\n"
        self.assertEqual(check_requirements_text(ok_txt, FAKE_POLICY), [])
        self.assertTrue(check_requirements_text("goodlib>=1.0.0\n", FAKE_POLICY))
        self.assertTrue(check_requirements_text(f"otherlib==1.0.0 --hash=sha256:{SAMPLE_HASH}\n", FAKE_POLICY))
        self.assertTrue(any("banned package" in e for e in check_requirements_text(f"evilpkg==1.0.0 --hash=sha256:{SAMPLE_HASH}\n", FAKE_POLICY)))
        self.assertTrue(any("missing sha256 hash" in e for e in check_requirements_text("goodlib==1.2.3\n", FAKE_POLICY)))
        self.assertTrue(check_requirements_text(f"goodlib==1.2.3 --hash=sha256:{'b' * 64}\n", FAKE_POLICY))
        self.assertTrue(check_requirements_text(f"goodlib==1.2.3rc1 --hash=sha256:{SAMPLE_HASH}\n", FAKE_POLICY))
        bad_lic_pol = dict(FAKE_POLICY, allowed_spdx_licenses=["Apache-2.0"])
        self.assertTrue(check_requirements_text(ok_txt, bad_lic_pol))

    def test_package_lock_and_drift(self) -> None:
        man = json.dumps({"dependencies": {"okjs": "1.0.0"}})
        lock_ok = json.dumps({"packages": {"": {"dependencies": {"okjs": "1.0.0"}}, "node_modules/okjs": {"integrity": "sha512-abc", "license": "MIT"}}})
        self.assertEqual(check_package_lock_json(lock_ok, FAKE_POLICY, man), [])
        lock_drift = json.dumps({"packages": {"": {"dependencies": {}}, "node_modules/okjs": {"integrity": "sha512-abc", "license": "MIT"}}})
        self.assertTrue(check_package_lock_json(lock_drift, FAKE_POLICY, man))
        lock_bad_lic = json.dumps({"packages": {"": {"dependencies": {"okjs": "1.0.0"}}, "node_modules/okjs": {"integrity": "sha512-abc", "license": "GPL-3.0"}}})
        self.assertTrue(check_package_lock_json(lock_bad_lic, FAKE_POLICY, man))

    def test_live_core_stdlib_only_and_fake_violation(self) -> None:
        pol = load_policy()
        self.assertEqual(check_core_stdlib_only(REPO_ROOT, list(pol["core_stdlib_only_roots"])), [])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "core" / "bad.py"
            p.parent.mkdir()
            p.write_text("import requests\n", encoding="utf-8")
            self.assertTrue(check_core_stdlib_only(Path(td), ["core"]))

    def test_sbom_current_on_disk(self) -> None:
        pol = load_policy()
        expected = json.dumps(build_sbom(pol), indent=2, ensure_ascii=True) + "\n"
        self.assertEqual(DEFAULT_OUT.read_text(encoding="utf-8"), expected)


if __name__ == "__main__":
    unittest.main()
