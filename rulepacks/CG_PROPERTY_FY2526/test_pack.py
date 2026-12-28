"""Comprehensive stdlib unittest suite for CG_PROPERTY_FY2526."""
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
import re
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACK_DIR.parent.parent
MODEL_PATH = PACK_DIR / "reference_model.py"
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
SCENARIOS_PATH = PACK_DIR / "scenarios.json"

RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_SIGNED = re.compile(r"^-?(0|[1-9][0-9]*)\.[0-9]{2}\Z")


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


MODEL = _load_mod("cg_prop_ref_test", MODEL_PATH)


def _frac_round(f: Fraction) -> Fraction:
    scaled = f * 100
    n, d = scaled.numerator, scaled.denominator
    neg = n < 0
    n = abs(n)
    q, r = divmod(n, d)
    if r * 2 >= d:
        q += 1
    return Fraction(-q if neg else q, 100)


def _frac_str(f: Fraction) -> str:
    scaled = f * 100
    assert scaled.denominator == 1
    if scaled.numerator == 0:
        return "0.00"
    neg = scaled.numerator < 0
    v = abs(scaled.numerator)
    w, c = divmod(v, 100)
    return f"{'-' if neg else ''}{w}.{c:02d}"


def _oracle_fy(dt: datetime.date) -> str:
    sy = dt.year if dt.month >= 4 else dt.year - 1
    return f"{sy}-{(sy + 1) % 100:02d}"


def _oracle_add_months(dt: datetime.date, months: int) -> datetime.date:
    tot = dt.year * 12 + (dt.month - 1) + months
    ty, tm0 = divmod(tot, 12)
    tm = tm0 + 1
    return datetime.date(ty, tm, min(dt.day, calendar.monthrange(ty, tm)[1]))


