"""Read-only contract integration tests for DEDVIA_FY2526 against frozen ICI_0_1 and RETURN_INPUT_V1.

Loads sibling contract modules and examples by file path only (no sys.path edits, no runtime coupling).
When running from an unpacked standalone pack zip where rulepacks/_contracts/ is absent, the tests skip cleanly.
"""
import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CONTRACTS_DIR = os.path.join(ROOT, "rulepacks", "_contracts")
ICI_DIR = os.path.join(CONTRACTS_DIR, "ICI_0_1")
RET_DIR = os.path.join(CONTRACTS_DIR, "RETURN_INPUT_V1")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestContractIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(os.path.join(ICI_DIR, "reference_model.py")):
            raise unittest.SkipTest("sibling contracts folder rulepacks/_contracts/ICI_0_1 not present")
        cls.ded = _load("dedvia_ref_for_contract", os.path.join(HERE, "reference_model.py"))
        cls.ici = _load("ici_0_1_ref_readonly", os.path.join(ICI_DIR, "reference_model.py"))
        cls.pack = cls.ded.load_pack(os.path.join(HERE, "pack.json"))
        cls.eng = cls.ded.Engine(cls.pack)

    def _assert_ici_clean(self, doc, label):
        findings = self.ici.validate(doc)
        errors = [f for f in findings if f["severity"] == "ERROR"]
        self.assertEqual(errors, [], "%s ICI errors: %s" % (label, errors))

    def test_real_ici_0_1_valid_examples_roundtrip(self):
        names = [
            "V03_single_old_senior_80ttb.json",
            "V07_single_new_all_special_buckets.json",
            "V10_dual_both_regimes.json",
            "V13_single_old_chapter_via_equals_sections.json",
        ]
        for name in names:
            path = os.path.join(ICI_DIR, "examples", "valid", name)
            with open(path, encoding="utf-8") as fh:
                ici_doc = json.load(fh)
            adapted = self.ded.from_return_input(ici_doc, self.pack)
            env = self.eng.run(adapted)
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED", "%s -> %s" % (name, env["scope_blocked"]))
            updated = self.ded.to_ici_part(env, template_ici=ici_doc, pack=self.pack)
            self._assert_ici_clean(updated, name)

    def test_real_ici_0_1_invalid_examples_fail_safely(self):
        cases = [
            ("I04_negative_salary.json", "SET_OFF_REQUIRED", "INPUT_MONEY_NEGATIVE"),
            ("I10_bucket_in_wrong_head.json", "ICI_UNKNOWN_CAPITAL_GAIN_BUCKET", "ICI_UNKNOWN_SPECIAL_RATE_ITEM"),
            ("I20_negative_special_amount.json", "INPUT_MONEY_NEGATIVE", "INPUT_MONEY_NEGATIVE"),
        ]
        for name, code_a, code_b in cases:
            path = os.path.join(ICI_DIR, "examples", "invalid", name)
            with open(path, encoding="utf-8") as fh:
                ici_doc = json.load(fh)
            self.assertTrue(any(f["severity"] == "ERROR" for f in self.ici.validate(ici_doc)), name)
            adapted = self.ded.from_return_input(ici_doc, self.pack)
            env = self.eng.run(adapted)
            self.assertEqual(env["status"], "SCOPE_BLOCKED", name)
            codes = {b["code"] for b in env["scope_blocked"]}
            self.assertTrue(code_a in codes or code_b in codes, "%s got %s" % (name, codes))

    def test_real_return_input_v1_valid_examples_v04_v10(self):
        for name, expected_age, expected_sum_caps, expected_allowed in (
            ("V04_old_senior_boundary.json", "SENIOR", "0.00", "0.00"),
            ("V10_dedvia_structured_claims.json", "BELOW_60", "225000.00", "0.00"),
        ):
            path = os.path.join(RET_DIR, "examples", "valid", name)
            with open(path, encoding="utf-8") as fh:
                ret_doc = json.load(fh)
            adapted = self.ded.from_return_input(ret_doc, self.pack)
            self.assertEqual(adapted["taxpayer"]["age_category"], expected_age, name)
            env = self.eng.run(adapted)
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED", "%s -> %s" % (name, env["scope_blocked"]))
            reg_res = (env["results"]["by_regime"]["OLD"] if "OLD" in env["results"]["by_regime"]
                       else next(iter(env["results"]["by_regime"].values())))
            self.assertEqual(reg_res["sum_after_section_caps"], expected_sum_caps, name)
            self.assertEqual(reg_res["chapter_via_allowed"], expected_allowed, name)
            ici_doc = self.ded.to_ici_part(env, template_ici=ret_doc, pack=self.pack)
            self._assert_ici_clean(ici_doc, name)
            if name == "V10_dedvia_structured_claims.json":
                ret_with_sal = json.loads(json.dumps(ret_doc))
                ret_with_sal["salary_by_employer"][0]["gross_salary_before_standard_deduction"] = "1200000.00"
                env2 = self.eng.run(self.ded.from_return_input(ret_with_sal, self.pack))
                self.assertEqual(env2["results"]["chapter_via_allowed"], "225000.00")
                self._assert_ici_clean(self.ded.to_ici_part(env2, template_ici=ret_with_sal, pack=self.pack),
                                       name + "+salary")


if __name__ == "__main__":
    unittest.main(verbosity=1)
