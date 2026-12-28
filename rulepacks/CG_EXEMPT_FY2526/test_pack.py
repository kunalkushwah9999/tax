"""Tests for CG_EXEMPT_FY2526 (DRAFT_UNAPPROVED)."""
from __future__ import annotations

import ast
import calendar
import copy
import datetime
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


def _add_months(dt: datetime.date, months: int) -> datetime.date:
    tot = dt.month - 1 + months
    yy = dt.year + tot // 12
    mm = tot % 12 + 1
    return datetime.date(yy, mm, min(dt.day, calendar.monthrange(yy, mm)[1]))


def _frac_to_str(val: Fraction, round_half_up: bool = True) -> str:
    scaled = val * 100
    q, rem = divmod(scaled.numerator, scaled.denominator)
    if rem != 0 and round_half_up and rem * 2 >= scaled.denominator:
        q += 1
    return f"{Decimal(q) / Decimal(100):.2f}"


def _frac_round_paise(val: Fraction, round_half_up: bool = True) -> Fraction:
    scaled = val * 100
    q, rem = divmod(scaled.numerator, scaled.denominator)
    if rem != 0 and round_half_up and rem * 2 >= scaled.denominator:
        q += 1
    return Fraction(q, 100)


def _oracle_exempt(doc: dict, params: dict) -> dict:
    cap_54 = Fraction(Decimal(params["L_54_MAX_COST_CAP"]["value"]))
    cap_2h = Fraction(Decimal(params["L_54_TWO_HOUSE_GAIN_CAP"]["value"]))
    cap_54f = Fraction(Decimal(params["L_54F_MAX_COST_CAP"]["value"]))
    cap_54ec = Fraction(Decimal(params["L_54EC_MAX_CAP"]["value"]))
    m_bef = int(params["L_PURCHASE_BEFORE_MONTHS"]["value"])
    m_aft = int(params["L_PURCHASE_AFTER_MONTHS"]["value"])
    m_con = int(params["L_CONSTRUCT_AFTER_MONTHS"]["value"])
    m_ec = int(params["L_54EC_WINDOW_MONTHS"]["value"])

    readings = dict(doc.get("readings") or {})
    rd_c = readings.get("RD-CGX-01", params["RD-CGX-01"]["value"])
    rd_a = readings.get("RD-CGX-02", params["RD-CGX-02"]["value"])

    rem_b = {b: Fraction(Decimal(doc["buckets"].get(b, "0.00"))) for b in rm.ALL_BUCKETS}
    ex_b = {b: Fraction(0) for b in rm.ALL_BUCKETS}

    if rd_a == "HIGHEST_TAX_RATE_BUCKET_FIRST":
        ordered = sorted(doc["claims"], key=lambda c: (rm.RATE_PRIORITY[c["bucket"]], c["section"], c["id"]))
    else:
        ordered = sorted(doc["claims"], key=lambda c: c["id"])

    rem_ec = cap_54ec
    for c in ordered:
        sec = c["section"]
        b = c["bucket"]
        td = datetime.date.fromisoformat(c["transfer_date"])
        mode = c["reinvestment_mode"]
        gain = Fraction(Decimal(c["gain_amount"]))
        inv = Fraction(Decimal(c["invested_amount"]))
        inv_d = datetime.date.fromisoformat(c["investment_date"]) if c.get("investment_date") else None
        cgas = Fraction(Decimal(c.get("cgas_deposited", "0.00")))
        cgas_ok = c.get("cgas_deposited_on_time", True)

        inv_el = Fraction(0)
        if inv > 0 and inv_d is not None:
            ok = False
            if sec in ("54", "54F"):
                if mode == "PURCHASE":
                    ok = _add_months(td, -m_bef) <= inv_d <= _add_months(td, m_aft)
                else:
                    lo = _add_months(td, -m_bef) if rd_c == "ALLOW_PRE_SALE_IF_WITHIN_3Y" else td
                    ok = lo <= inv_d <= _add_months(td, m_con)
            elif sec == "54EC":
                ok = td <= inv_d <= _add_months(td, m_ec)
            elif sec == "54B":
                ok = td <= inv_d <= _add_months(td, m_aft)
            if ok:
                inv_el = inv

        reinv = inv_el + (cgas if cgas_ok else Fraction(0))
        if sec == "54":
            if c.get("claiming_two_houses_option") and gain > cap_2h:
                comp = Fraction(0)
            else:
                comp = min(gain, min(reinv, cap_54))
        elif sec == "54F":
            if c.get("owns_more_than_one_other_house"):
                comp = Fraction(0)
            else:
                nc = Fraction(Decimal(c["net_consideration"]))
                cost_c = min(reinv, cap_54f)
                if cost_c >= nc:
                    comp = gain
                else:
                    comp = min(gain, _frac_round_paise(gain * cost_c / nc))
        elif sec == "54EC":
            comp = min(gain, reinv, rem_ec)
            rem_ec -= comp
        else:
            if not c.get("prior_2yr_agri_use", False):
                comp = Fraction(0)
            else:
                comp = min(gain, reinv)

        grant = min(comp, rem_b[b])
        rem_b[b] -= grant
        ex_b[b] += grant

    ex_tot = sum(ex_b.values(), Fraction(0))
    rem_tot = sum(rem_b.values(), Fraction(0))
    return {
        "exempt_by_bucket": {b: _frac_to_str(ex_b[b]) for b in rm.ALL_BUCKETS},
        "remaining_by_bucket": {b: _frac_to_str(rem_b[b]) for b in rm.ALL_BUCKETS},
        "exempt_total": _frac_to_str(ex_tot),
        "remaining_taxable_total": _frac_to_str(rem_tot),
        "s54ec_cap_remaining": _frac_to_str(rem_ec),
    }


