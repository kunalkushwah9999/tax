"""Comprehensive stdlib unittest suite for LOTMATCH_FY2526.

Runs cleanly under `python3 -I -B -m unittest discover -s rulepacks/LOTMATCH_FY2526 -p 'test*.py'`
both inside the full repository and inside an isolated unzipped delivery directory.
"""
from __future__ import annotations

import ast
import calendar
import copy
import datetime
from decimal import Decimal, ROUND_HALF_UP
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
RE_QTY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{3}\Z")


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


MODEL = _load_module("lotmatch_ref_model_test", MODEL_PATH)


def _frac_round_half_up(f: Fraction) -> str:
    """Exact Fraction -> 2-decimal rupee string using ROUND_HALF_UP (not money)."""
    scaled = f * 100
    n, d = scaled.numerator, scaled.denominator
    q, r = divmod(n, d)
    if r * 2 >= d:
        q += 1
    whole, cents = divmod(q, 100)
    return f"{whole}.{cents:02d}"


def _oracle_add_months(dt: datetime.date, months: int) -> datetime.date:
    tot = dt.year * 12 + (dt.month - 1) + months
    ty, tm0 = divmod(tot, 12)
    tm = tm0 + 1
    return datetime.date(ty, tm, min(dt.day, calendar.monthrange(ty, tm)[1]))


def _oracle_lotmatch(doc: dict, params: dict) -> dict:
    """Independent exact-Fraction oracle for FIFO/SPECIFIC_ID lot matching."""
    ac_spec = params["asset_classes"][doc["asset_class"]]
    holding_months = int(params["legal"][ac_spec["holding_months_param"]]["value"])
    method = doc.get("matching_method", params["legal"]["L_DEFAULT_MATCHING_METHOD"]["value"])
    basis = (doc.get("readings") or {}).get("RD-LM-01", params["reading"]["RD-LM-01"]["default"])
    gf_cutoff = datetime.date.fromisoformat(params["legal"]["L_GRANDFATHERING_CUTOFF_ACQ_DATE"]["value"])
    gf_sale_min = datetime.date.fromisoformat(params["legal"]["L_GRANDFATHERING_SALE_MIN_DATE"]["value"])
    gf_classes = set(params["legal"]["L_GRANDFATHERING_ELIGIBLE_CLASSES"]["value"])
    days_alt = params["legal"]["L_HOLDING_DAYS_THRESHOLD_ALT"]["value"]

    lots = []
    for idx, l in enumerate(doc["lots"]):
        lots.append({
            "idx": idx,
            "id": l["id"],
            "date": datetime.date.fromisoformat(l["date"]),
            "qty": Fraction(l["quantity"]),
            "rem": Fraction(l["quantity"]),
            "uc": Fraction(l["unit_cost"]),
            "exp": Fraction(l["expenses"]),
            "fmv": Fraction(l["fmv_2018_01_31"]) if l.get("fmv_2018_01_31") is not None else None,
        })
    lot_map = {l["id"]: l for l in lots}
    fifo_lots = sorted(lots, key=lambda x: (x["date"], x["idx"]))

    sales = []
    for idx, s in enumerate(doc["sales"]):
        sales.append({
            "idx": idx,
            "id": s.get("id", f"S{idx + 1}"),
            "date": datetime.date.fromisoformat(s["date"]),
            "qty": Fraction(s["quantity"]),
            "price": Fraction(s["price"]),
            "exp": Fraction(s["expenses"]),
            "allocs": s.get("lot_allocations"),
        })
    ordered_sales = sorted(sales, key=lambda x: (x["date"], x["idx"]))

    pairs = []
    for s in ordered_sales:
        takes = []
        if method == "FIFO":
            need = s["qty"]
            for l in fifo_lots:
                if need == 0:
                    break
                if l["date"] > s["date"] or l["rem"] == 0:
                    continue
                t = min(need, l["rem"])
                l["rem"] -= t
                need -= t
                takes.append((l, t))
            if need > 0:
                return {"status": "SCOPE_BLOCKED", "code": "SELL_EXCEEDS_HOLDING"}
        else:
            if sum((Fraction(a["quantity"]) for a in s["allocs"]), Fraction(0)) != s["qty"]:
                return {"status": "SCOPE_BLOCKED"}
            for a in s["allocs"]:
                l = lot_map.get(a["lot_id"])
                aq = Fraction(a["quantity"])
                if l is None or l["date"] > s["date"] or aq > l["rem"]:
                    return {"status": "SCOPE_BLOCKED", "code": "SELL_EXCEEDS_HOLDING"}
                l["rem"] -= aq
                takes.append((l, aq))

        for l, t in takes:
            hdays = (s["date"] - l["date"]).days
            if basis == "CALENDAR_MONTHS":
                term = "LONG" if s["date"] > _oracle_add_months(l["date"], holding_months) else "SHORT"
            else:
                term = "LONG" if hdays > int(days_alt[str(holding_months)]) else "SHORT"
            eff_uc = l["uc"]
            gf = False
            if (
                doc["asset_class"] in gf_classes
                and l["date"] <= gf_cutoff
                and s["date"] >= gf_sale_min
                and term == "LONG"
                and l["fmv"] is not None
            ):
                eff_uc = max(l["uc"], min(l["fmv"], s["price"]))
                gf = True
            acq_f = t * eff_uc
            bexp_f = (l["exp"] * t) / l["qty"]
            cost_f = acq_f + bexp_f
            proc_f = t * s["price"]
            sexp_f = (s["exp"] * t) / s["qty"]
            pairs.append({
                "lot_id": l["id"],
                "sale_id": s["id"],
                "quantity": f"{float(t):.3f}" if False else _frac_qty(t),  # not money
                "cost": _frac_round_half_up(cost_f),
                "cost_excluding_buy_expenses": _frac_round_half_up(acq_f),
                "buy_expenses": _frac_round_half_up(bexp_f),
                "proceeds": _frac_round_half_up(proc_f),
                "expenses": _frac_round_half_up(sexp_f),
                "holding_days": hdays,
                "term": term,
                "grandfathering_applied": gf,
            })
    return {"status": "CALCULATED_UNAPPROVED", "matched_pairs": pairs}


