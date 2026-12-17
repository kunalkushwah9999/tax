"""Tests for ESOP_RSU_FY2526 (DRAFT_UNAPPROVED)."""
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


def _frac_to_str(val: Fraction, round_half_up: bool = True) -> str:
    sign = -1 if val < 0 else 1
    aval = -val if val < 0 else val
    scaled = aval * 100
    num = scaled.numerator
    den = scaled.denominator
    q, rem = divmod(num, den)
    if rem != 0 and round_half_up and rem * 2 >= den:
        q += 1
    res = Decimal(q * sign) / Decimal(100)
    return f"-{-res:.2f}" if res < 0 else f"{res:.2f}"


def _frac_round_paise(val: Fraction) -> Fraction:
    sign = -1 if val < 0 else 1
    aval = -val if val < 0 else val
    scaled = aval * 100
    q, rem = divmod(scaled.numerator, scaled.denominator)
    if rem * 2 >= scaled.denominator:
        q += 1
    return Fraction(sign * q, 100)


def _oracle_esop(doc: dict, params: dict) -> dict:
    m_listed = int(params["L_HOLDING_MONTHS_LISTED_INDIA"]["value"])
    m_unlisted = int(params["L_HOLDING_MONTHS_UNLISTED_OR_FOREIGN"]["value"])
    cap_112a = Fraction(Decimal(params["L_112A_EXEMPT_THRESHOLD"]["value"]))
    allow_setoff = bool(params["L_ALLOW_INTRA_LOSS_SETOFF"]["value"])
    apply_112a = doc.get("apply_112a_exemption", True)
    fy_s = datetime.date.fromisoformat(params["P_FY_START"]["value"])
    fy_e = datetime.date.fromisoformat(params["P_FY_END"]["value"])

    readings = dict(doc.get("readings") or {})
    rd_hold = readings.get("RD-ESOP-01", params["RD-ESOP-01"]["value"])
    rd_uw = readings.get("RD-ESOP-02", params["RD-ESOP-02"]["value"])

    allot_map = {}
    perq_total = Fraction(0)
    for a in doc["allotments"]:
        ex_d = datetime.date.fromisoformat(a["exercise_date"])
        sh = Fraction(Decimal(a["shares"]))
        strike = Fraction(Decimal(a["exercise_price_per_share_inr"]))
        fmv = Fraction(Decimal(a["fmv_at_exercise_per_share_inr"]))
        if fy_s <= ex_d <= fy_e and fmv > strike:
            perq_total += _frac_round_paise((fmv - strike) * sh)
        allot_map[a["id"]] = (a, ex_d, strike, fmv)

    buckets = {b: Fraction(0) for b in rm.ALL_CG_BUCKETS}
    for s in doc["sales"]:
        a, ex_d, strike, fmv = allot_map[s["allotment_id"]]
        sd = datetime.date.fromisoformat(s["sale_date"])
        m_req = m_listed if a["share_type"] == "LISTED_INDIA" else m_unlisted
        if rd_hold == "CALENDAR_MONTHS":
            yy = ex_d.year + (ex_d.month - 1 + m_req) // 12
            mm = (ex_d.month - 1 + m_req) % 12 + 1
            cutoff = datetime.date(yy, mm, min(ex_d.day, calendar.monthrange(yy, mm)[1]))
            is_long = sd > cutoff
        else:
            d_req = 365 if m_req == 12 else 730
            is_long = (sd - ex_d).days > d_req
        stt = s.get("stt_paid", a["share_type"] == "LISTED_INDIA")
        if a["share_type"] == "LISTED_INDIA" and stt:
            b = "LTCG_112A" if is_long else "STCG_111A"
        else:
            b = "LTCG_112_NO_INDEX" if is_long else "STCG_NORMAL"
        cost_u = max(fmv, strike) if rd_uw == "HIGHER_OF_FMV_AND_PRICE_PAID" else fmv
        q = Fraction(Decimal(s["shares_sold"]))
        p = Fraction(Decimal(s["sale_price_per_share_inr"]))
        exp = Fraction(Decimal(s.get("sell_expenses_inr", "0.00")))
        g = _frac_round_paise(p * q - cost_u * q - exp)
        buckets[b] += g

    net = {b: (buckets[b] if buckets[b] > 0 else Fraction(0)) for b in rm.ALL_CG_BUCKETS}
    stcl = sum((-buckets[b] for b in rm.STCG_ORDER if buckets[b] < 0), Fraction(0))
    ltcl = sum((-buckets[b] for b in rm.LTCG_ORDER if buckets[b] < 0), Fraction(0))
    if allow_setoff:
        for b in rm.STCG_ORDER:
            u = min(stcl, net[b])
            net[b] -= u
            stcl -= u
        for b in rm.LTCG_ORDER:
            u = min(ltcl, net[b])
            net[b] -= u
            ltcl -= u
        for b in rm.LTCG_ORDER:
            u = min(stcl, net[b])
            net[b] -= u
            stcl -= u
    if apply_112a and net["LTCG_112A"] > 0:
        net["LTCG_112A"] -= min(net["LTCG_112A"], cap_112a)

    return {
        "perquisite_taxable": _frac_to_str(perq_total),
        "buckets": {b: _frac_to_str(net[b]) for b in rm.ALL_CG_BUCKETS},
        "loss_remaining": {"STCL": _frac_to_str(stcl), "LTCL": _frac_to_str(ltcl)},
    }