class ScenarioAndOracleTests(unittest.TestCase):
    def test_all_18_hand_derived_scenarios_and_oracle(self) -> None:
        params = rm.load_params()
        data = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["scenarios"]), 18)
        for sc in data["scenarios"]:
            res = rm.run(sc["input"], params=params)
            oracle = _oracle_exempt(sc["input"], params)
            self.assertEqual(res["status"], sc["expected_status"], msg=sc["id"])
            self.assertFalse(any(res["claims"].values()), msg=sc["id"])
            self.assertFalse(res["results"]["tracking_post_filing_lockin"], msg=sc["id"])
            for tk, tv in sc["expected_totals"].items():
                self.assertEqual(res["results"]["totals"][tk], tv, msg=f"{sc['id']}:{tk}")
            if "expected_remaining_buckets" in sc:
                self.assertEqual(res["results"]["remaining_taxable_by_bucket"], sc["expected_remaining_buckets"], msg=sc["id"])
            self.assertEqual(res["results"]["exempt_by_bucket"], oracle["exempt_by_bucket"], msg=sc["id"])
            self.assertEqual(res["results"]["remaining_taxable_by_bucket"], oracle["remaining_by_bucket"], msg=sc["id"])
            self.assertEqual(res["results"]["totals"]["exempt_total"], oracle["exempt_total"], msg=sc["id"])
            self.assertEqual(res["results"]["totals"]["remaining_taxable_total"], oracle["remaining_taxable_total"], msg=sc["id"])
            if Decimal(res["results"]["totals"]["exempt_total"]) > Decimal("0.00"):
                self.assertTrue(any(w["code"] == "POST_FILING_LOCKIN_NOT_TRACKED" for w in res["warnings"]), msg=sc["id"])
            if sc["expect_alternative"]:
                self.assertIsNotNone(res["workings"]["alternative_total"], msg=sc["id"])
                self.assertIn(sc["expected_alt_key"], res["workings"]["alternative_total"], msg=sc["id"])
                self.assertTrue(any(w["code"] == "ORDER_DEPENDENT" for w in res["warnings"]), msg=sc["id"])
            else:
                self.assertIsNone(res["workings"]["alternative_total"], msg=sc["id"])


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
            if inf.name.startswith(("I01", "I02")):
                self.assertEqual(res["scope_blocked"][0]["code"], "UNSUPPORTED_EXEMPTION_SECTION")
            if inf.name.startswith("I12"):
                self.assertEqual(res["scope_blocked"][0]["code"], "NEGATIVE_ZERO")