def _oracle_prop(doc: dict, params: dict) -> dict:
    readings = doc.get("readings") or {}
    rd_opt = readings.get("RD-CGP-01", params["reading"]["RD-CGP-01"]["default"])
    rd_floor = readings.get("RD-CGP-02", params["reading"]["RD-CGP-02"]["default"])
    rd_hold = readings.get("RD-CGP-03", params["reading"]["RD-CGP-03"]["default"])
    residency = doc.get("residency", "ROR")

    h_months = int(params["legal"]["L_HOLDING_MONTHS_PROPERTY"]["value"])
    base_dt = datetime.date.fromisoformat(params["legal"]["L_BASE_DATE"]["value"])
    base_fy = params["legal"]["L_BASE_FY"]["value"]
    tol = Fraction(int(params["legal"]["L_50C_TOLERANCE_PERCENT"]["value"]), 100)
    opt_cutoff = datetime.date.fromisoformat(params["legal"]["L_PROPERTY_OPTION_CUTOFF_ACQ_DATE"]["value"])
    r_no = Fraction(params["legal"]["L_RATE_112_NO_INDEX"]["value"])
    r_idx = Fraction(params["legal"]["L_RATE_112_INDEXED"]["value"])
    cii = params["legal"]["L_CII_TABLE"]["value"]
    days_alt = int(params["legal"]["L_HOLDING_DAYS_THRESHOLD_ALT"]["value"]["24"])

    gross = {"STCG_NORMAL": Fraction(0), "LTCG_112_NO_INDEX": Fraction(0), "LTCG_112_INDEXED_OPTION": Fraction(0)}
    for p in doc["properties"]:
        ac = p["asset_class"]
        acq_dt = datetime.date.fromisoformat(p["acquisition_date"])
        sale_dt = datetime.date.fromisoformat(p["sale_date"])
        sc = Fraction(p["sale_consideration"])
        sdv = Fraction(p["stamp_duty_value"]) if p.get("stamp_duty_value") is not None else None
        fvc = sdv if (ac == "LAND_BUILDING" and sdv is not None and sdv > sc * (1 + tol)) else sc

        if rd_hold == "CALENDAR_MONTHS":
            term = "LONG" if sale_dt > _oracle_add_months(acq_dt, h_months) else "SHORT"
        else:
            term = "LONG" if (sale_dt - acq_dt).days > days_alt else "SHORT"

        cost_acq = Fraction(p["cost_of_acquisition"])
        if acq_dt < base_dt:
            bfy = base_fy
            if p.get("fmv_2001_04_01") is not None:
                fmv = Fraction(p["fmv_2001_04_01"])
                if ac == "LAND_BUILDING" and p.get("sdv_2001_04_01") is not None:
                    fmv = min(fmv, Fraction(p["sdv_2001_04_01"]))
                base_cost = max(cost_acq, fmv)
            else:
                base_cost = cost_acq
        else:
            bfy = _oracle_fy(acq_dt)
            base_cost = cost_acq

        imps = [(datetime.date.fromisoformat(i["date"]), Fraction(i["amount"])) for i in p.get("improvements", []) if datetime.date.fromisoformat(i["date"]) >= base_dt]
        imp_sum = sum((a for _, a in imps), Fraction(0))
        texp = Fraction(p["transfer_expenses"])

        if term == "SHORT":
            gross["STCG_NORMAL"] += (fvc - base_cost - imp_sum - texp)
            continue

        dual_elig = ac == "LAND_BUILDING" and residency in ("ROR", "RNOR") and acq_dt < opt_cutoff
        g_no = fvc - base_cost - imp_sum - texp
        t_no = _frac_round(max(Fraction(0), g_no) * r_no)

        if dual_elig:
            cii_s = Fraction(cii[_oracle_fy(sale_dt)])
            cii_a = Fraction(cii[bfy])
            idx_exact = (base_cost * cii_s) / cii_a
            for idt, iamt in imps:
                idx_exact += (iamt * cii_s) / Fraction(cii[_oracle_fy(idt)])
            idx_cost = _frac_round(idx_exact)
            raw_g_idx = fvc - idx_cost - texp
            t_idx = _frac_round(max(Fraction(0), raw_g_idx) * r_idx)
            eff_g_idx = Fraction(0) if (g_no > 0 and raw_g_idx < 0 and rd_floor == "FLOORED_ZERO_TAX_CAP") else raw_g_idx
            if rd_opt == "LOWER_TAX_AUTO":
                if t_idx < t_no:
                    gross["LTCG_112_INDEXED_OPTION"] += eff_g_idx
                else:
                    gross["LTCG_112_NO_INDEX"] += g_no
            elif rd_opt == "NO_INDEX_12_5":
                gross["LTCG_112_NO_INDEX"] += g_no
            else:
                gross["LTCG_112_INDEXED_OPTION"] += eff_g_idx
        else:
            gross["LTCG_112_NO_INDEX"] += g_no

    pos = {b: max(Fraction(0), gross[b]) for b in gross}
    stcl = max(Fraction(0), -gross["STCG_NORMAL"])
    ltcl = max(Fraction(0), -gross["LTCG_112_NO_INDEX"]) + max(Fraction(0), -gross["LTCG_112_INDEXED_OPTION"])
    for b in ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX"):
        t = min(ltcl, pos[b])
        pos[b] -= t
        ltcl -= t
    for b in ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX"):
        t = min(stcl, pos[b])
        pos[b] -= t
        stcl -= t
    return {
        "buckets_net": {b: _frac_str(pos[b]) for b in pos},
        "net_taxable_total": _frac_str(sum(pos.values(), Fraction(0))),
        "cf_stcl": _frac_str(stcl),
        "cf_ltcl": _frac_str(ltcl),
    }