def _frac_qty(q: Fraction) -> str:
    scaled = q * 1000
    assert scaled.denominator == 1
    whole, milli = divmod(scaled.numerator, 1000)
    return f"{whole}.{milli:03d}"


def _assert_envelope_contract(tc: unittest.TestCase, env: dict) -> None:
    expected_keys = ("pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked")
    tc.assertEqual(tuple(env.keys()), expected_keys)
    tc.assertEqual(env["pack_id"], "LOTMATCH_FY2526")
    tc.assertIn(env["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))
    if env["status"] == "SCOPE_BLOCKED":
        tc.assertIsNone(env["results"])
        tc.assertEqual(env["warnings"], [])
        tc.assertGreaterEqual(len(env["scope_blocked"]), 1)
        for err in env["scope_blocked"]:
            tc.assertIn("code", err)
            tc.assertIn("path", err)
            tc.assertIn("message", err)
    else:
        res = env["results"]
        tc.assertIsInstance(res, dict)
        tc.assertEqual(env["scope_blocked"], [])
        claims = res["claims"]
        tc.assertTrue(all(v is False for v in claims.values()))
        tc.assertGreaterEqual(len(claims), 8)
        for pair in res["matched_pairs"]:
            tc.assertRegex(pair["quantity"], RE_QTY)
            for mk in ("cost", "cost_excluding_buy_expenses", "buy_expenses", "proceeds", "expenses"):
                tc.assertRegex(pair[mk], RE_MONEY)
            tc.assertIn(pair["term"], ("SHORT", "LONG"))
            tc.assertIsInstance(pair["holding_days"], int)
            tc.assertGreaterEqual(pair["holding_days"], 0)
        for bucket in ("short_term", "long_term", "total"):
            blk = res["summary"][bucket]
            tc.assertRegex(blk["quantity"], RE_QTY)
            for mk in ("cost", "proceeds", "expenses"):
                tc.assertRegex(blk[mk], RE_MONEY)


class ScenarioAndOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.params = MODEL.load_params(PARAMS_PATH)
        cls.scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))["scenarios"]

    def test_all_hand_derived_scenarios_and_fraction_oracle(self) -> None:
        self.assertGreaterEqual(len(self.scenarios), 25)
        for sc in self.scenarios:
            with self.subTest(scenario=sc["id"]):
                inp_copy = copy.deepcopy(sc["input"])
                env = MODEL.run(sc["input"])
                self.assertEqual(sc["input"], inp_copy, "input mutated")
                _assert_envelope_contract(self, env)
                exp = sc["expected"]
                self.assertEqual(env["status"], exp["status"])
                if exp["status"] == "SCOPE_BLOCKED":
                    codes = [e["code"] for e in env["scope_blocked"]]
                    self.assertIn(exp["scope_code"], codes)
                    if "unmatched_quantity" in exp:
                        self.assertEqual(env["scope_blocked"][0]["unmatched_quantity"], exp["unmatched_quantity"])
                    continue

                res = env["results"]
                oracle = _oracle_lotmatch(sc["input"], self.params)
                self.assertEqual(oracle["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(len(res["matched_pairs"]), len(oracle["matched_pairs"]))
                for got_p, ora_p in zip(res["matched_pairs"], oracle["matched_pairs"]):
                    for k, v in ora_p.items():
                        self.assertEqual(got_p[k], v, f"{sc['id']} mismatch on {k}")

                if "matched_count" in exp:
                    self.assertEqual(res["summary"]["matched_count"], exp["matched_count"])
                if "total_qty" in exp:
                    self.assertEqual(res["summary"]["total"]["quantity"], exp["total_qty"])
                if "total_cost" in exp:
                    self.assertEqual(res["summary"]["total"]["cost"], exp["total_cost"])
                if "total_proceeds" in exp:
                    self.assertEqual(res["summary"]["total"]["proceeds"], exp["total_proceeds"])
                if "total_expenses" in exp:
                    self.assertEqual(res["summary"]["total"]["expenses"], exp["total_expenses"])
                if "matched_pairs" in exp:
                    self.assertEqual(len(res["matched_pairs"]), len(exp["matched_pairs"]))
                    for got_p, exp_p in zip(res["matched_pairs"], exp["matched_pairs"]):
                        for k, v in exp_p.items():
                            self.assertEqual(got_p[k], v)
                if "remaining_lots" in exp:
                    self.assertEqual(len(res["remaining_lots"]), len(exp["remaining_lots"]))
                    for got_r, exp_r in zip(res["remaining_lots"], exp["remaining_lots"]):
                        for k, v in exp_r.items():
                            self.assertEqual(got_r[k], v)
                if "order_dependent" in exp:
                    self.assertEqual(env["workings"]["order_dependent"], exp["order_dependent"])
                if "term" in exp:
                    self.assertEqual(res["matched_pairs"][0]["term"], exp["term"])
                if "short_term_proceeds" in exp:
                    self.assertEqual(res["summary"]["short_term"]["proceeds"], exp["short_term_proceeds"])
                if "long_term_proceeds" in exp:
                    self.assertEqual(res["summary"]["long_term"]["proceeds"], exp["long_term_proceeds"])
                if "alt_long_term_proceeds" in exp:
                    self.assertEqual(env["workings"]["alternative_total"]["alternative_long_term_proceeds"], exp["alt_long_term_proceeds"])
                if "alt_short_term_proceeds" in exp:
                    self.assertEqual(env["workings"]["alternative_total"]["alternative_short_term_proceeds"], exp["alt_short_term_proceeds"])
                if "warning_codes" in exp:
                    wcodes = {w["code"] for w in env["warnings"]}
                    for wc in exp["warning_codes"]:
                        self.assertIn(wc, wcodes)


class ExampleFilesTests(unittest.TestCase):
    def test_valid_examples_count_and_pass(self) -> None:
        files = sorted((PACK_DIR / "examples" / "valid").glob("*.json"))
        self.assertGreaterEqual(len(files), 12)
        for fp in files:
            with self.subTest(file=fp.name):
                env = MODEL.run_json(fp.read_bytes())
                _assert_envelope_contract(self, env)
                self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")

    def test_invalid_examples_count_and_block(self) -> None:
        files = sorted((PACK_DIR / "examples" / "invalid").glob("*.json"))
        self.assertGreaterEqual(len(files), 12)
        expected_prefixes = {
            "I01": "SELL_EXCEEDS_HOLDING",
            "I02": "CORPORATE_ACTION_NOT_MODELLED",
            "I03": "AVERAGE_COST_NOT_PERMITTED",
            "I04": "ASSET_CLASS_UNSUPPORTED",
            "I05": "FMV_2018_NOT_APPLICABLE",
            "I06": "FMV_2018_NOT_APPLICABLE",
            "I07": "INPUT_FLOAT_NOT_ALLOWED",
            "I08": "INPUT_MONEY_NEGATIVE_ZERO",
            "I09": "INPUT_QUANTITY_INVALID",
            "I10": "DUPLICATE_ID",
            "I11": "ALLOCATION_MISMATCH",
            "I12": "INPUT_UNKNOWN_FIELD",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                env = MODEL.run_json(fp.read_bytes())
                _assert_envelope_contract(self, env)
                self.assertEqual(env["status"], "SCOPE_BLOCKED")
                prefix = fp.name.split("_", 1)[0]
                if prefix in expected_prefixes:
                    self.assertIn(expected_prefixes[prefix], [e["code"] for e in env["scope_blocked"]])


class HostileInputTests(unittest.TestCase):
    def _base(self) -> dict:
        return {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "asset_class": "LISTED_EQUITY",
            "lots": [{"id": "L1", "date": "2024-01-01", "quantity": "10", "unit_cost": "100.00", "expenses": "0.00"}],
            "sales": [{"id": "S1", "date": "2025-07-01", "quantity": "10", "price": "150.00", "expenses": "0.00"}],
        }

    def test_hostile_top_levels_and_json_frames(self) -> None:
        bad_raws = [
            "",
            None,
            True,
            [],
            {},
            123,
            1.5,  # not money
            b"\xef\xbb\xbf{}",
            b"\xff\xfe",
            '{"period":"FY2025-26","period":"FY2025-26","act":"ITA_1961","asset_class":"LISTED_EQUITY","lots":[],"sales":[]}',
            '{"period":"FY2025-26","act":"ITA_1961","asset_class":"LISTED_EQUITY","lots":[{"id":"L1","date":"2024-01-01","quantity":"10","unit_cost":NaN,"expenses":"0.00"}],"sales":[]}',
            '{"period":"FY2025-26","act":"ITA_1961","asset_class":"LISTED_EQUITY","lots":[{"id":"L1","date":"2024-01-01","quantity":"10","unit_cost":Infinity,"expenses":"0.00"}],"sales":[]}',
            '{"period":"FY2025-26","act":"ITA_1961","asset_class":"LISTED_EQUITY","lots":[{"id":"L1","date":"2024-01-01","quantity":"10","unit_cost":100.5,"expenses":"0.00"}],"sales":[]}',
        ]
        for raw in bad_raws:
            env = MODEL.run(raw)
            _assert_envelope_contract(self, env)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")

    def test_hostile_numeric_strings_and_types(self) -> None:
        bad_strings = [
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
            "\u0661\u0660\u0660.00",
            "\uff11\uff10\uff10.00",
            "-1.00",
        ]
        for val in bad_strings:
            with self.subTest(val=repr(val)[:40]):
                doc = self._base()
                doc["lots"][0]["expenses"] = val
                env = MODEL.run(doc)
                _assert_envelope_contract(self, env)
                self.assertEqual(env["status"], "SCOPE_BLOCKED")

    def test_hostile_quantities_and_edges(self) -> None:
        bad_qtys = ["0", "0.000", "01", "1.1234", "1.00\n", " 1", "1e2", "\u0661", "-1", "+1", True, 10, 10.5]  # not money
        for q in bad_qtys:
            doc = self._base()
            doc["lots"][0]["quantity"] = q
            env = MODEL.run(doc)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")

        # 16 integer digits rejected
        doc_huge = self._base()
        doc_huge["lots"][0]["unit_cost"] = "9" * 16 + ".00"
        self.assertEqual(MODEL.run(doc_huge)["scope_blocked"][0]["code"], "INPUT_MONEY_TOO_LARGE")

        # Future lot/sale dates, bad calendar date, missing keys, extra keys, cyclic object, STT included
        d1 = self._base()
        d1["lots"][0]["date"] = "2026-04-01"
        self.assertEqual(MODEL.run(d1)["scope_blocked"][0]["code"], "LOT_DATE_AFTER_PERIOD_END")

        d2 = self._base()
        d2["sales"][0]["date"] = "2026-04-01"
        self.assertEqual(MODEL.run(d2)["scope_blocked"][0]["code"], "SALE_DATE_AFTER_PERIOD_END")

        d3 = self._base()
        d3["lots"][0]["date"] = "2025-02-29"  # 2025 not leap year
        self.assertEqual(MODEL.run(d3)["scope_blocked"][0]["code"], "INPUT_DATE_INVALID")

        d4 = self._base()
        del d4["asset_class"]
        self.assertEqual(MODEL.run(d4)["scope_blocked"][0]["code"], "INPUT_MISSING_FIELD")

        d5 = self._base()
        d5["lots"][0]["extra"] = 1
        self.assertEqual(MODEL.run(d5)["scope_blocked"][0]["code"], "INPUT_UNKNOWN_FIELD")

        d6 = self._base()
        d6["lots"][0]["is_stt_excluded"] = False
        self.assertEqual(MODEL.run(d6)["scope_blocked"][0]["code"], "STT_INCLUDED_IN_EXPENSES")

        cyc: dict = {}
        cyc["self"] = cyc
        self.assertEqual(MODEL.run(cyc)["scope_blocked"][0]["code"], "INPUT_TOO_DEEP")

    def test_grandfathering_short_term_historical_and_specific_id_edge_blocks(self) -> None:
        # 1. Pre-Feb-2018 lot sold SHORT-term on 2018-06-01 must NOT apply s.55(2)(ac) grandfathering
        d_short_gf = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "asset_class": "LISTED_EQUITY",
            "lots": [{"id": "L1", "date": "2018-01-31", "quantity": "10", "unit_cost": "100.00", "expenses": "0.00", "fmv_2018_01_31": "180.00"}],
            "sales": [{"id": "S1", "date": "2018-06-01", "quantity": "10", "price": "200.00", "expenses": "0.00"}],
        }
        res_short = MODEL.run(d_short_gf)
        self.assertEqual(res_short["status"], "CALCULATED_UNAPPROVED")
        pair = res_short["results"]["matched_pairs"][0]
        self.assertEqual(pair["term"], "SHORT")
        self.assertFalse(pair["grandfathering_applied"])
        self.assertEqual(pair["cost"], "1000.00")

        # 2. SPECIFIC_ID referencing a lot bought AFTER sale date -> SELL_EXCEEDS_HOLDING
        d_spec_future = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "asset_class": "LISTED_EQUITY",
            "matching_method": "SPECIFIC_ID",
            "lots": [{"id": "L1", "date": "2025-09-01", "quantity": "50", "unit_cost": "100.00", "expenses": "0.00"}],
            "sales": [{
                "id": "S1", "date": "2025-07-01", "quantity": "10", "price": "120.00", "expenses": "0.00",
                "lot_allocations": [{"lot_id": "L1", "quantity": "10"}],
            }],
        }
        env_sf = MODEL.run(d_spec_future)
        self.assertEqual(env_sf["status"], "SCOPE_BLOCKED")
        self.assertEqual(env_sf["scope_blocked"][0]["code"], "SELL_EXCEEDS_HOLDING")

        # 3. SPECIFIC_ID double-allocating same lot across two sales exceeding remaining qty
        d_spec_over = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "asset_class": "LISTED_EQUITY",
            "matching_method": "SPECIFIC_ID",
            "lots": [{"id": "L1", "date": "2024-01-01", "quantity": "100", "unit_cost": "100.00", "expenses": "0.00"}],
            "sales": [
                {"id": "S1", "date": "2025-07-01", "quantity": "60", "price": "120.00", "expenses": "0.00", "lot_allocations": [{"lot_id": "L1", "quantity": "60"}]},
                {"id": "S2", "date": "2025-08-01", "quantity": "60", "price": "130.00", "expenses": "0.00", "lot_allocations": [{"lot_id": "L1", "quantity": "60"}]},
            ],
        }
        env_so = MODEL.run(d_spec_over)
        self.assertEqual(env_so["status"], "SCOPE_BLOCKED")
        self.assertEqual(env_so["scope_blocked"][0]["code"], "SELL_EXCEEDS_HOLDING")


class PropertyAndScaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.params = MODEL.load_params(PARAMS_PATH)

    def _gen_schedule(self, rng: random.Random, *, min_lots: int = 1, max_lots: int = 8) -> dict:
        n_lots = rng.randint(min_lots, max_lots)
        start = datetime.date(2022, 1, 1)
        lots = []
        tot_milli = 0
        used_dates: set[datetime.date] = set()
        for i in range(n_lots):
            dt = start + datetime.timedelta(days=rng.randint(0, 1200))
            while dt in used_dates:
                dt += datetime.timedelta(days=1)
            used_dates.add(dt)
            q_milli = rng.randint(100, 50000)
            tot_milli += q_milli
            uc_paise = rng.randint(0, 500000)
            exp_paise = rng.randint(0, 5000)
            lot = {
                "id": f"L{i+1}",
                "date": dt.isoformat(),
                "quantity": f"{q_milli // 1000}.{q_milli % 1000:03d}",
                "unit_cost": f"{uc_paise // 100}.{uc_paise % 100:02d}",
                "expenses": f"{exp_paise // 100}.{exp_paise % 100:02d}",
            }
            if dt <= datetime.date(2018, 1, 31) and rng.random() < 0.5:  # not money
                fmv_p = rng.randint(100, 500000)
                lot["fmv_2018_01_31"] = f"{fmv_p // 100}.{fmv_p % 100:02d}"
            lots.append(lot)

        n_sales = rng.randint(1, 6)
        max_buy_dt = max(datetime.date.fromisoformat(l["date"]) for l in lots)
        fy_start = datetime.date(2025, 4, 1)
        fy_end = datetime.date(2026, 3, 31)
        base_sale_dt = max(max_buy_dt, fy_start)
        sales = []
        rem_milli = tot_milli
        used_s_dates: set[datetime.date] = set()
        for j in range(n_sales):
            if rem_milli <= 1:
                break
            sq_milli = rng.randint(1, max(1, rem_milli // 2)) if j < n_sales - 1 else rng.randint(1, rem_milli)
            rem_milli -= sq_milli
            span = max(0, (fy_end - base_sale_dt).days)
            sdt = base_sale_dt + datetime.timedelta(days=rng.randint(0, span))
            while sdt in used_s_dates and sdt < fy_end:
                sdt += datetime.timedelta(days=1)
            used_s_dates.add(sdt)
            pr_paise = rng.randint(100, 600000)
            sexp_paise = rng.randint(0, 5000)
            sales.append({
                "id": f"S{j+1}",
                "date": sdt.isoformat(),
                "quantity": f"{sq_milli // 1000}.{sq_milli % 1000:03d}",
                "price": f"{pr_paise // 100}.{pr_paise % 100:02d}",
                "expenses": f"{sexp_paise // 100}.{sexp_paise % 100:02d}",
            })
        return {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "asset_class": rng.choice(["LISTED_EQUITY", "EQUITY_MF_UNITS", "UNLISTED_SHARES"]),
            "lots": lots,
            "sales": sales,
        }

    def test_property_conservation_oracle_idempotence_and_order_independence(self) -> None:
        rng = random.Random(12345)
        for idx in range(250):
            doc = self._gen_schedule(rng)
            # 1. Exact Fraction oracle & conservation & non-negativity
            env = MODEL.run(doc)
            _assert_envelope_contract(self, env)
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED", f"case {idx} blocked: {env['scope_blocked']}")
            oracle = _oracle_lotmatch(doc, self.params)
            res = env["results"]
            self.assertEqual(len(res["matched_pairs"]), len(oracle["matched_pairs"]))
            for g, o in zip(res["matched_pairs"], oracle["matched_pairs"]):
                for k, v in o.items():
                    self.assertEqual(g[k], v)

            lot_sum = sum(Decimal(l["quantity"]) for l in doc["lots"])
            sale_sum = sum(Decimal(s["quantity"]) for s in doc["sales"])
            matched_sum = sum(Decimal(p["quantity"]) for p in res["matched_pairs"])
            rem_sum = sum(Decimal(r["remaining_quantity"]) for r in res["remaining_lots"])
            self.assertEqual(matched_sum, sale_sum)
            self.assertEqual(matched_sum + rem_sum, lot_sum)
            self.assertGreaterEqual(Decimal(res["summary"]["total"]["cost"]), Decimal("0.00"))
            self.assertGreaterEqual(Decimal(res["summary"]["total"]["proceeds"]), Decimal("0.00"))

            # 2. Idempotence / determinism
            env2 = MODEL.run(copy.deepcopy(doc))
            self.assertEqual(env, env2)

            # 3. Order-independence when lots & sales are shuffled (distinct dates)
            shuffled = copy.deepcopy(doc)
            rng.shuffle(shuffled["lots"])
            rng.shuffle(shuffled["sales"])
            env_shuf = MODEL.run(shuffled)
            self.assertEqual(env_shuf["results"]["matched_pairs"], res["matched_pairs"])
            self.assertEqual(env_shuf["results"]["summary"], res["summary"])

    def test_property_grandfathering_monotonicity_220_cases(self) -> None:
        rng = random.Random(12345)
        for _ in range(220):
            a_p = rng.randint(0, 50000)
            f_p = rng.randint(0, 50000)
            s_p = rng.randint(0, 50000)
            doc = {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "asset_class": "LISTED_EQUITY",
                "lots": [{
                    "id": "L1", "date": "2018-01-31", "quantity": "1",
                    "unit_cost": f"{a_p // 100}.{a_p % 100:02d}", "expenses": "0.00",
                    "fmv_2018_01_31": f"{f_p // 100}.{f_p % 100:02d}",
                }],
                "sales": [{
                    "id": "S1", "date": "2025-08-01", "quantity": "1",
                    "price": f"{s_p // 100}.{s_p % 100:02d}", "expenses": "0.00",
                }],
            }
            env = MODEL.run(doc)
            pair = env["results"]["matched_pairs"][0]
            eff_cost = Decimal(pair["cost"])
            actual_cost = Decimal(doc["lots"][0]["unit_cost"])
            self.assertGreaterEqual(eff_cost, actual_cost)
            self.assertEqual(pair["cost"], _oracle_lotmatch(doc, self.params)["matched_pairs"][0]["cost"])

    def test_scale_1000_lots_and_1000_sales(self) -> None:
        lots = [
            {"id": f"L{i}", "date": "2024-01-10", "quantity": "1.000", "unit_cost": "100.00", "expenses": "1.00"}
            for i in range(1000)
        ]
        sales = [
            {"id": f"S{i}", "date": "2025-07-10", "quantity": "1.000", "price": "150.00", "expenses": "0.50"}
            for i in range(1000)
        ]
        doc = {"period": "FY2025-26", "act": "ITA_1961", "asset_class": "LISTED_EQUITY", "lots": lots, "sales": sales}
        env = MODEL.run(doc)
        _assert_envelope_contract(self, env)
        self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(env["results"]["summary"]["matched_count"], 1000)
        self.assertEqual(env["results"]["summary"]["total"]["cost"], "101000.00")
        self.assertEqual(env["results"]["summary"]["total"]["proceeds"], "150000.00")
        self.assertEqual(env["results"]["summary"]["total"]["expenses"], "500.00")


class MissingParamAndSecurityTests(unittest.TestCase):
    def test_deleting_any_param_fails_closed(self) -> None:
        base_params = MODEL.load_params(PARAMS_PATH)
        sample = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "asset_class": "LISTED_EQUITY",
            "lots": [{"id": "L1", "date": "2018-01-31", "quantity": "10", "unit_cost": "100.00", "expenses": "0.00", "fmv_2018_01_31": "150.00"}],
            "sales": [{"id": "S1", "date": "2025-07-01", "quantity": "10", "price": "200.00", "expenses": "0.00"}],
        }
        # Delete every key in legal, product_policy, and reading one by one
        for section in ("legal", "product_policy", "reading"):
            for key in list(base_params[section].keys()):
                if section == "legal" and key in (
                    "L_HOLDING_MONTHS_EQUITY_MF_UNITS",
                    "L_HOLDING_MONTHS_LISTED_UNITS",
                    "L_HOLDING_MONTHS_LISTED_OTHER_SECURITY",
                    "L_HOLDING_MONTHS_UNLISTED_SHARES",
                    "L_HOLDING_MONTHS_OTHER_UNITS_24M",
                ):
                    continue  # tested below via respective asset class
                mutated = copy.deepcopy(base_params)
                del mutated[section][key]
                arg = json.dumps(sample) if key == "PP_MAX_INPUT_BYTES" else sample
                if key == "PP_MAX_REPORTED_ERRORS":
                    err_doc = copy.deepcopy(sample)
                    err_doc["sales"][0]["quantity"] = "999"
                    arg = err_doc
                env = MODEL.run(arg, params=mutated)
                self.assertEqual(env["status"], "SCOPE_BLOCKED", f"deleting {section}.{key} did not fail closed")
                self.assertEqual(env["scope_blocked"][0]["code"], "MISSING_PARAMETER")

        # Also test deleting each asset class holding-month parameter when that asset class is used
        for ac_name, ac_spec in base_params["asset_classes"].items():
            mutated = copy.deepcopy(base_params)
            del mutated["legal"][ac_spec["holding_months_param"]]
            d = copy.deepcopy(sample)
            d["asset_class"] = ac_name
            d["lots"][0].pop("fmv_2018_01_31", None)
            env = MODEL.run(d, params=mutated)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")
            self.assertEqual(env["scope_blocked"][0]["code"], "MISSING_PARAMETER")

    def test_ast_no_floats_and_no_network_imports(self) -> None:
        tree = ast.parse(MODEL_PATH.read_text(encoding="utf-8"))
        banned = {"urllib", "http", "requests", "socket", "subprocess", "ftplib", "smtplib"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Unexpected float literal in reference_model.py: {node.value}")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], banned)
            if isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn(node.module.split(".")[0], banned)


class ContractAndAdapterTests(unittest.TestCase):
    def test_ici_0_1_contract_and_adapters(self) -> None:
        ici_dir = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1"
        ri_dir = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1"
        if not (ici_dir / "reference_model.py").is_file() or not (ri_dir / "examples" / "valid").is_dir():
            self.skipTest("Contract directories absent in isolated package run")
        ici = _load_module("lotmatch_ici_0_1_check", ici_dir / "reference_model.py")

        # Exercise >= 3 real valid ICI 0.1.0 examples & >= 3 real invalid ICI 0.1.0 examples
        valid_names = [
            "V01_standards_section5_skeleton.json",
            "V02_single_new_salary_12_lakh.json",
            "V10_dual_both_regimes.json",
        ]
        for vname in valid_names:
            tpl = json.loads((ici_dir / "examples" / "valid" / vname).read_text(encoding="utf-8"))
            empty_res = MODEL.run({"period": "FY2025-26", "act": "ITA_1961", "asset_class": "LISTED_EQUITY", "lots": [], "sales": []})
            out_ici = MODEL.to_ici_part(empty_res, template_ici=tpl)
            findings = [f for f in ici.validate(out_ici) if f["severity"] == "ERROR"]
            self.assertEqual(findings, [], f"ICI errors on {vname}: {findings}")

        invalid_names = [
            "I01_missing_heads.json",
            "I05_unknown_key.json",
            "I10_bucket_in_wrong_head.json",
        ]
        for iname in invalid_names:
            bad_doc = json.loads((ici_dir / "examples" / "invalid" / iname).read_text(encoding="utf-8"))
            findings = [f for f in ici.validate(bad_doc) if f["severity"] == "ERROR"]
            self.assertGreater(len(findings), 0)

        # Non-zero LOTMATCH result refuses direct ICI emission without CG_FY2526 classification
        nonzero_res = MODEL.run({
            "period": "FY2025-26", "act": "ITA_1961", "asset_class": "LISTED_EQUITY",
            "lots": [{"id": "L1", "date": "2024-01-01", "quantity": "10", "unit_cost": "100.00", "expenses": "0.00"}],
            "sales": [{"id": "S1", "date": "2025-07-01", "quantity": "10", "price": "150.00", "expenses": "0.00"}],
        })
        with self.assertRaises(MODEL.PackBlockError) as ctx:
            MODEL.to_ici_part(nonzero_res)
        self.assertEqual(ctx.exception.code, "CG_CLASSIFICATION_REQUIRED")

        # Real RETURN_INPUT_V1 examples through from_return_input -> run
        v01_ri = json.loads((ri_dir / "examples" / "valid" / "V01_zero_confirmed.json").read_text(encoding="utf-8"))
        env_v01 = MODEL.run(MODEL.from_return_input(v01_ri))
        self.assertEqual(env_v01["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(env_v01["results"]["summary"]["matched_count"], 0)

        v12_ri = json.loads((ri_dir / "examples" / "valid" / "V12_unmodelled_income_112a.json").read_text(encoding="utf-8"))
        env_v12 = MODEL.run(MODEL.from_return_input(v12_ri))
        self.assertEqual(env_v12["status"], "SCOPE_BLOCKED")
        self.assertEqual(env_v12["scope_blocked"][0]["code"], "CAPITAL_GAINS_LOT_INPUT_MISSING")


if __name__ == "__main__":
    unittest.main()