class PropertyAndOracleTests(unittest.TestCase):
    def test_240_random_cases_fraction_oracle_and_caps(self) -> None:
        rng = random.Random(12345)
        params = rm.load_params()
        elig_map = params["L_SECTION_ELIGIBLE_BUCKETS"]["value"]
        for idx in range(240):
            buckets = {
                "STCG_NORMAL": f"{rng.randint(100000, 5000000)}.00",
                "LTCG_112_INDEXED_OPTION": f"{rng.randint(100000, 150000000)}.00",
                "LTCG_112_NO_INDEX": f"{rng.randint(100000, 150000000)}.00",
                "LTCG_112A": f"{rng.randint(100000, 150000000)}.00",
            }
            claims = []
            for j in range(rng.randint(0, 4)):
                sec = rng.choice(("54", "54F", "54EC", "54B"))
                b = rng.choice(elig_map[sec])
                b_paise = int(Decimal(buckets[b]) * 100)
                g_val = Decimal(rng.randint(100, b_paise)) / Decimal("100")
                td = datetime.date(2025, 4, 1) + datetime.timedelta(days=rng.randint(0, 360))
                if sec in ("54", "54F"):
                    mode = rng.choice(("PURCHASE", "CONSTRUCTION"))
                elif sec == "54EC":
                    mode = "SPECIFIED_BONDS"
                else:
                    mode = "PURCHASE"
                inv = Decimal(rng.randint(0, 120000000))
                inv_d = td + datetime.timedelta(days=rng.randint(-400, 800))
                c_obj = {
                    "id": f"C{idx}_{j}",
                    "section": sec,
                    "bucket": b,
                    "transfer_date": td.isoformat(),
                    "gain_amount": f"{g_val:.2f}",
                    "reinvestment_mode": mode,
                    "invested_amount": f"{inv:.2f}",
                    "investment_date": inv_d.isoformat(),
                }
                if sec != "54EC" and rng.random() < 0.4:  # not money
                    c_obj["cgas_deposited"] = f"{rng.randint(1000, 5000000)}.00"
                    c_obj["cgas_deposited_on_time"] = rng.choice((True, False))
                if sec == "54F":
                    nc = max(g_val + Decimal("10000.00"), g_val * Decimal("2"))
                    c_obj["net_consideration"] = f"{nc:.2f}"
                    c_obj["owns_more_than_one_other_house"] = rng.random() < 0.15  # not money
                if sec == "54B":
                    c_obj["prior_2yr_agri_use"] = rng.random() < 0.85  # not money
                claims.append(c_obj)

            doc = {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "buckets": buckets,
                "claims": claims,
                "readings": {
                    "RD-CGX-01": rng.choice(("STRICT_POST_TRANSFER_ONLY", "ALLOW_PRE_SALE_IF_WITHIN_3Y")),
                    "RD-CGX-02": rng.choice(("HIGHEST_TAX_RATE_BUCKET_FIRST", "SORTED_BY_ID")),
                },
            }
            res = rm.run(doc, params=params)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED", msg=idx)
            oracle = _oracle_exempt(doc, params)
            self.assertEqual(res["results"]["exempt_by_bucket"], oracle["exempt_by_bucket"], msg=idx)
            self.assertEqual(res["results"]["remaining_taxable_by_bucket"], oracle["remaining_by_bucket"], msg=idx)
            self.assertEqual(res["results"]["totals"]["s54ec_cap_remaining"], oracle["s54ec_cap_remaining"], msg=idx)
            for v in res["results"]["remaining_taxable_by_bucket"].values():
                self.assertGreaterEqual(Decimal(v), Decimal("0.00"))
            self.assertLessEqual(
                Decimal("5000000.00") - Decimal(res["results"]["totals"]["s54ec_cap_remaining"]),
                Decimal("5000000.00"),
            )

            # Permutation invariance
            shuf = copy.deepcopy(doc)
            rng.shuffle(shuf["claims"])
            r_sh = rm.run(shuf, params=params)
            self.assertEqual(r_sh["results"]["exempt_by_bucket"], res["results"]["exempt_by_bucket"])
            self.assertEqual(r_sh["results"]["remaining_taxable_by_bucket"], res["results"]["remaining_taxable_by_bucket"])