def _assert_envelope(tc: unittest.TestCase, env: dict) -> None:
    tc.assertEqual(tuple(env.keys()), ("pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked"))
    tc.assertEqual(env["pack_id"], "CG_PROPERTY_FY2526")
    tc.assertIn(env["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))
    if env["status"] == "SCOPE_BLOCKED":
        tc.assertIsNone(env["results"])
        tc.assertEqual(env["warnings"], [])
        tc.assertGreaterEqual(len(env["scope_blocked"]), 1)
    else:
        res = env["results"]
        tc.assertTrue(all(v is False for v in res["claims"].values()))
        tc.assertRegex(res["net_taxable_total"], RE_MONEY)
        for k in ("STCL", "LTCL", "total"):
            tc.assertRegex(res["carried_forward_loss"][k], RE_MONEY)
        for v in res["buckets_gross"].values():
            tc.assertRegex(v, RE_SIGNED)
        for v in res["buckets_net"].values():
            tc.assertRegex(v, RE_MONEY)


class ScenarioAndOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.params = MODEL.load_params(PARAMS_PATH)
        cls.scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))["scenarios"]

    def test_all_22_hand_derived_scenarios_and_oracle(self) -> None:
        self.assertGreaterEqual(len(self.scenarios), 20)
        for sc in self.scenarios:
            with self.subTest(scenario=sc["id"]):
                snap = copy.deepcopy(sc["input"])
                env = MODEL.run(sc["input"])
                self.assertEqual(sc["input"], snap)
                _assert_envelope(self, env)
                exp = sc["expected"]
                self.assertEqual(env["status"], exp["status"])
                if exp["status"] == "SCOPE_BLOCKED":
                    self.assertIn(exp["scope_code"], [e["code"] for e in env["scope_blocked"]])
                    continue

                res = env["results"]
                ora = _oracle_prop(sc["input"], self.params)
                self.assertEqual(res["buckets_net"], ora["buckets_net"])
                self.assertEqual(res["net_taxable_total"], ora["net_taxable_total"])
                self.assertEqual(res["carried_forward_loss"]["STCL"], ora["cf_stcl"])
                self.assertEqual(res["carried_forward_loss"]["LTCL"], ora["cf_ltcl"])

                if "net_taxable_total" in exp:
                    self.assertEqual(res["net_taxable_total"], exp["net_taxable_total"])
                if "buckets_net" in exp:
                    for b, bv in exp["buckets_net"].items():
                        self.assertEqual(res["buckets_net"][b], bv)
                if "s50c_applied" in exp:
                    self.assertEqual(res["properties"][0]["section_50c_applied"], exp["s50c_applied"])
                if "fvc" in exp:
                    self.assertEqual(res["properties"][0]["full_value_of_consideration"], exp["fvc"])
                if "base_cost" in exp:
                    self.assertEqual(res["properties"][0]["base_cost_of_acquisition"], exp["base_cost"])
                if "indexed_cost_total" in exp:
                    self.assertEqual(res["properties"][0]["indexed_cost_total"], exp["indexed_cost_total"])
                if "order_dependent" in exp:
                    self.assertEqual(env["workings"]["order_dependent"], exp["order_dependent"])
                if "alternative_total" in exp:
                    self.assertEqual(env["workings"]["alternative_total"], exp["alternative_total"])
                if "cf_ltcl" in exp:
                    self.assertEqual(res["carried_forward_loss"]["LTCL"], exp["cf_ltcl"])
                if "warning_codes" in exp:
                    wcodes = {w["code"] for w in env["warnings"]}
                    for wc in exp["warning_codes"]:
                        self.assertIn(wc, wcodes)


class ExampleFilesTests(unittest.TestCase):
    def test_valid_and_invalid_examples(self) -> None:
        vfiles = sorted((PACK_DIR / "examples" / "valid").glob("*.json"))
        ifiles = sorted((PACK_DIR / "examples" / "invalid").glob("*.json"))
        self.assertGreaterEqual(len(vfiles), 12)
        self.assertGreaterEqual(len(ifiles), 12)
        for fp in vfiles:
            with self.subTest(valid=fp.name):
                env = MODEL.run_json(fp.read_bytes())
                _assert_envelope(self, env)
                self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
        exp_codes = {
            "I01": "IMPROVEMENT_BEFORE_ACQUISITION",
            "I02": "IMPROVEMENT_AFTER_SALE",
            "I03": "FMV_2001_NOT_APPLICABLE",
            "I04": "SDV_NOT_APPLICABLE_TO_ASSET",
            "I05": "NON_INDIVIDUAL_UNSUPPORTED",
            "I06": "SALE_DATE_OUTSIDE_FY",
            "I07": "ACQ_AFTER_SALE_DATE",
            "I08": "INPUT_FLOAT_NOT_ALLOWED",
            "I09": "INPUT_MONEY_NEGATIVE_ZERO",
            "I10": "DUPLICATE_ID",
            "I11": "ASSET_CLASS_UNSUPPORTED",
            "I12": "INPUT_UNKNOWN_FIELD",
        }
        for fp in ifiles:
            with self.subTest(invalid=fp.name):
                env = MODEL.run_json(fp.read_bytes())
                _assert_envelope(self, env)
                self.assertEqual(env["status"], "SCOPE_BLOCKED")
                pref = fp.name.split("_", 1)[0]
                if pref in exp_codes:
                    self.assertIn(exp_codes[pref], [e["code"] for e in env["scope_blocked"]])


