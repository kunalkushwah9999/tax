"""Cross-contract integration test matrix exercising frozen ICI_0_1 against all consumers."""
from __future__ import annotations

from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
import unittest

CT_DIR = Path(__file__).resolve().parent
REPO_ROOT = CT_DIR.parent.parent


def _load(name: str, path: Path, *, sys_path_dir: Path | None = None):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    added: str | None = None
    if sys_path_dir is not None and str(sys_path_dir) not in sys.path:
        sys.path.insert(0, str(sys_path_dir))
        added = str(sys_path_dir)
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        if added and added in sys.path:
            sys.path.remove(added)


class CrossContractMatrixTests(unittest.TestCase):
    """Run all frozen 17 valid & 22 invalid ICI_0_1 examples across downstream packs and contracts."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.ici01 = _load("ct_ici01", REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1" / "reference_model.py")
        cls.ici011 = _load("ct_ici011", REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1_1" / "reference_model.py")
        cls.liab = _load("ct_liab", REPO_ROOT / "rulepacks" / "LIABILITY_FY2526" / "reference_model.py", sys_path_dir=REPO_ROOT / "rulepacks" / "LIABILITY_FY2526")
        cls.setoff = _load("ct_setoff", REPO_ROOT / "rulepacks" / "SETOFF_FY2526" / "reference_model.py")
        cls.dedvia = _load("ct_dedvia", REPO_ROOT / "rulepacks" / "DEDVIA_FY2526" / "reference_model.py")
        cls.asm = _load("ct_asm", REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "reference_model.py")
        cls.cr = _load("ct_cr", REPO_ROOT / "rulepacks" / "_contracts" / "COMPUTE_RESULT_V1" / "reference_model.py")

    def test_all_17_valid_and_22_invalid_ici01_across_consumers(self) -> None:
        vdir = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1" / "examples" / "valid"
        idir = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1" / "examples" / "invalid"
        valids = sorted(vdir.glob("*.json"))
        invalids = sorted(idir.glob("*.json"))
        self.assertEqual((len(valids), len(invalids)), (17, 22))

        for p in valids:
            doc = json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal)
            # 1. Frozen ICI_0_1 validator accepts
            f_errs = [f for f in self.ici01.validate(doc) if f["severity"] == "ERROR"]
            self.assertEqual(f_errs, [], msg=p.name)

            # 2. Upgrades cleanly to ICI_0_1_1
            up = self.ici011.upgrade_from_0_1(doc)
            self.assertEqual(up["ici_version"], "0.1.1", msg=p.name)

            # 3. LIABILITY accepts (CALCULATED_UNAPPROVED or SCOPE_BLOCKED, never INPUT_REJECTED)
            l_res = self.liab.run(doc)
            self.assertIn(l_res["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"), msg=p.name)

            # 4. SETOFF accepts via real ICI adapter (explicit known M1 mismatches documented in CONTRACT_FINDINGS.md)
            s_res = self.setoff.run({"ici": doc})
            if p.name == "V07_single_new_all_special_buckets.json":
                self.assertEqual(s_res["status"], "INPUT_REJECTED", msg=p.name)
                self.assertEqual(s_res["results"]["error"]["code"], "CG_NORMAL_RATE_UNSUPPORTED")
            elif p.name == "V15_single_ita2025_shape.json":
                self.assertEqual(s_res["status"], "INPUT_REJECTED", msg=p.name)
                self.assertEqual(s_res["results"]["error"]["code"], "ACT_MISMATCH")
            else:
                self.assertIn(s_res["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"), msg=p.name)

            # 5. ASSEMBLER runs full direct-{ici} pipeline -> valid COMPUTE_RESULT_V1
            a_res = self.asm.run({"ici": doc})
            self.assertIn(a_res["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"), msg=p.name)
            ok_cr, cr_errs, _ = self.cr.validate(a_res)
            self.assertTrue(ok_cr, msg=f"{p.name}: {cr_errs}")

            # 6. DEDVIA adapter runs when period is ITA_1961 2025-26 and residency is ROR/RNOR
            if doc["period"]["act"] == "ITA_1961" and doc["period"]["income_fy"] == "2025-26":
                ded_in = self.asm._to_dedvia_ici(doc, {"claims": {}, "context": {"salary_basic_da": "0.00", "employer_type": "OTHER"}}, self.asm.PARAMS)
                d_res = self.dedvia.run(ded_in)
                self.assertIn(d_res["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"), msg=p.name)

        for p in invalids:
            doc = json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal)
            f_errs = [f for f in self.ici01.validate(doc) if f["severity"] == "ERROR"]
            self.assertGreater(len(f_errs), 0, msg=f"{p.name} should fail ICI_0_1")
            # Every downstream consumer rejects invalid ICI_0_1 inputs cleanly
            l_res = self.liab.run(doc)
            self.assertNotEqual(l_res["status"], "CALCULATED_UNAPPROVED", msg=p.name)
            a_res = self.asm.run({"ici": doc})
            self.assertEqual(a_res["status"], "INPUT_REJECTED", msg=p.name)


if __name__ == "__main__":
    unittest.main()
