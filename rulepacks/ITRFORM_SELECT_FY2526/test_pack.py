"""Unit, oracle, property, hostile-input, AST, and adapter tests for ITRFORM_SELECT_FY2526."""

from __future__ import annotations

import ast
import copy
from decimal import Decimal
import json
from pathlib import Path
import random
import sys
import unittest


PACK_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACK_DIR.parent.parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as rm  # noqa: E402


def _independent_oracle_select(doc: dict, hp_limit: int = 2, allow_194n_itr4: bool = True) -> tuple[str, list[str]]:
    """Independent decision-table oracle for ITR-1..ITR-4."""
    ip = doc["income_profile"]
    dq = doc["disqualifiers"]
    ti = Decimal(doc["total_income"])
    agro = Decimal(ip["agricultural_income"])
    ltcg112a = Decimal(ip["ltcg_112a_amount"])
    residency = doc["taxpayer"]["residency"]

    common_simplified_block = (
        residency != "ROR"
        or ti > Decimal("5000000.00")
        or ip["house_property_count"] > hp_limit
        or agro > Decimal("5000.00")
        or ip["has_other_capital_gains"]
        or ltcg112a > Decimal("125000.00")
        or ip["has_lottery_or_horse_race"]
        or ip["has_vda_income"]
        or ip.get("has_special_rate_115bbe", False)
        or dq["is_company_director"]
        or dq["holds_unlisted_equity_shares"]
        or dq["has_foreign_assets"]
        or dq["has_foreign_income"]
        or dq["has_foreign_signing_authority"]
        or dq["has_brought_forward_loss"]
        or dq["has_carry_forward_loss"]
        or dq["has_deferred_esop_tax"]
        or dq.get("has_tax_relief_u_s_90_90A_91", False)
    )

    has_biz = ip["has_business_or_profession"]
    itr1_ok = (not common_simplified_block) and (not has_biz) and (not dq["has_tds_194n"])

    bmode = ip["business_mode"]
    turn = Decimal(ip.get("business_turnover_or_receipts", "0.00"))
    dig = bool(ip.get("cash_receipts_within_5pct", False))
    carriages = int(ip.get("goods_carriages_count", 0))
    presump_ok = False
    if has_biz:
        if bmode == "PRESUMPTIVE_44AD":
            presump_ok = turn <= (Decimal("30000000.00") if dig else Decimal("20000000.00"))
        elif bmode == "PRESUMPTIVE_44ADA":
            presump_ok = turn <= (Decimal("7500000.00") if dig else Decimal("5000000.00"))
        elif bmode == "PRESUMPTIVE_44AE":
            presump_ok = 1 <= carriages <= 10

    itr4_ok = (not common_simplified_block) and presump_ok and (allow_194n_itr4 or not dq["has_tds_194n"])
    itr2_ok = (not has_biz) and (not ip.get("vda_is_business", False)) and (not dq.get("loss_is_business_or_speculative", False))

    eligible: list[str] = []
    if itr1_ok:
        eligible.append("ITR-1")
    if itr4_ok:
        eligible.append("ITR-4")
    if itr2_ok:
        eligible.append("ITR-2")
    eligible.append("ITR-3")
    return eligible[0], eligible