class ScenarioAndOracleTests(unittest.TestCase):
    def test_all_18_hand_derived_scenarios_and_oracle(self) -> None:
        params = rm.load_params()
        data = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["scenarios"]), 18)
        for sc in data["scenarios"]:
            res = rm.run(sc["input"], params=params)
            oracle = _oracle_esop(sc["input"], params)
            self.assertEqual(res["status"], sc["expected_status"], msg=sc["id"])
            self.assertFalse(any(res["claims"].values()), msg=sc["id"])
            self.assertEqual(res["results"]["perquisite_taxable"], sc["expected_perquisite"], msg=sc["id"])
            self.assertEqual(res["results"]["perquisite_taxable"], oracle["perquisite_taxable"], msg=sc["id"])
            self.assertEqual(res["results"]["capital_gains"]["buckets"], sc["expected_buckets"], msg=sc["id"])
            self.assertEqual(res["results"]["capital_gains"]["buckets"], oracle["buckets"], msg=sc["id"])
            if "expected_loss_remaining" in sc:
                self.assertEqual(res["results"]["capital_gains"]["loss_remaining"], sc["expected_loss_remaining"], msg=sc["id"])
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
            if inf.name.startswith("I01"):
                self.assertEqual(res["scope_blocked"][0]["code"], "STARTUP_DEFERRAL_NOT_MODELLED")
            if inf.name.startswith("I02"):
                self.assertEqual(res["scope_blocked"][0]["code"], "FMV_REQUIRED_USER_SUPPLIED")
            if inf.name.startswith("I12"):
                self.assertEqual(res["scope_blocked"][0]["code"], "NEGATIVE_ZERO")


class PropertyAndOracleTests(unittest.TestCase):
    def test_240_random_cases_fraction_oracle_and_permutation(self) -> None:
        rng = random.Random(12345)
        params = rm.load_params()
        ex_dates = ("2022-05-01", "2023-07-15", "2024-06-01", "2025-05-01", "2025-09-10")
        for idx in range(240):
            allots = []
            sales = []
            for j in range(rng.randint(1, 5)):
                aid = f"A{idx}_{j}"
                st = rng.choice(rm.SHARE_TYPES)
                ex_s = rng.choice(ex_dates)
                sh_q = Decimal(rng.randint(100, 100000)) / Decimal("100")
                strike = Decimal(rng.randint(0, 50000)) / Decimal("100")
                fmv = Decimal(rng.randint(100, 100000)) / Decimal("100")
                allots.append(
                    {
                        "id": aid,
                        "award_type": rng.choice(rm.AWARD_TYPES),
                        "share_type": st,
                        "exercise_date": ex_s,
                        "shares": f"{sh_q}",
                        "exercise_price_per_share_inr": f"{strike:.2f}",
                        "fmv_at_exercise_per_share_inr": f"{fmv:.2f}",
                        "valuation_source_note": "MB / Exchange SBI TTBR",
                    }
                )
                if rng.random() < 0.7:  # not money
                    sold_q = sh_q if rng.random() < 0.5 else (sh_q * Decimal("0.50")).quantize(Decimal("0.0001"))  # not money
                    s_ex = max(datetime.date.fromisoformat(ex_s), datetime.date(2025, 4, 1))
                    s_date = datetime.date(2025, 4, 1) + datetime.timedelta(days=rng.randint((s_ex - datetime.date(2025, 4, 1)).days, 364))
                    sp = Decimal(rng.randint(100, 150000)) / Decimal("100")
                    sales.append(
                        {
                            "id": f"S{idx}_{j}",
                            "allotment_id": aid,
                            "sale_date": s_date.isoformat(),
                            "shares_sold": f"{sold_q}",
                            "sale_price_per_share_inr": f"{sp:.2f}",
                            "sell_expenses_inr": f"{Decimal(rng.randint(0, 5000)) / Decimal('100'):.2f}",
                            "stt_paid": rng.choice((True, False)),
                        }
                    )
            doc = {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "apply_112a_exemption": rng.choice((True, False)),
                "allotments": allots,
                "sales": sales,
                "readings": {
                    "RD-ESOP-01": rng.choice(("CALENDAR_MONTHS", "EXACT_DAYS_365_730")),
                    "RD-ESOP-02": rng.choice(("FMV_ONLY_S49_2AA", "HIGHER_OF_FMV_AND_PRICE_PAID")),
                },
            }
            res = rm.run(doc, params=params)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED", msg=idx)
            oracle = _oracle_esop(doc, params)
            self.assertEqual(res["results"]["perquisite_taxable"], oracle["perquisite_taxable"], msg=idx)
            self.assertEqual(res["results"]["capital_gains"]["buckets"], oracle["buckets"], msg=idx)
            self.assertEqual(res["results"]["capital_gains"]["loss_remaining"], oracle["loss_remaining"], msg=idx)

            shuffled = copy.deepcopy(doc)
            rng.shuffle(shuffled["allotments"])
            rng.shuffle(shuffled["sales"])
            r_sh = rm.run(shuffled, params=params)
            self.assertEqual(r_sh["results"]["perquisite_taxable"], res["results"]["perquisite_taxable"])
            self.assertEqual(r_sh["results"]["capital_gains"], res["results"]["capital_gains"])