class HostileAndParameterTests(unittest.TestCase):
    def _base(self) -> dict:
        return {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "buckets": {"LTCG_112_NO_INDEX": "5000000.00"},
            "claims": [
                {
                    "id": "H1",
                    "section": "54",
                    "bucket": "LTCG_112_NO_INDEX",
                    "transfer_date": "2025-07-01",
                    "gain_amount": "5000000.00",
                    "reinvestment_mode": "PURCHASE",
                    "invested_amount": "3000000.00",
                    "investment_date": "2025-09-01",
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
            [],
            {},
            "9" * 10000 + ".00",
            "\u0661.00",
            "-1.00",
            "10000000000000.00",
            100,
        ]
        for bm in bad_money:
            d = self._base()
            d["buckets"]["LTCG_112_NO_INDEX"] = bm
            res = rm.run(d)
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=repr(bm))
            if bm == "-0.00":
                self.assertEqual(res["scope_blocked"][0]["code"], "NEGATIVE_ZERO")

        dup_json = '{"period":"FY2025-26","period":"FY2025-26","act":"ITA_1961","buckets":{},"claims":[]}'
        res_dup = rm.run_json(dup_json)
        self.assertEqual(res_dup["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_dup["scope_blocked"][0]["code"], "DUPLICATE_KEY")

        bad_per = self._base()
        bad_per["period"] = "FY2024-25"
        self.assertEqual(rm.run(bad_per)["scope_blocked"][0]["code"], "PERIOD_MISMATCH")

        bad_act = self._base()
        bad_act["act"] = "ITA_2025"
        self.assertEqual(rm.run(bad_act)["scope_blocked"][0]["code"], "ACT_UNSUPPORTED_FOR_FY2526")

        bad_tp = self._base()
        bad_tp["taxpayer"] = {"type": "HUF"}
        self.assertEqual(rm.run(bad_tp)["scope_blocked"][0]["code"], "NON_INDIVIDUAL_NOT_SUPPORTED")

        bad_td = self._base()
        bad_td["claims"][0]["transfer_date"] = "2026-04-01"
        self.assertEqual(rm.run(bad_td)["scope_blocked"][0]["code"], "TRANSFER_DATE_OUTSIDE_FY")

        dup_cid = self._base()
        dup_cid["claims"].append(copy.deepcopy(dup_cid["claims"][0]))
        self.assertEqual(rm.run(dup_cid)["scope_blocked"][0]["code"], "DUPLICATE_CLAIM_ID")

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
        # 1. Change P_MONEY_ROUNDING -> ROUND_DOWN drops 166666.67 to 166666.66
        p_rnd = rm.load_params()
        p_rnd["P_MONEY_ROUNDING"]["value"] = "ROUND_DOWN"
        doc_54f = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "buckets": {"LTCG_112A": "500000.00"},
            "claims": [
                {"id": "R1", "section": "54F", "bucket": "LTCG_112A", "transfer_date": "2025-09-01", "gain_amount": "500000.00", "net_consideration": "900000.00", "reinvestment_mode": "PURCHASE", "invested_amount": "300000.00", "investment_date": "2025-10-01"}
            ],
        }
        self.assertEqual(rm.run(doc_54f, params=p_rnd)["results"]["totals"]["exempt_total"], "166666.66")

        # 2. Shrink L_54_MAX_COST_CAP -> caps s.54
        p_c54 = rm.load_params()
        p_c54["L_54_MAX_COST_CAP"]["value"] = "1000000.00"
        self.assertEqual(rm.run(self._base(), params=p_c54)["results"]["totals"]["exempt_total"], "1000000.00")

        # 3. Shrink L_54EC_MAX_CAP and L_54EC_WINDOW_MONTHS
        p_ec = rm.load_params()
        p_ec["L_54EC_MAX_CAP"]["value"] = "2000000.00"
        p_ec["L_54EC_WINDOW_MONTHS"]["value"] = 3
        doc_ec = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "buckets": {"LTCG_112_NO_INDEX": "6000000.00"},
            "claims": [
                {"id": "E1", "section": "54EC", "bucket": "LTCG_112_NO_INDEX", "transfer_date": "2025-05-01", "gain_amount": "6000000.00", "reinvestment_mode": "SPECIFIED_BONDS", "invested_amount": "4000000.00", "investment_date": "2025-07-01"}
            ],
        }
        self.assertEqual(rm.run(doc_ec, params=p_ec)["results"]["totals"]["exempt_total"], "2000000.00")

        # 4. Shrink L_PURCHASE_BEFORE_MONTHS -> breaks EX-03 12m pre-sale purchase
        p_pb = rm.load_params()
        p_pb["L_PURCHASE_BEFORE_MONTHS"]["value"] = 6
        doc_pb = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "buckets": {"LTCG_112_NO_INDEX": "3000000.00"},
            "claims": [
                {"id": "PB", "section": "54", "bucket": "LTCG_112_NO_INDEX", "transfer_date": "2025-10-15", "gain_amount": "3000000.00", "reinvestment_mode": "PURCHASE", "invested_amount": "3000000.00", "investment_date": "2024-10-15"}
            ],
        }
        self.assertEqual(rm.run(doc_pb, params=p_pb)["results"]["totals"]["exempt_total"], "0.00")

    def test_ast_no_floats_and_no_network_imports(self) -> None:
        tree = ast.parse((PACK_DIR / "reference_model.py").read_text(encoding="utf-8"))
        forbidden = {"urllib", "http", "socket", "requests", "subprocess", "ftplib"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Forbidden float literal {node.value}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                self.fail("Forbidden call to float()")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], forbidden)
            if isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn(node.module.split(".")[0], forbidden)


