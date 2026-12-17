"""Tests for VDA_FY2526 (DRAFT_UNAPPROVED)."""
from __future__ import annotations

import ast
import copy
from decimal import Decimal
from fractions import Fraction
import importlib.util
import json
from pathlib import Path
import random
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as rm  # noqa: E402

REPO_ROOT = PACK_DIR.parent.parent
ICI_SPEC_DIR = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1"
RI_EXAMPLES_DIR = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1" / "examples" / "valid"
CONTRACTS_AVAILABLE = (ICI_SPEC_DIR / "reference_model.py").is_file() and RI_EXAMPLES_DIR.is_dir()


def _frac_to_str(val: Fraction, round_half_up: bool = True) -> str:
    # Exact scaling to paise
    scaled = val * 100
    num = scaled.numerator
    den = scaled.denominator
    q, rem = divmod(num, den)
    if rem != 0 and round_half_up and rem * 2 >= den:
        q += 1
    return f"{Decimal(q) / Decimal(100):.2f}"


def _oracle_vda(doc: dict, params: dict) -> dict:
    rate = Fraction(Decimal(str(params["L_VDA_RATE_115BBH"]["value"])))
    allow_other = bool(params["L_VDA_ALLOW_OTHER_DEDUCTIONS"]["value"])
    allow_setoff = bool(params["L_VDA_ALLOW_LOSS_SETOFF"]["value"])
    allow_cf = bool(params["L_VDA_ALLOW_LOSS_CARRY_FORWARD"]["value"])

    taxable = Fraction(0)
    ignored = Fraction(0)
    disallowed_exp = Fraction(0)
    tds = Fraction(Decimal(doc.get("unattributed_tds_194s", "0.00")))

    for r in doc["transfers"]:
        cons = Fraction(Decimal(r["full_value_of_consideration"]))
        cost = Fraction(Decimal(r["cost_of_acquisition"]))
        ext = Fraction(Decimal(r.get("transfer_expenses", "0.00"))) + Fraction(Decimal(r.get("mining_or_infra_expenses", "0.00")))
        if allow_other:
            margin = cons - cost - ext
        else:
            margin = cons - cost
            disallowed_exp += ext
        if margin > 0:
            taxable += margin
        elif margin < 0:
            ignored += -margin
        tds += Fraction(Decimal(r.get("tds_194s", "0.00")))

    if allow_setoff and ignored > 0:
        final_taxable = max(Fraction(0), taxable - ignored)
        cf = max(Fraction(0), ignored - taxable) if allow_cf else Fraction(0)
    else:
        final_taxable = taxable
        cf = ignored if allow_cf else Fraction(0)

    return {
        "taxable_vda_115bbh": _frac_to_str(final_taxable),
        "disallowed_vda_loss_total": _frac_to_str(ignored),
        "disallowed_expenses_total": _frac_to_str(disallowed_exp),
        "tds_194s_total": _frac_to_str(tds),
        "indicative_tax": _frac_to_str(final_taxable * rate),
        "cf": _frac_to_str(cf),
    }


class ScenarioAndOracleTests(unittest.TestCase):
    def test_all_18_hand_derived_scenarios_and_oracle(self) -> None:
        params = rm.load_params()
        data = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["scenarios"]), 18)
        for sc in data["scenarios"]:
            res = rm.run(sc["input"], params=params)
            oracle = _oracle_vda(sc["input"], params)
            self.assertEqual(res["status"], sc["expected_status"], msg=sc["id"])
            self.assertFalse(any(res["claims"].values()), msg=sc["id"])
            self.assertIsNone(res["workings"]["alternative_total"], msg=sc["id"])
            for k, v in sc["expected_totals"].items():
                self.assertEqual(str(res["results"]["totals"][k]), v, msg=f"{sc['id']}:{k}")
            self.assertEqual(res["results"]["totals"]["taxable_vda_115bbh"], oracle["taxable_vda_115bbh"], msg=sc["id"])
            self.assertEqual(res["results"]["totals"]["disallowed_vda_loss_total"], oracle["disallowed_vda_loss_total"], msg=sc["id"])
            self.assertEqual(res["results"]["totals"]["disallowed_expenses_total"], oracle["disallowed_expenses_total"], msg=sc["id"])
            self.assertEqual(res["results"]["totals"]["tds_194s_total"], oracle["tds_194s_total"], msg=sc["id"])
            self.assertEqual(
                res["results"]["reference_info"]["indicative_base_tax_before_surcharge_cess"],
                oracle["indicative_tax"],
                msg=sc["id"],
            )
            if "expected_indicative_tax" in sc:
                self.assertEqual(
                    res["results"]["reference_info"]["indicative_base_tax_before_surcharge_cess"],
                    sc["expected_indicative_tax"],
                    msg=sc["id"],
                )
            if sc["id"] in ("VD-05", "VD-06"):
                self.assertTrue(any(w["code"] == "VDA_EXPENSES_DISALLOWED_115BBH" for w in res["warnings"]))
            if sc["id"] == "VD-03":
                self.assertTrue(any(w["code"] == "VDA_LOSS_NON_DEDUCTIBLE_NO_CF" for w in res["warnings"]))
                self.assertEqual(res["results"]["carry_forward_out"], {})