class HostileAndParameterTests(unittest.TestCase):
    def _base(self) -> dict:
        return {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "allotments": [
                {
                    "id": "H1",
                    "award_type": "RSU",
                    "share_type": "LISTED_INDIA",
                    "exercise_date": "2023-06-01",
                    "shares": "1.005",
                    "exercise_price_per_share_inr": "0.00",
                    "fmv_at_exercise_per_share_inr": "100.00",
                },
                {
                    "id": "H2",
                    "award_type": "ESOP",
                    "share_type": "LISTED_INDIA",
                    "exercise_date": "2025-05-01",
                    "shares": "1.005",
                    "exercise_price_per_share_inr": "0.00",
                    "fmv_at_exercise_per_share_inr": "100.00",
                },
            ],
            "sales": [
                {
                    "id": "HS1",
                    "allotment_id": "H1",
                    "sale_date": "2025-09-01",
                    "shares_sold": "1.005",
                    "sale_price_per_share_inr": "200000.00",
                    "stt_paid": True,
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
            d["allotments"][0]["exercise_price_per_share_inr"] = bm
            res = rm.run(d)
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=repr(bm))
            if bm == "-0.00":
                self.assertEqual(res["scope_blocked"][0]["code"], "NEGATIVE_ZERO")

        dup_json = '{"period":"FY2025-26","period":"FY2025-26","act":"ITA_1961","allotments":[],"sales":[]}'
        res_dup = rm.run_json(dup_json)
        self.assertEqual(res_dup["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_dup["scope_blocked"][0]["code"], "DUPLICATE_KEY")

        bad_per = self._base()
        bad_per["period"] = "FY2024-25"
        self.assertEqual(rm.run(bad_per)["scope_blocked"][0]["code"], "PERIOD_MISMATCH")

        bad_act = self._base()
        bad_act["act"] = "ITA_2025"
        self.assertEqual(rm.run(bad_act)["scope_blocked"][0]["code"], "ACT_UNSUPPORTED_FOR_FY2526")

        fut_ex = self._base()
        fut_ex["allotments"][1]["exercise_date"] = "2026-04-01"
        self.assertEqual(rm.run(fut_ex)["scope_blocked"][0]["code"], "EXERCISE_DATE_AFTER_FY")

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
        # 1. Change P_MONEY_ROUNDING -> ROUND_DOWN changes 1.005 * 100.00 = 100.50, use 0.005 * 1.00 = 0.005 -> test half cent
        p_rnd = rm.load_params()
        p_rnd["P_MONEY_ROUNDING"]["value"] = "ROUND_DOWN"
        doc_rnd = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "allotments": [
                {
                    "id": "R",
                    "award_type": "RSU",
                    "share_type": "LISTED_INDIA",
                    "exercise_date": "2025-05-01",
                    "shares": "0.005",
                    "exercise_price_per_share_inr": "0.00",
                    "fmv_at_exercise_per_share_inr": "1.00",
                }
            ],
            "sales": [],
        }
        self.assertEqual(rm.run(doc_rnd)["results"]["perquisite_taxable"], "0.01")
        self.assertEqual(rm.run(doc_rnd, params=p_rnd)["results"]["perquisite_taxable"], "0.00")

        # 2. Change L_112A_EXEMPT_THRESHOLD
        p_112 = rm.load_params()
        p_112["L_112A_EXEMPT_THRESHOLD"]["value"] = "50000.00"
        r_112 = rm.run(self._base(), params=p_112)
        self.assertEqual(r_112["results"]["capital_gains"]["s112a_exemption_applied"], "50000.00")

        # 3. Expand L_HOLDING_MONTHS_LISTED_INDIA to 36 months -> 27m listed sale flips to STCG_111A
        p_hm = rm.load_params()
        p_hm["L_HOLDING_MONTHS_LISTED_INDIA"]["value"] = 36
        self.assertGreater(Decimal(rm.run(self._base(), params=p_hm)["results"]["capital_gains"]["buckets"]["STCG_111A"]), Decimal("0.00"))

        # 4. Expand L_HOLDING_MONTHS_UNLISTED_OR_FOREIGN to 48 months -> 30m foreign flips to STCG_NORMAL
        p_uf = rm.load_params()
        p_uf["L_HOLDING_MONTHS_UNLISTED_OR_FOREIGN"]["value"] = 48
        doc_uf = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "allotments": [
                {"id": "U", "award_type": "RSU", "share_type": "FOREIGN_SHARE", "exercise_date": "2023-01-01", "shares": "10", "exercise_price_per_share_inr": "0.00", "fmv_at_exercise_per_share_inr": "100.00", "valuation_source_note": "MB"}
            ],
            "sales": [
                {"id": "SU", "allotment_id": "U", "sale_date": "2025-07-01", "shares_sold": "10", "sale_price_per_share_inr": "200.00"}
            ],
        }
        self.assertEqual(rm.run(doc_uf, params=p_uf)["results"]["capital_gains"]["buckets"]["STCG_NORMAL"], "1000.00")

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
            "screening": {"deferred_esop_tax": True, "capital_gains": False},
        }
        res_def = rm.run(rm.from_return_input(local_ri))
        self.assertEqual(res_def["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_def["scope_blocked"][0]["code"], "STARTUP_DEFERRAL_NOT_MODELLED")

        local_cg = copy.deepcopy(local_ri)
        local_cg["screening"] = {"deferred_esop_tax": False, "capital_gains": True}
        res_cg = rm.run(rm.from_return_input(local_cg))
        self.assertEqual(res_cg["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_cg["scope_blocked"][0]["code"], "ESOP_SCHEDULE_MISSING")

        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "allotments": [
                    {"id": "A1", "award_type": "RSU", "share_type": "LISTED_INDIA", "exercise_date": "2025-05-01", "shares": "10", "exercise_price_per_share_inr": "0.00", "fmv_at_exercise_per_share_inr": "500.00"}
                ],
                "sales": [
                    {"id": "S1", "allotment_id": "A1", "sale_date": "2025-06-01", "shares_sold": "10", "sale_price_per_share_inr": "600.00", "stt_paid": True}
                ],
            }
        )
        frag = rm.to_ici_part(sample_res)
        self.assertEqual(frag["salary"]["perquisite_taxable"], "5000.00")
        self.assertEqual(frag["capital_gains"]["special"], [{"bucket": "STCG_111A", "amount": "1000.00"}])

    @unittest.skipUnless(CONTRACTS_AVAILABLE, "_contracts not present outside monorepo checkout")
    def test_ici_0_1_and_return_input_adapters(self) -> None:
        spec = importlib.util.spec_from_file_location("ici_0_1_ref", str(ICI_SPEC_DIR / "reference_model.py"))
        assert spec and spec.loader
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        for rf in sorted(RI_EXAMPLES_DIR.glob("*.json")):
            ri_doc = json.loads(rf.read_text(encoding="utf-8"))
            res = rm.run(rm.from_return_input(ri_doc))
            scr = ri_doc.get("screening", {})
            if ri_doc.get("period", {}).get("act") != "ITA_1961" or scr.get("deferred_esop_tax") or scr.get("capital_gains") or scr.get("unlisted_equity"):
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
            else:
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

        ici_single = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V02_single_new_salary_12_lakh.json").read_text(encoding="utf-8"))
        ici_dual = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V10_dual_both_regimes.json").read_text(encoding="utf-8"))
        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "allotments": [
                    {"id": "A1", "award_type": "RSU", "share_type": "LISTED_INDIA", "exercise_date": "2025-05-01", "shares": "10", "exercise_price_per_share_inr": "0.00", "fmv_at_exercise_per_share_inr": "500.00"}
                ],
                "sales": [
                    {"id": "S1", "allotment_id": "A1", "sale_date": "2025-06-01", "shares_sold": "10", "sale_price_per_share_inr": "600.00", "stt_paid": True}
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