class HostileCiiAndMissingParamTests(unittest.TestCase):
    def _base(self) -> dict:
        return {
            "period": "FY2025-26", "act": "ITA_1961",
            "properties": [{
                "asset_class": "LAND_BUILDING", "acquisition_date": "1995-06-01", "sale_date": "2025-07-01",
                "sale_consideration": "5000000.00", "stamp_duty_value": "5000000.00",
                "cost_of_acquisition": "500000.00", "fmv_2001_04_01": "1000000.00", "sdv_2001_04_01": "1000000.00",
                "improvements": [{"date": "2012-06-01", "amount": "200000.00"}],
                "transfer_expenses": "10000.00",
            }],
        }

    def test_cii_year_missing_blocks_cleanly(self) -> None:
        p = MODEL.load_params(PARAMS_PATH)
        p_no_2012 = copy.deepcopy(p)
        del p_no_2012["legal"]["L_CII_TABLE"]["value"]["2012-13"]
        env1 = MODEL.run(self._base(), params=p_no_2012)
        self.assertEqual(env1["status"], "SCOPE_BLOCKED")
        self.assertEqual(env1["scope_blocked"][0]["code"], "CII_YEAR_MISSING")

        p_no_2025 = copy.deepcopy(p)
        del p_no_2025["legal"]["L_CII_TABLE"]["value"]["2025-26"]
        env2 = MODEL.run(self._base(), params=p_no_2025)
        self.assertEqual(env2["status"], "SCOPE_BLOCKED")
        self.assertEqual(env2["scope_blocked"][0]["code"], "CII_YEAR_MISSING")

    def test_hostile_inputs(self) -> None:
        for raw in ["", None, True, [], {}, 1.5, b"\xef\xbb\xbf{}", '{"period":"FY2025-26","period":"FY2025-26","act":"ITA_1961","properties":[]}']:  # not money
            env = MODEL.run(raw)
            _assert_envelope(self, env)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")

        for bm in ["1.00\n", " 1.00", "1,000.00", "1e3", "01.00", "1.0", "1.000", "-0.00", "+5.00", "NaN", "Infinity", "", None, True, "\u0661.00", "-1.00"]:
            d = self._base()
            d["properties"][0]["sale_consideration"] = bm
            self.assertEqual(MODEL.run(d)["status"], "SCOPE_BLOCKED")

    def test_deleting_any_param_fails_closed(self) -> None:
        base_p = MODEL.load_params(PARAMS_PATH)
        sample = self._base()
        for sec in ("legal", "product_policy", "reading"):
            for k in list(base_p[sec].keys()):
                mut = copy.deepcopy(base_p)
                del mut[sec][k]
                arg = json.dumps(sample) if k == "PP_MAX_INPUT_BYTES" else sample
                env = MODEL.run(arg, params=mut)
                self.assertEqual(env["status"], "SCOPE_BLOCKED", f"deleting {sec}.{k} did not fail closed")
                self.assertEqual(env["scope_blocked"][0]["code"], "MISSING_PARAMETER")

    def test_ast_no_floats_and_no_network_imports(self) -> None:
        tree = ast.parse(MODEL_PATH.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Float literal: {node.value}")
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.assertNotIn(a.name.split(".")[0], {"urllib", "http", "requests", "socket", "subprocess"})


class PropertyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.params = MODEL.load_params(PARAMS_PATH)

    def test_properties_240_random_cases_oracle_and_50c_monotonicity(self) -> None:
        rng = random.Random(12345)
        for _ in range(240):
            ac = rng.choice(["LAND_BUILDING", "OTHER_LONG_TERM_ASSET"])
            yr = rng.randint(1995, 2024)
            mo = rng.randint(1, 12)
            dy = rng.randint(1, 28)
            acq_dt = datetime.date(yr, mo, dy)
            sale_dt = datetime.date(2025, rng.randint(4, 12), rng.randint(1, 28))
            sc_p = rng.randint(100000, 100000000)
            cost_p = rng.randint(50000, 50000000)
            exp_p = rng.randint(0, 500000)
            prop = {
                "asset_class": ac,
                "acquisition_date": acq_dt.isoformat(),
                "sale_date": sale_dt.isoformat(),
                "sale_consideration": f"{sc_p // 100}.{sc_p % 100:02d}",
                "cost_of_acquisition": f"{cost_p // 100}.{cost_p % 100:02d}",
                "transfer_expenses": f"{exp_p // 100}.{exp_p % 100:02d}",
            }
            if ac == "LAND_BUILDING":
                sdv_p = rng.randint(sc_p, int(sc_p * 125 // 100))
                prop["stamp_duty_value"] = f"{sdv_p // 100}.{sdv_p % 100:02d}"
            if acq_dt < datetime.date(2001, 4, 1):
                fmv_p = rng.randint(50000, 20000000)
                prop["fmv_2001_04_01"] = f"{fmv_p // 100}.{fmv_p % 100:02d}"
                if ac == "LAND_BUILDING":
                    sdv01_p = rng.randint(50000, 20000000)
                    prop["sdv_2001_04_01"] = f"{sdv01_p // 100}.{sdv01_p % 100:02d}"
            if rng.random() < 0.5:  # not money
                imp_dt = acq_dt + datetime.timedelta(days=rng.randint(1, 1000))
                if imp_dt <= sale_dt:
                    imp_p = rng.randint(1000, 5000000)
                    prop["improvements"] = [{"date": imp_dt.isoformat(), "amount": f"{imp_p // 100}.{imp_p % 100:02d}"}]

            doc = {"period": "FY2025-26", "act": "ITA_1961", "residency": rng.choice(["ROR", "NON_RESIDENT"]), "properties": [prop]}
            env = MODEL.run(doc)
            _assert_envelope(self, env)
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
            ora = _oracle_prop(doc, self.params)
            self.assertEqual(env["results"]["buckets_net"], ora["buckets_net"])
            self.assertEqual(env["results"]["net_taxable_total"], ora["net_taxable_total"])
            self.assertEqual(env["results"]["carried_forward_loss"]["STCL"], ora["cf_stcl"])
            self.assertEqual(env["results"]["carried_forward_loss"]["LTCL"], ora["cf_ltcl"])
            self.assertEqual(MODEL.run(copy.deepcopy(doc)), env)


class ContractAndAdapterTests(unittest.TestCase):
    def test_ici_0_1_and_return_input_adapters(self) -> None:
        ici_dir = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1"
        ri_dir = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1"
        if not (ici_dir / "reference_model.py").is_file() or not (ri_dir / "examples" / "valid").is_dir():
            self.skipTest("Contracts absent in isolated package run")
        ici = _load_mod("cgp_ici_0_1_check", ici_dir / "reference_model.py")

        res = MODEL.run({
            "period": "FY2025-26", "act": "ITA_1961",
            "properties": [{
                "asset_class": "LAND_BUILDING", "acquisition_date": "2010-06-01", "sale_date": "2025-07-01",
                "sale_consideration": "10000000.00", "stamp_duty_value": "10000000.00",
                "cost_of_acquisition": "3000000.00", "transfer_expenses": "0.00",
            }],
        })
        for vname in ("V01_standards_section5_skeleton.json", "V02_single_new_salary_12_lakh.json", "V10_dual_both_regimes.json"):
            tpl = json.loads((ici_dir / "examples" / "valid" / vname).read_text(encoding="utf-8"))
            out_ici = MODEL.to_ici_part(res, template_ici=tpl)
            self.assertEqual([f for f in ici.validate(out_ici) if f["severity"] == "ERROR"], [])
        for iname in ("I01_missing_heads.json", "I05_unknown_key.json", "I10_bucket_in_wrong_head.json"):
            bad = json.loads((ici_dir / "examples" / "invalid" / iname).read_text(encoding="utf-8"))
            self.assertGreater(len([f for f in ici.validate(bad) if f["severity"] == "ERROR"]), 0)

        v01 = json.loads((ri_dir / "examples" / "valid" / "V01_zero_confirmed.json").read_text(encoding="utf-8"))
        self.assertEqual(MODEL.run(MODEL.from_return_input(v01))["results"]["net_taxable_total"], "0.00")
        v12 = json.loads((ri_dir / "examples" / "valid" / "V12_unmodelled_income_112a.json").read_text(encoding="utf-8"))
        e12 = MODEL.run(MODEL.from_return_input(v12))
        self.assertEqual(e12["scope_blocked"][0]["code"], "CAPITAL_GAINS_PROPERTY_INPUT_MISSING")


if __name__ == "__main__":
    unittest.main()