class ContractAndAdapterTests(unittest.TestCase):
    def test_adapters_local_doubles(self) -> None:
        local_ri = {
            "period": {"act": "ITA_1961", "income_fy": "2025-26"},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR"},
            "screening": {"capital_gains": True},
        }
        res_blk = rm.run(rm.from_return_input(local_ri))
        self.assertEqual(res_blk["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_blk["scope_blocked"][0]["code"], "EXEMPTION_SCHEDULE_MISSING")

        local_ok = copy.deepcopy(local_ri)
        local_ok["screening"]["capital_gains"] = False
        self.assertEqual(rm.run(rm.from_return_input(local_ok))["status"], "CALCULATED_UNAPPROVED")

        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "buckets": {"LTCG_112_NO_INDEX": "3000000.00"},
                "claims": [
                    {"id": "A1", "section": "54", "bucket": "LTCG_112_NO_INDEX", "transfer_date": "2025-07-01", "gain_amount": "3000000.00", "reinvestment_mode": "PURCHASE", "invested_amount": "2000000.00", "investment_date": "2025-09-01"}
                ],
            }
        )
        frag = rm.to_ici_part(sample_res)
        self.assertEqual(frag["capital_gains"]["special"], [{"bucket": "LTCG_112_NO_INDEX", "amount": "1000000.00"}])

    @unittest.skipUnless(CONTRACTS_AVAILABLE, "_contracts not present outside monorepo checkout")
    def test_ici_0_1_and_return_input_adapters(self) -> None:
        spec = importlib.util.spec_from_file_location("ici_0_1_ref", str(ICI_SPEC_DIR / "reference_model.py"))
        assert spec and spec.loader
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        for rf in sorted(RI_EXAMPLES_DIR.glob("*.json")):
            ri_doc = json.loads(rf.read_text(encoding="utf-8"))
            res = rm.run(rm.from_return_input(ri_doc))
            if ri_doc.get("period", {}).get("act") != "ITA_1961" or ri_doc.get("screening", {}).get("capital_gains"):
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
            else:
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

        ici_single = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V02_single_new_salary_12_lakh.json").read_text(encoding="utf-8"))
        ici_dual = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V10_dual_both_regimes.json").read_text(encoding="utf-8"))
        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "buckets": {"LTCG_112_NO_INDEX": "3000000.00"},
                "claims": [
                    {"id": "A1", "section": "54", "bucket": "LTCG_112_NO_INDEX", "transfer_date": "2025-07-01", "gain_amount": "3000000.00", "reinvestment_mode": "PURCHASE", "invested_amount": "2000000.00", "investment_date": "2025-09-01"}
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