class ExampleFilesTests(unittest.TestCase):
    def test_12_valid_and_12_invalid_examples(self) -> None:
        valid_files = sorted((PACK_DIR / "examples" / "valid").glob("*.json"))
        invalid_files = sorted((PACK_DIR / "examples" / "invalid").glob("*.json"))
        self.assertGreaterEqual(len(valid_files), 12)
        self.assertGreaterEqual(len(invalid_files), 12)
        for vf in valid_files:
            res = rm.run_json(vf.read_bytes())
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED", msg=vf.name)
            self.assertEqual(res["scope_blocked"], [], msg=vf.name)
        for inf in invalid_files:
            res = rm.run_json(inf.read_bytes())
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=inf.name)
            self.assertIsNone(res["results"], msg=inf.name)
            if inf.name.startswith("I11"):
                self.assertEqual(res["scope_blocked"][0]["code"], "NEGATIVE_ZERO")
            if inf.name.startswith("I01"):
                self.assertEqual(res["scope_blocked"][0]["code"], "FOREIGN_CURRENCY_NOT_MODELLED")
            if inf.name.startswith(("I02", "I03", "I04")):
                self.assertEqual(res["scope_blocked"][0]["code"], "VDA_NON_TRANSFER_NOT_MODELLED")


class PropertyAndOracleTests(unittest.TestCase):
    def test_240_random_cases_fraction_oracle_permutation_and_non_netting(self) -> None:
        rng = random.Random(12345)
        params = rm.load_params()
        syms = ("BTC", "ETH", "SOL", "NFT01", "XRP")
        for idx in range(240):
            rows = []
            for j in range(rng.randint(0, 10)):
                cons_p = rng.randint(0, 50000000)
                cost_p = rng.randint(0, 50000000)
                tds_p = rng.randint(0, cons_p // 50 + 1) if cons_p > 0 else 0
                if tds_p > cons_p:
                    tds_p = cons_p
                rows.append(
                    {
                        "id": f"R{idx}_{j}",
                        "transfer_date": f"2025-{rng.randint(4, 12):02d}-{rng.randint(1, 28):02d}",
                        "asset_symbol": rng.choice(syms),
                        "currency": "INR",
                        "tx_type": rng.choice(("TRADE", "SWAP", "P2P", "SPEND", "NFT_SALE")),
                        "full_value_of_consideration": f"{Decimal(cons_p) / 100:.2f}",
                        "cost_of_acquisition": f"{Decimal(cost_p) / 100:.2f}",
                        "transfer_expenses": f"{Decimal(rng.randint(0, 500000)) / 100:.2f}",
                        "mining_or_infra_expenses": f"{Decimal(rng.randint(0, 500000)) / 100:.2f}",
                        "tds_194s": f"{Decimal(tds_p) / 100:.2f}",
                    }
                )
            doc = {"period": "FY2025-26", "act": "ITA_1961", "transfers": rows}
            res = rm.run(doc, params=params)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED", msg=idx)
            oracle = _oracle_vda(doc, params)
            self.assertEqual(res["results"]["totals"]["taxable_vda_115bbh"], oracle["taxable_vda_115bbh"], msg=idx)
            self.assertEqual(res["results"]["totals"]["disallowed_vda_loss_total"], oracle["disallowed_vda_loss_total"], msg=idx)
            self.assertEqual(res["results"]["totals"]["disallowed_expenses_total"], oracle["disallowed_expenses_total"], msg=idx)
            self.assertEqual(res["results"]["totals"]["tds_194s_total"], oracle["tds_194s_total"], msg=idx)
            self.assertEqual(
                res["results"]["reference_info"]["indicative_base_tax_before_surcharge_cess"],
                oracle["indicative_tax"],
                msg=idx,
            )

            # Permutation invariance
            shuffled = copy.deepcopy(doc)
            rng.shuffle(shuffled["transfers"])
            res_shuf = rm.run(shuffled, params=params)
            self.assertEqual(res_shuf["results"]["totals"], res["results"]["totals"])

            # Appending a pure loss row never decreases taxable_vda_115bbh (non-netting)
            with_loss = copy.deepcopy(doc)
            with_loss["transfers"].append(
                {
                    "id": "PURE_LOSS_ADDED",
                    "transfer_date": "2026-01-01",
                    "asset_symbol": "BTC",
                    "currency": "INR",
                    "full_value_of_consideration": "100.00",
                    "cost_of_acquisition": "99999.00",
                }
            )
            res_loss = rm.run(with_loss, params=params)
            self.assertEqual(res_loss["results"]["totals"]["taxable_vda_115bbh"], res["results"]["totals"]["taxable_vda_115bbh"])


class HostileAndParameterTests(unittest.TestCase):
    def _base(self) -> dict:
        return {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "transfers": [
                {
                    "id": "H1",
                    "transfer_date": "2025-07-15",
                    "asset_symbol": "BTC",
                    "currency": "INR",
                    "full_value_of_consideration": "200.05",
                    "cost_of_acquisition": "100.00",
                    "transfer_expenses": "10.00",
                    "tds_194s": "2.00",
                }
            ],
        }

    def test_hostile_inputs_blocked(self) -> None:
        bad_money = [
            "1.00\n",
            " 1.00",
            "1,000.00",
            "1e3",
            "01.00",
            "1.0",
            "1.000",
            "-0.00",
            "+5.00",
            "NaN",
            "Infinity",
            "",
            None,
            True,
            False,
            [],
            {},
            "9" * 10000 + ".00",
            "\u0661.00",
            "\uff11.00",
            "-1.00",
            "10000000000000.00",
            55,
        ]
        for bm in bad_money:
            d = self._base()
            d["transfers"][0]["full_value_of_consideration"] = bm
            res = rm.run(d)
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=repr(bm))
            if bm == "-0.00":
                self.assertEqual(res["scope_blocked"][0]["code"], "NEGATIVE_ZERO")

        dup_json = '{"period":"FY2025-26","period":"FY2025-26","act":"ITA_1961","transfers":[]}'
        res_dup = rm.run_json(dup_json)
        self.assertEqual(res_dup["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_dup["scope_blocked"][0]["code"], "DUPLICATE_KEY")

        cyc = self._base()
        bad_cyc: list = []
        bad_cyc.append(bad_cyc)
        cyc["transfers"] = bad_cyc
        self.assertEqual(rm.run(cyc)["status"], "SCOPE_BLOCKED")

        bad_per = self._base()
        bad_per["period"] = "FY2024-25"
        res_per = rm.run(bad_per)
        self.assertEqual(res_per["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_per["scope_blocked"][0]["code"], "PERIOD_MISMATCH")

    def test_deleting_any_param_fails_closed(self) -> None:
        base_params = rm.load_params()
        doc = self._base()
        for key in list(base_params.keys()):
            mut = copy.deepcopy(base_params)
            del mut[key]
            res = rm.run(doc, params=mut)
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=key)
            self.assertEqual(res["scope_blocked"][0]["code"], "MISSING_PARAMETER", msg=key)

    def test_custom_params_strictly_honored(self) -> None:
        # Custom rate + ROUND_DOWN changes indicative tax from 30.02 (HALF_UP) to 30.01
        p_rnd = rm.load_params()
        p_rnd["P_MONEY_ROUNDING"]["value"] = "ROUND_DOWN"
        r_rnd = rm.run(self._base(), params=p_rnd)
        self.assertEqual(r_rnd["results"]["reference_info"]["indicative_base_tax_before_surcharge_cess"], "30.01")

        # Allowing other deductions via custom params changes taxable gain from 100.05 to 90.05
        p_ded = rm.load_params()
        p_ded["L_VDA_ALLOW_OTHER_DEDUCTIONS"]["value"] = True
        self.assertEqual(rm.run(self._base(), params=p_ded)["results"]["totals"]["taxable_vda_115bbh"], "90.05")

        # Allowing set-off and CF via custom params alters VDA gain and carry_forward_out
        p_so = rm.load_params()
        p_so["L_VDA_ALLOW_LOSS_SETOFF"]["value"] = True
        p_so["L_VDA_ALLOW_LOSS_CARRY_FORWARD"]["value"] = True
        doc_so = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "transfers": [
                {"id": "G", "transfer_date": "2025-07-01", "asset_symbol": "BTC", "currency": "INR", "full_value_of_consideration": "100.00", "cost_of_acquisition": "50.00"},
                {"id": "L", "transfer_date": "2025-07-02", "asset_symbol": "ETH", "currency": "INR", "full_value_of_consideration": "20.00", "cost_of_acquisition": "90.00"},
            ],
        }
        r_so = rm.run(doc_so, params=p_so)
        self.assertEqual(r_so["results"]["totals"]["taxable_vda_115bbh"], "0.00")
        self.assertEqual(r_so["results"]["carry_forward_out"], {"VDA_LOSS": "20.00"})

    def test_ast_no_floats_and_no_network_imports(self) -> None:
        tree = ast.parse((PACK_DIR / "reference_model.py").read_text(encoding="utf-8"))
        forbidden_imports = {"urllib", "http", "socket", "requests", "subprocess", "ftplib"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Forbidden float literal {node.value}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                self.fail("Forbidden call to float()")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], forbidden_imports)
            if isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn(node.module.split(".")[0], forbidden_imports)


class ContractAndAdapterTests(unittest.TestCase):
    def test_adapters_local_doubles(self) -> None:
        local_ri = {
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR"},
            "screening": {"vda_income": True},
        }
        res_blk = rm.run(rm.from_return_input(local_ri))
        self.assertEqual(res_blk["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_blk["scope_blocked"][0]["code"], "VDA_LEDGER_MISSING")

        local_ri_no = copy.deepcopy(local_ri)
        local_ri_no["screening"]["vda_income"] = False
        self.assertEqual(rm.run(rm.from_return_input(local_ri_no))["status"], "CALCULATED_UNAPPROVED")

        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "transfers": [
                    {
                        "id": "A1",
                        "transfer_date": "2025-07-01",
                        "asset_symbol": "BTC",
                        "currency": "INR",
                        "full_value_of_consideration": "150000.00",
                        "cost_of_acquisition": "100000.00",
                        "tds_194s": "1500.00",
                    }
                ],
            }
        )
        frag = rm.to_ici_part(sample_res)
        self.assertEqual(frag["capital_gains"]["special"], [{"bucket": "VDA_115BBH", "amount": "50000.00"}])
        self.assertEqual(frag["credits"]["tds"], "1500.00")

    @unittest.skipUnless(CONTRACTS_AVAILABLE, "_contracts not present outside monorepo checkout")
    def test_ici_0_1_and_return_input_adapters(self) -> None:
        spec = importlib.util.spec_from_file_location("ici_0_1_ref", str(ICI_SPEC_DIR / "reference_model.py"))
        assert spec and spec.loader
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        for rf in sorted(RI_EXAMPLES_DIR.glob("*.json")):
            ri_doc = json.loads(rf.read_text(encoding="utf-8"))
            res = rm.run(rm.from_return_input(ri_doc))
            if ri_doc.get("period", {}).get("act") != "ITA_1961":
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
            elif ri_doc.get("screening", {}).get("vda_income"):
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
                self.assertEqual(res["scope_blocked"][0]["code"], "VDA_LEDGER_MISSING")
            else:
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

        ici_single = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V02_single_new_salary_12_lakh.json").read_text(encoding="utf-8"))
        ici_dual = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V10_dual_both_regimes.json").read_text(encoding="utf-8"))
        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "transfers": [
                    {
                        "id": "A1",
                        "transfer_date": "2025-07-01",
                        "asset_symbol": "BTC",
                        "currency": "INR",
                        "full_value_of_consideration": "150000.00",
                        "cost_of_acquisition": "100000.00",
                        "tds_194s": "1500.00",
                    }
                ],
            }
        )
        for tpl in (ici_single, ici_dual):
            patched = rm.to_ici_part(sample_res, tpl)
            findings = ici_mod.validate(patched)
            errors = [f for f in findings if f.get("severity") == "ERROR"]
            self.assertEqual(errors, [], msg=findings)
            self.assertTrue(ici_mod.compute(patched)["results"]["valid"])


if __name__ == "__main__":
    unittest.main()
