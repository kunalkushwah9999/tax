"""Comprehensive stdlib unittest suite for CG_FY2526."""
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


MODEL = _load_mod("cg_ref_model_test", MODEL_PATH)


def _frac_money(f: Fraction) -> str:
    scaled = f * 100
    assert scaled.denominator == 1
    neg = scaled.numerator < 0
    val = abs(scaled.numerator)
    w, c = divmod(val, 100)
    if val == 0:
        return "0.00"
    return f"{'-' if neg else ''}{w}.{c:02d}"


def _oracle_add_months(dt: datetime.date, months: int) -> datetime.date:
    tot = dt.year * 12 + (dt.month - 1) + months
    ty, tm0 = divmod(tot, 12)
    tm = tm0 + 1
    return datetime.date(ty, tm, min(dt.day, calendar.monthrange(ty, tm)[1]))


def _oracle_cg(doc: dict, params: dict) -> dict:
    """Independent exact-Fraction oracle for CG_FY2526."""
    readings = doc.get("readings") or {}
    rd_order = readings.get("RD-CG-01", params["reading"]["RD-CG-01"]["default"])
    rd_timing = readings.get("RD-CG-02", params["reading"]["RD-CG-02"]["default"])
    rd_acq = readings.get("RD-CG-03", params["reading"]["RD-CG-03"]["default"])
    rd_hold = readings.get("RD-CG-04", params["reading"]["RD-CG-04"]["default"])

    ex_limit = Fraction(params["legal"]["L_112A_EXEMPTION_LIMIT"]["value"])
    deemed_short = set(params["legal"]["L_DEEMED_SHORT_50AA_CLASSES"]["value"])
    c111a = set(params["legal"]["L_111A_ELIGIBLE_CLASSES"]["value"])
    c112a = set(params["legal"]["L_112A_ELIGIBLE_CLASSES"]["value"])
    c112a_acq = set(params["legal"]["L_112A_ACQ_STT_REQUIRED_CLASSES"]["value"])
    days_alt = params["legal"]["L_HOLDING_DAYS_THRESHOLD_ALT"]["value"]

    buckets = ("STCG_NORMAL", "STCG_111A", "LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX", "LTCG_112A")
    gross = {b: Fraction(0) for b in buckets}

    for r in doc["rows"]:
        if not r.get("in_current_fy", True):
            continue
        ac = r["asset_class"]
        if ac in deemed_short:
            term = "SHORT"
        elif r.get("lot_date") is not None and r.get("sale_date") is not None:
            ld = datetime.date.fromisoformat(r["lot_date"])
            sd = datetime.date.fromisoformat(r["sale_date"])
            hm = int(params["legal"][params["asset_classes"][ac]["holding_months_param"]]["value"])
            if rd_hold == "CALENDAR_MONTHS":
                term = "LONG" if sd > _oracle_add_months(ld, hm) else "SHORT"
            else:
                term = "LONG" if (sd - ld).days > int(days_alt[str(hm)]) else "SHORT"
        else:
            term = r["term"]

        stt = r.get("stt_paid", False)
        if term == "SHORT":
            b = "STCG_111A" if (ac in c111a and stt) else "STCG_NORMAL"
        else:
            if r.get("eligible_for_indexation_option", False) and r.get("indexed_cost") is not None:
                b = "LTCG_112_INDEXED_OPTION"
            elif ac in c112a and stt:
                if ac in c112a_acq:
                    acq_flag = r.get("stt_paid_on_acquisition")
                    if acq_flag is True or r.get("stt_exempt_notification_60_2018", False):
                        b = "LTCG_112A"
                    elif acq_flag is False:
                        b = "LTCG_112_NO_INDEX"
                    else:
                        b = "LTCG_112A" if rd_acq == "ASSUME_ELIGIBLE_112A" else "LTCG_112_NO_INDEX"
                else:
                    b = "LTCG_112A"
            else:
                b = "LTCG_112_NO_INDEX"

        eff_cost = Fraction(r["indexed_cost"]) if b == "LTCG_112_INDEXED_OPTION" else Fraction(r["cost"])
        g = Fraction(r["proceeds"]) - eff_cost - Fraction(r["expenses"])
        gross[b] += g

    pos = {b: max(Fraction(0), gross[b]) for b in buckets}
    stcl = sum((max(Fraction(0), -gross[b]) for b in ("STCG_NORMAL", "STCG_111A")), Fraction(0))
    ltcl = sum((max(Fraction(0), -gross[b]) for b in ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX", "LTCG_112A")), Fraction(0))

    ex_used = Fraction(0)
    if rd_timing == "EXEMPTION_112A_BEFORE_LOSS":
        ex_used = min(pos["LTCG_112A"], ex_limit)
        pos["LTCG_112A"] -= ex_used

    if rd_order == "ASSESSEE_BENEFICIAL":
        st_seq = ("STCG_NORMAL", "STCG_111A")
        lt_seq = ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX", "LTCG_112A")
        for b in st_seq:
            t = min(stcl, pos[b])
            pos[b] -= t
            stcl -= t
        for b in lt_seq:
            t = min(ltcl, pos[b])
            pos[b] -= t
            ltcl -= t
        for b in lt_seq:
            t = min(stcl, pos[b])
            pos[b] -= t
            stcl -= t
    else:
        for b in ("LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION"):
            t = min(ltcl, pos[b])
            pos[b] -= t
            ltcl -= t
        for b in ("LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "STCG_111A", "STCG_NORMAL"):
            t = min(stcl, pos[b])
            pos[b] -= t
            stcl -= t

    if rd_timing == "LOSS_BEFORE_112A_EXEMPTION":
        ex_used = min(pos["LTCG_112A"], ex_limit)
        pos["LTCG_112A"] -= ex_used

    return {
        "buckets": {b: _frac_money(pos[b]) for b in buckets},
        "exemption_112a_used": _frac_money(ex_used),
        "net_taxable_total": _frac_money(sum(pos.values(), Fraction(0))),
        "cf_stcl": _frac_money(stcl),
        "cf_ltcl": _frac_money(ltcl),
    }


def _assert_envelope(tc: unittest.TestCase, env: dict) -> None:
    tc.assertEqual(tuple(env.keys()), ("pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked"))
    tc.assertEqual(env["pack_id"], "CG_FY2526")
    tc.assertIn(env["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))
    if env["status"] == "SCOPE_BLOCKED":
        tc.assertIsNone(env["results"])
        tc.assertEqual(env["warnings"], [])
        tc.assertGreaterEqual(len(env["scope_blocked"]), 1)
    else:
        res = env["results"]
        tc.assertEqual(env["scope_blocked"], [])
        tc.assertTrue(all(v is False for v in res["claims"].values()))
        tc.assertRegex(res["net_taxable_total"], RE_MONEY)
        for k in ("STCL", "LTCL", "total"):
            tc.assertRegex(res["carried_forward_loss"][k], RE_MONEY)
        for b, bobj in res["buckets"].items():
            tc.assertRegex(bobj["gross"], RE_SIGNED)
            for mk in ("gross_positive", "gross_loss", "stcl_used", "ltcl_used", "exemption_112a_used", "net_taxable"):
                tc.assertRegex(bobj[mk], RE_MONEY)


class ScenarioAndOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.params = MODEL.load_params(PARAMS_PATH)
        cls.scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))["scenarios"]

    def test_all_32_hand_derived_scenarios_and_oracle(self) -> None:
        self.assertGreaterEqual(len(self.scenarios), 30)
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
                ora = _oracle_cg(sc["input"], self.params)
                self.assertEqual(res["net_taxable_total"], ora["net_taxable_total"])
                self.assertEqual(res["carried_forward_loss"]["STCL"], ora["cf_stcl"])
                self.assertEqual(res["carried_forward_loss"]["LTCL"], ora["cf_ltcl"])
                self.assertEqual(res["buckets"]["LTCG_112A"]["exemption_112a_used"], ora["exemption_112a_used"])
                for b, val in ora["buckets"].items():
                    self.assertEqual(res["buckets"][b]["net_taxable"], val)

                if "net_taxable_total" in exp:
                    self.assertEqual(res["net_taxable_total"], exp["net_taxable_total"])
                if "cf_stcl" in exp:
                    self.assertEqual(res["carried_forward_loss"]["STCL"], exp["cf_stcl"])
                if "cf_ltcl" in exp:
                    self.assertEqual(res["carried_forward_loss"]["LTCL"], exp["cf_ltcl"])
                if "exemption_112a_used" in exp:
                    self.assertEqual(res["buckets"]["LTCG_112A"]["exemption_112a_used"], exp["exemption_112a_used"])
                if "buckets_net" in exp:
                    for b, bv in exp["buckets_net"].items():
                        self.assertEqual(res["buckets"][b]["net_taxable"], bv)
                if "order_dependent" in exp:
                    self.assertEqual(env["workings"]["order_dependent"], exp["order_dependent"])
                if "alternative_total" in exp:
                    self.assertEqual(env["workings"]["alternative_total"], exp["alternative_total"])
                if "alt_cf_ltcl" in exp:
                    self.assertEqual(env["workings"]["alternative_carried_forward"]["LTCL"], exp["alt_cf_ltcl"])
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
            "I01": "BROUGHT_FORWARD_UNSUPPORTED",
            "I02": "INDEXATION_NOT_ALLOWED_FOR_BUCKET",
            "I03": "INDEXATION_NOT_ALLOWED_FOR_BUCKET",
            "I04": "INPUT_MISSING_FIELD",
            "I05": "TERM_DATE_MISMATCH",
            "I06": "SALE_DATE_OUTSIDE_FY",
            "I07": "INPUT_FLOAT_NOT_ALLOWED",
            "I08": "INPUT_MONEY_NEGATIVE_ZERO",
            "I09": "STT_INCLUDED_IN_EXPENSES",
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


class HostileAndMissingParamTests(unittest.TestCase):
    def _base(self) -> dict:
        return {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "rows": [{"asset_class": "LISTED_EQUITY", "lot_date": "2024-01-01", "sale_date": "2025-07-01", "stt_paid": True, "stt_paid_on_acquisition": True, "proceeds": "300000.00", "cost": "100000.00", "expenses": "0.00"}],
        }

    def test_hostile_inputs_all_rejected_cleanly(self) -> None:
        bad_raws = [
            "", None, True, [], {}, 123, 1.5, b"\xef\xbb\xbf{}", b"\xff",  # not money
            '{"period":"FY2025-26","period":"FY2025-26","act":"ITA_1961","rows":[]}',
            '{"period":"FY2025-26","act":"ITA_1961","rows":[{"asset_class":"UNLISTED_SHARES","term":"LONG","proceeds":NaN,"cost":"1.00","expenses":"0.00"}]}',
            '{"period":"FY2025-26","act":"ITA_1961","rows":[{"asset_class":"UNLISTED_SHARES","term":"LONG","proceeds":Infinity,"cost":"1.00","expenses":"0.00"}]}',
        ]
        for raw in bad_raws:
            env = MODEL.run(raw)
            _assert_envelope(self, env)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")

        bad_money = ["1.00\n", " 1.00", "1,000.00", "1e3", "01.00", "1.0", "1.000", "-0.00", "+5.00", "NaN", "Infinity", "", None, True, [], {}, "9" * 10000 + ".00", "\u0661.00", "\uff11.00", "-1.00"]
        for bm in bad_money:
            d = self._base()
            d["rows"][0]["proceeds"] = bm
            env = MODEL.run(d)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")

        cyc: dict = {}
        cyc["self"] = cyc
        self.assertEqual(MODEL.run(cyc)["scope_blocked"][0]["code"], "INPUT_TOO_DEEP")

    def test_deleting_any_param_fails_closed(self) -> None:
        base_p = MODEL.load_params(PARAMS_PATH)
        sample = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "rows": [
                {"asset_class": "LISTED_EQUITY", "lot_date": "2024-01-01", "sale_date": "2025-07-01", "stt_paid": True, "stt_paid_on_acquisition": True, "proceeds": "300000.00", "cost": "100000.00", "expenses": "0.00"},
                {"asset_class": "SPECIFIED_MF_50AA", "term": "SHORT", "proceeds": "110000.00", "cost": "100000.00", "expenses": "0.00"},
            ],
        }
        skip_ac_months = {
            "L_HOLDING_MONTHS_EQUITY_MF_UNITS",
            "L_HOLDING_MONTHS_LISTED_UNITS",
            "L_HOLDING_MONTHS_LISTED_OTHER_SECURITY",
            "L_HOLDING_MONTHS_UNLISTED_SHARES",
            "L_HOLDING_MONTHS_OTHER_UNITS_24M",
            "L_HOLDING_MONTHS_OTHER_ASSET",
        }
        for sec in ("legal", "product_policy", "reading"):
            for k in list(base_p[sec].keys()):
                if sec == "legal" and k in skip_ac_months:
                    continue
                mut = copy.deepcopy(base_p)
                del mut[sec][k]
                arg = json.dumps(sample) if k == "PP_MAX_INPUT_BYTES" else sample
                env = MODEL.run(arg, params=mut)
                self.assertEqual(env["status"], "SCOPE_BLOCKED", f"deleting {sec}.{k} did not fail closed")
                self.assertEqual(env["scope_blocked"][0]["code"], "MISSING_PARAMETER")

        for ac_name, ac_spec in base_p["asset_classes"].items():
            mut = copy.deepcopy(base_p)
            del mut["legal"][ac_spec["holding_months_param"]]
            d = {"period": "FY2025-26", "act": "ITA_1961", "rows": [{"asset_class": ac_name, "term": "SHORT", "stt_paid": False, "proceeds": "100.00", "cost": "50.00", "expenses": "0.00"}]}
            env = MODEL.run(d, params=mut)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")
            self.assertEqual(env["scope_blocked"][0]["code"], "MISSING_PARAMETER")

    def test_loss_target_bucket_lists_are_parameter_driven(self) -> None:
        base_p = MODEL.load_params(PARAMS_PATH)
        p1 = copy.deepcopy(base_p)
        p1["legal"]["L_STCL_ALLOWED_TARGET_BUCKETS"]["value"] = ["STCG_NORMAL"]
        d1 = {
            "period": "FY2025-26", "act": "ITA_1961",
            "rows": [
                {"asset_class": "OTHER_ASSET", "term": "SHORT", "proceeds": "50000.00", "cost": "100000.00", "expenses": "0.00"},
                {"asset_class": "LISTED_EQUITY", "term": "SHORT", "stt_paid": True, "proceeds": "150000.00", "cost": "100000.00", "expenses": "0.00"},
            ],
        }
        e1 = MODEL.run(d1, params=p1)
        self.assertEqual(e1["results"]["buckets"]["STCG_111A"]["net_taxable"], "50000.00")

        p2 = copy.deepcopy(base_p)
        p2["legal"]["L_LTCL_ALLOWED_TARGET_BUCKETS"]["value"] = ["LTCG_112A"]
        d2 = {
            "period": "FY2025-26", "act": "ITA_1961",
            "rows": [
                {"asset_class": "EQUITY_MF_UNITS", "term": "LONG", "stt_paid": True, "proceeds": "50000.00", "cost": "100000.00", "expenses": "0.00"},
                {"asset_class": "UNLISTED_SHARES", "term": "LONG", "proceeds": "150000.00", "cost": "100000.00", "expenses": "0.00"},
            ],
        }
        e2 = MODEL.run(d2, params=p2)
        self.assertEqual(e2["results"]["buckets"]["LTCG_112_NO_INDEX"]["net_taxable"], "50000.00")

    def test_ast_no_floats_and_no_network_imports(self) -> None:
        tree = ast.parse(MODEL_PATH.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Float literal in reference_model.py: {node.value}")
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.assertNotIn(a.name.split(".")[0], {"urllib", "http", "requests", "socket", "subprocess"})


class PropertyAndScaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.params = MODEL.load_params(PARAMS_PATH)

    def _rand_doc(self, rng: random.Random) -> dict:
        n = rng.randint(1, 10)
        rows = []
        for i in range(n):
            ac = rng.choice(["LISTED_EQUITY", "EQUITY_MF_UNITS", "UNLISTED_SHARES", "SPECIFIED_MF_50AA", "OTHER_ASSET"])
            term = rng.choice(["SHORT", "LONG"])
            stt = rng.choice([True, False])
            elig_idx = (ac == "OTHER_ASSET" and term == "LONG" and rng.random() < 0.3)  # not money
            cost_p = rng.randint(0, 50000000)
            proc_p = rng.randint(0, 50000000)
            exp_p = rng.randint(0, 500000)
            row = {
                "id": f"R{i+1}",
                "asset_class": ac,
                "term": term,
                "stt_paid": stt,
                "proceeds": f"{proc_p // 100}.{proc_p % 100:02d}",
                "cost": f"{cost_p // 100}.{cost_p % 100:02d}",
                "expenses": f"{exp_p // 100}.{exp_p % 100:02d}",
            }
            if ac == "LISTED_EQUITY" and term == "LONG" and stt:
                row["stt_paid_on_acquisition"] = rng.choice([True, False, None])
            if elig_idx:
                ic_p = rng.randint(cost_p, cost_p + 20000000)
                row["eligible_for_indexation_option"] = True
                row["indexed_cost"] = f"{ic_p // 100}.{ic_p % 100:02d}"
            rows.append(row)
        return {"period": "FY2025-26", "act": "ITA_1961", "rows": rows}

    def test_properties_oracle_conservation_order_independence_idempotence(self) -> None:
        rng = random.Random(12345)
        for _ in range(250):
            doc = self._rand_doc(rng)
            env = MODEL.run(doc)
            _assert_envelope(self, env)
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
            res = env["results"]
            ora = _oracle_cg(doc, self.params)
            self.assertEqual(res["net_taxable_total"], ora["net_taxable_total"])
            self.assertEqual(res["carried_forward_loss"]["STCL"], ora["cf_stcl"])
            self.assertEqual(res["carried_forward_loss"]["LTCL"], ora["cf_ltcl"])
            self.assertEqual(res["buckets"]["LTCG_112A"]["exemption_112a_used"], ora["exemption_112a_used"])
            for b, bv in ora["buckets"].items():
                self.assertEqual(res["buckets"][b]["net_taxable"], bv)

            # Conservation identity: sum(gross_gains_per_bucket) == net_taxable_total + ex_112a_used - cf_total
            gross_sum = sum((Decimal(res["buckets"][b]["gross"]) for b in MODEL.BUCKETS_ORDER), Decimal("0.00"))
            net_sum = Decimal(res["net_taxable_total"])
            ex_used = Decimal(res["buckets"]["LTCG_112A"]["exemption_112a_used"])
            cf_sum = Decimal(res["carried_forward_loss"]["total"])
            self.assertEqual(gross_sum, net_sum + ex_used - cf_sum)

            # LTCL never reduces STCG: net STCG >= sum of gross STCG - total gross STCL
            gross_stcg = sum((Decimal(res["buckets"][b]["gross_positive"]) for b in MODEL.STCG_BUCKETS), Decimal("0.00"))
            gross_stcl = sum((Decimal(res["buckets"][b]["gross_loss"]) for b in MODEL.STCG_BUCKETS), Decimal("0.00"))
            net_stcg = sum((Decimal(res["buckets"][b]["net_taxable"]) for b in MODEL.STCG_BUCKETS), Decimal("0.00"))
            self.assertGreaterEqual(net_stcg, max(Decimal("0.00"), gross_stcg - gross_stcl))

            # Idempotence & row-order independence
            shuf = copy.deepcopy(doc)
            rng.shuffle(shuf["rows"])
            env_shuf = MODEL.run(shuf)
            self.assertEqual(env_shuf["results"]["buckets"], res["buckets"])
            self.assertEqual(env_shuf["results"]["carried_forward_loss"], res["carried_forward_loss"])
            self.assertEqual(MODEL.run(copy.deepcopy(doc)), env)

    def test_scale_1000_rows(self) -> None:
        rows = [
            {
                "id": f"R{i}",
                "asset_class": "LISTED_EQUITY",
                "lot_date": "2024-01-10" if i % 2 == 0 else "2025-05-01",
                "sale_date": "2025-07-10",
                "stt_paid": True,
                "stt_paid_on_acquisition": True,
                "proceeds": "1200.00",
                "cost": "1000.00",
                "expenses": "0.00",
            }
            for i in range(1000)
        ]
        env = MODEL.run({"period": "FY2025-26", "act": "ITA_1961", "rows": rows})
        _assert_envelope(self, env)
        self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
        # 500 LTCG_112A rows * 200 = 100000.00 (< 125k -> net 0.00); 500 STCG_111A rows * 200 = 100000.00
        self.assertEqual(env["results"]["buckets"]["LTCG_112A"]["gross"], "100000.00")
        self.assertEqual(env["results"]["buckets"]["LTCG_112A"]["net_taxable"], "0.00")
        self.assertEqual(env["results"]["buckets"]["STCG_111A"]["net_taxable"], "100000.00")


class ContractAndSiblingIntegrationTests(unittest.TestCase):
    def test_ici_0_1_and_return_input_adapters(self) -> None:
        ici_dir = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1"
        ri_dir = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1"
        if not (ici_dir / "reference_model.py").is_file() or not (ri_dir / "examples" / "valid").is_dir():
            self.skipTest("Contracts absent in isolated package run")
        ici = _load_mod("cg_ici_0_1_check", ici_dir / "reference_model.py")

        cg_res = MODEL.run({
            "period": "FY2025-26", "act": "ITA_1961",
            "rows": [
                {"asset_class": "OTHER_ASSET", "term": "SHORT", "proceeds": "110000.00", "cost": "100000.00", "expenses": "0.00"},
                {"asset_class": "LISTED_EQUITY", "term": "SHORT", "stt_paid": True, "proceeds": "120000.00", "cost": "100000.00", "expenses": "0.00"},
                {"asset_class": "EQUITY_MF_UNITS", "term": "LONG", "stt_paid": True, "proceeds": "300000.00", "cost": "100000.00", "expenses": "0.00"},
                {"asset_class": "UNLISTED_SHARES", "term": "LONG", "proceeds": "140000.00", "cost": "100000.00", "expenses": "0.00"},
            ],
        })
        for vname in ("V01_standards_section5_skeleton.json", "V02_single_new_salary_12_lakh.json", "V10_dual_both_regimes.json"):
            tpl = json.loads((ici_dir / "examples" / "valid" / vname).read_text(encoding="utf-8"))
            out_ici = MODEL.to_ici_part(cg_res, template_ici=tpl)
            errs = [f for f in ici.validate(out_ici) if f["severity"] == "ERROR"]
            self.assertEqual(errs, [], f"ICI errors on {vname}: {errs}")

        for iname in ("I01_missing_heads.json", "I05_unknown_key.json", "I10_bucket_in_wrong_head.json"):
            bad = json.loads((ici_dir / "examples" / "invalid" / iname).read_text(encoding="utf-8"))
            self.assertGreater(len([f for f in ici.validate(bad) if f["severity"] == "ERROR"]), 0)

        v01_ri = json.loads((ri_dir / "examples" / "valid" / "V01_zero_confirmed.json").read_text(encoding="utf-8"))
        self.assertEqual(MODEL.run(MODEL.from_return_input(v01_ri))["results"]["net_taxable_total"], "0.00")

        v12_ri = json.loads((ri_dir / "examples" / "valid" / "V12_unmodelled_income_112a.json").read_text(encoding="utf-8"))
        env12 = MODEL.run(MODEL.from_return_input(v12_ri))
        self.assertEqual(env12["status"], "SCOPE_BLOCKED")
        self.assertEqual(env12["scope_blocked"][0]["code"], "CAPITAL_GAINS_INPUT_MISSING")

    def test_readonly_lotmatch_to_cg_pipeline(self) -> None:
        lm_path = REPO_ROOT / "rulepacks" / "LOTMATCH_FY2526" / "reference_model.py"
        if not lm_path.is_file():
            self.skipTest("Sibling LOTMATCH_FY2526 absent in isolated package run")
        lm = _load_mod("cg_sibling_lotmatch", lm_path)
        lm_out = lm.run({
            "period": "FY2025-26", "act": "ITA_1961", "asset_class": "LISTED_EQUITY",
            "lots": [
                {"id": "L1", "date": "2017-10-01", "quantity": "100", "unit_cost": "100.00", "expenses": "0.00", "fmv_2018_01_31": "200.00"},
                {"id": "L2", "date": "2025-05-01", "quantity": "50", "unit_cost": "300.00", "expenses": "0.00"},
            ],
            "sales": [
                {"id": "S1", "date": "2025-08-01", "quantity": "120", "price": "400.00", "expenses": "0.00"},
            ],
        })
        self.assertEqual(lm_out["status"], "CALCULATED_UNAPPROVED")
        cg_in = MODEL.from_lotmatch_result(lm_out, stt_paid=True, stt_paid_on_acquisition=True)
        cg_out = MODEL.run(cg_in)
        self.assertEqual(cg_out["status"], "CALCULATED_UNAPPROVED")
        # L1: 100 * (400 - 200) = 20000 -> LTCG_112A (< 125k -> net 0.00); L2: 20 * (400 - 300) = 2000 -> STCG_111A
        self.assertEqual(cg_out["results"]["buckets"]["LTCG_112A"]["gross"], "20000.00")
        self.assertEqual(cg_out["results"]["buckets"]["LTCG_112A"]["net_taxable"], "0.00")
        self.assertEqual(cg_out["results"]["buckets"]["STCG_111A"]["net_taxable"], "2000.00")


if __name__ == "__main__":
    unittest.main()