class TestItrFormSelectFY2526(unittest.TestCase):
    """Comprehensive verification suite for ITRFORM_SELECT_FY2526."""

    def test_hand_scenarios_and_independent_oracle(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
        self.assertGreaterEqual(len(scenarios), 24)
        for sc in scenarios:
            res = rm.run(sc["input"])
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED", sc["id"])
            for v in res["claims"].values():
                self.assertIs(v, False)
            out = res["results"]
            exp = sc["expected"]
            self.assertEqual(out["recommended_form"], exp["recommended_form"], sc["id"])
            self.assertEqual(out["eligible_forms"], exp["eligible_forms"], sc["id"])
            self.assertEqual(out["order_dependent"], exp["order_dependent"], sc["id"])
            if "alternative_recommended_form" in exp:
                self.assertEqual(out["alternative_recommended_form"], exp["alternative_recommended_form"], sc["id"])
            if "form_10iea_context_relevant" in exp:
                self.assertEqual(out["form_10iea_context_relevant"], exp["form_10iea_context_relevant"], sc["id"])

            oracle_rec, oracle_elig = _independent_oracle_select(sc["input"])
            self.assertEqual(out["recommended_form"], oracle_rec, sc["id"])
            self.assertEqual(out["eligible_forms"], oracle_elig, sc["id"])

    def test_valid_and_invalid_examples(self) -> None:
        valid_dir = PACK_DIR / "examples" / "valid"
        invalid_dir = PACK_DIR / "examples" / "invalid"
        valid_inputs = sorted(valid_dir.glob("*.input.json"))
        invalid_inputs = sorted(invalid_dir.glob("*.input.json"))
        self.assertEqual(len(valid_inputs), 12)
        self.assertEqual(len(invalid_inputs), 12)

        for ipath in valid_inputs:
            opath = Path(str(ipath).replace(".input.json", ".output.json"))
            raw_in = ipath.read_text(encoding="utf-8")
            exp_out = json.loads(opath.read_text(encoding="utf-8"))
            got = rm.run_json(raw_in)
            self.assertEqual(got, exp_out, ipath.name)

        for ipath in invalid_inputs:
            opath = Path(str(ipath).replace(".input.json", ".output.json"))
            raw_in = ipath.read_text(encoding="utf-8")
            exp_out = json.loads(opath.read_text(encoding="utf-8"))
            got = rm.run_json(raw_in)
            self.assertEqual(got["status"], "SCOPE_BLOCKED", ipath.name)
            self.assertEqual(got["status"], exp_out["status"], ipath.name)
            self.assertEqual(got["reason_codes"], exp_out["reason_codes"], ipath.name)
            self.assertIn("rule_violated", exp_out)

    def test_readings_toggle_and_form10iea_context(self) -> None:
        # RD-ITR-01: 2 house properties
        doc_2hp = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"][6]["input"]
        res_default = rm.run(doc_2hp)
        self.assertEqual(res_default["results"]["recommended_form"], "ITR-1")
        self.assertTrue(res_default["results"]["order_dependent"])
        self.assertEqual(res_default["results"]["alternative_recommended_form"], "ITR-2")

        res_alt = rm.run(doc_2hp, readings={"RD-ITR-01": "ONE_HOUSE_PROPERTY"})
        self.assertEqual(res_alt["results"]["recommended_form"], "ITR-2")
        self.assertTrue(res_alt["results"]["order_dependent"])
        self.assertEqual(res_alt["results"]["alternative_recommended_form"], "ITR-1")

        # RD-ITR-02: s.194N in presumptive 44AD
        doc_194n = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"][27]["input"]
        r_allow = rm.run(doc_194n)
        self.assertEqual(r_allow["results"]["recommended_form"], "ITR-4")
        self.assertTrue(r_allow["results"]["order_dependent"])
        self.assertEqual(r_allow["results"]["alternative_recommended_form"], "ITR-3")

        r_excl = rm.run(doc_194n, readings={"RD-ITR-02": "EXCLUDE_ITR4_FORCE_ITR3"})
        self.assertEqual(r_excl["results"]["recommended_form"], "ITR-3")
        self.assertEqual(r_excl["results"]["alternative_recommended_form"], "ITR-4")

    def test_property_monotonicity_and_exclusivity_300_cases(self) -> None:
        rng = random.Random(12345)
        base_sc = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"][0]["input"]

        dq_keys = [
            "is_company_director", "holds_unlisted_equity_shares", "has_foreign_assets",
            "has_foreign_income", "has_foreign_signing_authority", "has_brought_forward_loss",
            "has_carry_forward_loss", "has_deferred_esop_tax", "has_tds_194n",
            "has_tax_relief_u_s_90_90A_91",
        ]
        bmodes = [
            "NONE", "PRESUMPTIVE_44AD", "PRESUMPTIVE_44ADA", "PRESUMPTIVE_44AE",
            "REGULAR_BOOKS", "FNO_TRADING", "INTRADAY_SPECULATIVE",
            "PARTNER_REMUNERATION_FIRM", "COMMISSION_BROKERAGE_AGENCY",
        ]

        for _ in range(300):
            doc = copy.deepcopy(base_sc)
            doc["regime"] = rng.choice(["NEW", "OLD"])
            doc["taxpayer"]["residency"] = rng.choice(["ROR", "RNOR", "NON_RESIDENT"])
            doc["total_income"] = rng.choice(["0.00", "5000000.00", "5000000.01", "25000000.00"])
            ip = doc["income_profile"]
            ip["house_property_count"] = rng.choice([0, 1, 2, 3])
            has_cg = rng.choice([False, True])
            ip["has_capital_gains"] = has_cg
            if has_cg:
                ip["has_other_capital_gains"] = rng.choice([False, True])
                ip["ltcg_112a_amount"] = rng.choice(["0.00", "125000.00", "125000.01"])
            else:
                ip["has_other_capital_gains"] = False
                ip["ltcg_112a_amount"] = "0.00"
            ip["has_lottery_or_horse_race"] = rng.choice([False, True])
            has_vda = rng.choice([False, True])
            ip["has_vda_income"] = has_vda
            ip["vda_is_business"] = (has_vda and rng.choice([False, True]))
            ip["has_special_rate_115bbe"] = rng.choice([False, True])
            ip["agricultural_income"] = rng.choice(["0.00", "5000.00", "5000.01"])

            bm = rng.choice(bmodes)
            ip["business_mode"] = bm
            ip["has_business_or_profession"] = (bm != "NONE")
            if bm == "NONE":
                ip["business_turnover_or_receipts"] = "0.00"
                ip["goods_carriages_count"] = 0
            elif bm == "PRESUMPTIVE_44AE":
                ip["goods_carriages_count"] = rng.choice([1, 10, 11])
                ip["business_turnover_or_receipts"] = "1000000.00"
            else:
                ip["goods_carriages_count"] = 0
                ip["cash_receipts_within_5pct"] = rng.choice([False, True])
                ip["business_turnover_or_receipts"] = rng.choice(["4900000.00", "5000000.01", "7500000.00", "7500000.01", "20000000.00", "25000000.00", "30000000.01"])

            for dk in dq_keys:
                doc["disqualifiers"][dk] = rng.choice([False, True])
            doc["disqualifiers"]["loss_is_business_or_speculative"] = (
                (doc["disqualifiers"]["has_brought_forward_loss"] or doc["disqualifiers"]["has_carry_forward_loss"])
                and rng.choice([False, True])
            )

            res = rm.run(doc)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
            out = res["results"]
            oracle_rec, oracle_elig = _independent_oracle_select(doc)
            self.assertEqual(out["recommended_form"], oracle_rec)
            self.assertEqual(out["eligible_forms"], oracle_elig)
            self.assertIn("ITR-3", out["eligible_forms"])
            self.assertFalse("ITR-1" in out["eligible_forms"] and "ITR-4" in out["eligible_forms"])

            # Monotonicity invariant: adding a disqualifier never widens eligible_forms
            flipped = copy.deepcopy(doc)
            flipped["disqualifiers"][rng.choice(dq_keys)] = True
            res_f = rm.run(flipped)
            self.assertTrue(set(res_f["results"]["eligible_forms"]).issubset(set(out["eligible_forms"])))

    def test_hostile_inputs_parameter_deletion_and_no_float_ast(self) -> None:
        base = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"][0]["input"]

        # Money trailing newline must fail via fullmatch
        for bad_ti in ("1200000.00\n", " 1200000.00", "01.00", "1,200.00", "-0.00", "10000000000000.00", 1200000, True):
            d = copy.deepcopy(base)
            d["total_income"] = bad_ti
            self.assertEqual(rm.run(d)["status"], "SCOPE_BLOCKED")

        # Bool masquerading as int must fail
        d_hp_bool = copy.deepcopy(base)
        d_hp_bool["income_profile"]["house_property_count"] = True
        self.assertEqual(rm.run(d_hp_bool)["status"], "SCOPE_BLOCKED")

        d_car_bool = copy.deepcopy(base)
        d_car_bool["income_profile"]["has_business_or_profession"] = True
        d_car_bool["income_profile"]["business_mode"] = "PRESUMPTIVE_44AE"
        d_car_bool["income_profile"]["goods_carriages_count"] = False
        self.assertEqual(rm.run(d_car_bool)["status"], "SCOPE_BLOCKED")

        # Non-individual taxpayer fails closed
        for ttype in ("HUF", "FIRM", "LLP", "COMPANY"):
            d_tp = copy.deepcopy(base)
            d_tp["taxpayer"]["taxpayer_type"] = ttype
            res_tp = rm.run(d_tp)
            self.assertEqual(res_tp["status"], "SCOPE_BLOCKED")
            self.assertEqual(res_tp["reason_codes"], ["UNSUPPORTED_TAXPAYER_TYPE"])

        # Unknown key rejected at every nesting level
        for mut_fn in (
            lambda d: d.update({"extra": 1}),
            lambda d: d["taxpayer"].update({"extra": 1}),
            lambda d: d["income_profile"].update({"extra": 1}),
            lambda d: d["disqualifiers"].update({"extra": 1}),
        ):
            d_u = copy.deepcopy(base)
            mut_fn(d_u)
            self.assertEqual(rm.run(d_u)["status"], "SCOPE_BLOCKED")

        # Strict raw JSON checks
        for raw in (
            "",
            '{"a": NaN}',
            '{"a": Infinity}',
            '{"period":"FY2025-26","period":"FY2025-26"}',
            json.dumps({**base, "total_income": "1200000.00"}).replace('"1200000.00"', "1200000.0"),
        ):
            self.assertEqual(rm.run_json(raw)["status"], "SCOPE_BLOCKED")

        # Invalid reading override / value fails closed
        self.assertEqual(rm.run(base, readings={"RD-ITR-99": "X"})["status"], "SCOPE_BLOCKED")
        self.assertEqual(rm.run(base, readings={"RD-ITR-01": "BAD"})["status"], "SCOPE_BLOCKED")

        # Every single parameter deleted must fail closed cleanly
        params_orig = json.loads((PACK_DIR / "params" / "FY2025-26.json").read_text(encoding="utf-8"))
        for pname in list(params_orig["parameters"].keys()):
            mp = copy.deepcopy(params_orig)
            del mp["parameters"][pname]
            res_p = rm.run(base, params=mp)
            self.assertEqual(res_p["status"], "SCOPE_BLOCKED", f"Deletion of {pname} silently succeeded")

        # AST float check across all pack python modules (no bare float literals or float() calls)
        for pyfile in PACK_DIR.glob("*.py"):
            tree = ast.parse(pyfile.read_text(encoding="utf-8"), filename=str(pyfile))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, float):
                    self.fail(f"Bare float literal {node.value} in {pyfile.name}")
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                    self.fail(f"float() call in {pyfile.name}")

    def test_adapters_return_input_and_ici_part(self) -> None:
        ri_path = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1" / "examples" / "valid" / "V02_new_salary_12l.json"
        if ri_path.exists():
            ri_doc = json.loads(ri_path.read_text(encoding="utf-8"))
            # Without total_income context -> fail closed
            blocked = rm.from_return_input(ri_doc)
            self.assertEqual(blocked["status"], "SCOPE_BLOCKED")
            self.assertEqual(blocked["reason_codes"], ["UPSTREAM_TOTAL_INCOME_REQUIRED"])

            ok = rm.from_return_input(ri_doc, context={"total_income": "1200000.00"})
            self.assertEqual(ok["status"], "CALCULATED_UNAPPROVED")
            self.assertEqual(ok["results"]["recommended_form"], "ITR-1")

        ici_frag = rm.to_ici_part({"results": {"recommended_form": "ITR-1", "eligible_forms": ["ITR-1", "ITR-2", "ITR-3"]}})
        self.assertEqual(ici_frag["recommended_form"], "ITR-1")
        for v in ici_frag["claims"].values():
            self.assertIs(v, False)


if __name__ == "__main__":
    unittest.main()
