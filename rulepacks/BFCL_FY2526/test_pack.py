"""Tests for BFCL_FY2526 (DRAFT_UNAPPROVED).

Includes hand-derived scenario verification, independent fractions.Fraction
oracle, 240 randomized property checks, permutation invariance, hostile-input
blocking, parameter fail-closed checks, AST no-float/no-network guard, and
ICI 0.1.0 / RETURN_INPUT_V1 adapter checks.
"""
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

BUCKETS = rm.ALL_GAIN_BUCKETS


def _frac_to_str(val: Fraction) -> str:
    # Exact paise integer check; all BFCL operations are add/sub of paise
    paise = int(val * 100)
    assert Fraction(paise, 100) == val
    return f"{Decimal(paise) / Decimal(100):.2f}"


def _oracle_bfcl(doc: dict, params: dict) -> dict:
    """Independent exact Fraction reference implementation of BFCL rules."""
    cf_years = int(params["L_BFCL_CARRY_FORWARD_YEARS"]["value"])
    requires_timely = bool(params["L_BFCL_REQUIRES_TIMELY_RETURN"]["value"])
    stcl_targets = set(params["L_BFCL_STCL_TARGET_BUCKETS"]["value"])
    ltcl_targets = set(params["L_BFCL_LTCL_TARGET_BUCKETS"]["value"])
    no_setoff = set(params["L_BFCL_NO_SETOFF_BUCKETS"]["value"])
    bucket_orders = params["P_BUCKET_ORDERS"]["value"]

    readings = dict(doc.get("readings") or {})
    rd_bel = readings.get("RD-BFCL-01", params["RD-BFCL-01"]["value"])
    rd_ord = readings.get("RD-BFCL-02", params["RD-BFCL-02"]["value"])
    rd_cross = readings.get("RD-BFCL-03", params["RD-BFCL-03"]["value"])

    cur_ay_start = int(params["P_CURRENT_ASSESSMENT_YEAR"]["value"][2:6])
    gains = {b: Fraction(Decimal(doc["current_year_gains"].get(b, "0.00"))) for b in BUCKETS}

    lots = []
    for lot in sorted(doc["brought_forward_losses"], key=lambda x: (int(x["loss_ay"][2:6]), x["loss_type"], x["id"])):
        ay_s = int(lot["loss_ay"][2:6])
        age = cur_ay_start - ay_s
        amt = Fraction(Decimal(lot["amount"]))
        tl = lot["filing_timeliness"]
        exp_prior = Fraction(0)
        forf = Fraction(0)
        avail = Fraction(0)
        rem_yrs = max(0, cf_years - age)
        if age > cf_years:
            exp_prior = amt
            rem_yrs = 0
        elif requires_timely and tl == "BELATED" and rd_bel == "DISALLOW_BELATED":
            forf = amt
            rem_yrs = 0
        else:
            avail = amt
        lots.append(
            {
                "id": lot["id"],
                "ay_s": ay_s,
                "ay": lot["loss_ay"],
                "type": lot["loss_type"],
                "avail": avail,
                "exp_prior": exp_prior,
                "forf": forf,
                "rem_yrs": rem_yrs,
            }
        )

    stcg_t = [b for b in bucket_orders[rd_ord]["STCG"] if b in stcl_targets and b not in no_setoff]
    ltcg_t_s = [b for b in bucket_orders[rd_ord]["LTCG"] if b in stcl_targets and b not in no_setoff]
    ltcg_t_l = [b for b in bucket_orders[rd_ord]["LTCG"] if b in ltcl_targets and b not in no_setoff]

    def _consume(rec: dict, targets: list[str]) -> Fraction:
        used_sum = Fraction(0)
        for b in targets:
            if rec["avail"] <= 0:
                break
            take = min(rec["avail"], gains[b])
            if take > 0:
                rec["avail"] -= take
                gains[b] -= take
                used_sum += take
        return used_sum

    stcl_used = Fraction(0)
    ltcl_used = Fraction(0)

    for rec in lots:
        if rec["type"] == "STCL":
            stcl_used += _consume(rec, stcg_t)

    if rd_cross == "RESTRICTED_LTCL_FIRST":
        for rec in lots:
            if rec["type"] == "LTCL":
                ltcl_used += _consume(rec, ltcg_t_l)
        for rec in lots:
            if rec["type"] == "STCL":
                stcl_used += _consume(rec, ltcg_t_s)
    else:
        for rec in sorted(lots, key=lambda r: (r["ay_s"], 0 if r["type"] == "LTCL" else 1, r["id"])):
            if rec["type"] == "LTCL":
                ltcl_used += _consume(rec, ltcg_t_l)
            else:
                stcl_used += _consume(rec, ltcg_t_s)

    exp_prior_t = sum((r["exp_prior"] for r in lots), Fraction(0))
    forf_t = sum((r["forf"] for r in lots), Fraction(0))
    exp_end_t = Fraction(0)
    cf_stcl = Fraction(0)
    cf_ltcl = Fraction(0)
    cf_by_ay: dict[str, Fraction] = {}

    for rec in lots:
        if rec["rem_yrs"] == 0:
            exp_end_t += rec["avail"]
        else:
            if rec["avail"] > 0:
                if rec["type"] == "STCL":
                    cf_stcl += rec["avail"]
                else:
                    cf_ltcl += rec["avail"]
                cf_by_ay[rec["ay"]] = cf_by_ay.get(rec["ay"], Fraction(0)) + rec["avail"]

    cy_l = doc.get("current_year_losses") or {}
    cy_tl = doc.get("current_year_return_on_time", "ON_TIME")
    for lt in ("STCL", "LTCL"):
        amt = Fraction(Decimal(cy_l.get(lt, "0.00")))
        if amt <= 0:
            continue
        if requires_timely and cy_tl == "BELATED" and rd_bel == "DISALLOW_BELATED":
            forf_t += amt
        else:
            if lt == "STCL":
                cf_stcl += amt
            else:
                cf_ltcl += amt
            cur_ay = params["P_CURRENT_ASSESSMENT_YEAR"]["value"]
            cf_by_ay[cur_ay] = cf_by_ay.get(cur_ay, Fraction(0)) + amt

    return {
        "after": {b: _frac_to_str(gains[b]) for b in BUCKETS},
        "bfcl_set_off_total": _frac_to_str(stcl_used + ltcl_used),
        "bf_stcl_used": _frac_to_str(stcl_used),
        "bf_ltcl_used": _frac_to_str(ltcl_used),
        "bf_loss_expired_before_current": _frac_to_str(exp_prior_t),
        "bf_loss_forfeited_belated": _frac_to_str(forf_t),
        "bf_loss_expired_end_of_current": _frac_to_str(exp_end_t),
        "carry_forward_stcl_total": _frac_to_str(cf_stcl),
        "carry_forward_ltcl_total": _frac_to_str(cf_ltcl),
        "carry_forward_out_total": _frac_to_str(cf_stcl + cf_ltcl),
        "cf_by_ay": {ay: _frac_to_str(v) for ay, v in cf_by_ay.items()},
    }


class ScenarioAndOracleTests(unittest.TestCase):
    def test_all_18_hand_derived_scenarios_and_oracle(self) -> None:
        params = rm.load_params()
        data = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["scenarios"]), 18)
        for sc in data["scenarios"]:
            res = rm.run(sc["input"], params=params)
            oracle = _oracle_bfcl(sc["input"], params)
            self.assertEqual(res["status"], sc["expected_status"], msg=sc["id"])
            self.assertFalse(any(res["claims"].values()), msg=sc["id"])
            if "expected_after" in sc:
                self.assertEqual(res["results"]["after_set_off"], sc["expected_after"], msg=sc["id"])
            for tk, tv in sc["expected_totals"].items():
                self.assertEqual(res["results"]["totals"][tk], tv, msg=f"{sc['id']}:{tk}")
            if "expected_cf_by_ay" in sc:
                got_cf = {k: v["total"] for k, v in res["results"]["carry_forward_by_ay"].items()}
                self.assertEqual(got_cf, sc["expected_cf_by_ay"], msg=sc["id"])
            # Cross-check independent Fraction oracle on all 18 scenarios
            self.assertEqual(res["results"]["after_set_off"], oracle["after"], msg=sc["id"])
            self.assertEqual(res["results"]["totals"]["bfcl_set_off_total"], oracle["bfcl_set_off_total"], msg=sc["id"])
            self.assertEqual(res["results"]["totals"]["carry_forward_out_total"], oracle["carry_forward_out_total"], msg=sc["id"])
            self.assertEqual(
                res["results"]["totals"]["bf_loss_expired_before_current"],
                oracle["bf_loss_expired_before_current"],
                msg=sc["id"],
            )
            self.assertEqual(
                res["results"]["totals"]["bf_loss_expired_end_of_current"],
                oracle["bf_loss_expired_end_of_current"],
                msg=sc["id"],
            )
            if sc["expect_alternative"]:
                self.assertIsNotNone(res["workings"]["alternative_total"], msg=sc["id"])
                self.assertIn(sc["expected_alt_key"], res["workings"]["alternative_total"], msg=sc["id"])
                self.assertTrue(any(w["code"] == "ORDER_DEPENDENT" for w in res["warnings"]), msg=sc["id"])
            else:
                self.assertIsNone(res["workings"]["alternative_total"], msg=sc["id"])
            if sc["id"] == "BF-12":
                self.assertTrue(any(w["code"] == "VDA_NOT_ELIGIBLE_FOR_BFCL_SETOFF" for w in res["warnings"]))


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
            self.assertTrue(len(res["scope_blocked"]) >= 1, msg=inf.name)


class PropertyAndOracleTests(unittest.TestCase):
    def test_240_random_cases_fraction_oracle_permutation_and_monotonicity(self) -> None:
        rng = random.Random(12345)
        params = rm.load_params()
        tl_choices = ("ON_TIME", "ON_TIME", "ON_TIME", "BELATED", "CONDONED_119_2B")
        ays = [f"AY{y}-{(y + 1) % 100:02d}" for y in range(2016, 2026)]

        for idx in range(240):
            gains = {}
            for b in BUCKETS:
                if rng.random() < 0.7:  # not money
                    gains[b] = f"{rng.randint(0, 500000)}.{rng.randint(0, 99):02d}"
            lots = []
            for j in range(rng.randint(0, 8)):
                lots.append(
                    {
                        "id": f"P{idx}_{j}",
                        "loss_ay": rng.choice(ays),
                        "loss_type": rng.choice(("STCL", "LTCL")),
                        "amount": f"{rng.randint(0, 250000)}.{rng.randint(0, 99):02d}",
                        "filing_timeliness": rng.choice(tl_choices),
                    }
                )
            doc: dict = {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "current_year_gains": gains,
                "brought_forward_losses": lots,
                "readings": {
                    "RD-BFCL-01": rng.choice(("DISALLOW_BELATED", "ALLOW_PROVISIONAL")),
                    "RD-BFCL-02": rng.choice(("TAX_RATE_DESCENDING", "LOWEST_RATE_FIRST")),
                    "RD-BFCL-03": rng.choice(("RESTRICTED_LTCL_FIRST", "OLDEST_AY_FIRST_FIFO")),
                },
            }
            if rng.random() < 0.35:  # not money
                doc["current_year_losses"] = {
                    "STCL": f"{rng.randint(0, 50000)}.{rng.randint(0, 99):02d}",
                    "LTCL": f"{rng.randint(0, 50000)}.{rng.randint(0, 99):02d}",
                }
                doc["current_year_return_on_time"] = rng.choice(tl_choices)

            res = rm.run(doc, params=params)
            self.assertEqual(res["status"], "CALCULATED_UNAPPROVED", msg=idx)
            oracle = _oracle_bfcl(doc, params)
            self.assertEqual(res["results"]["after_set_off"], oracle["after"], msg=idx)
            self.assertEqual(res["results"]["totals"]["bfcl_set_off_total"], oracle["bfcl_set_off_total"], msg=idx)
            self.assertEqual(res["results"]["totals"]["carry_forward_out_total"], oracle["carry_forward_out_total"], msg=idx)

            # VDA_115BBH invariant: never reduced
            self.assertEqual(res["results"]["after_set_off"]["VDA_115BBH"], gains.get("VDA_115BBH", "0.00"))

            # Non-negative outputs
            for v in res["results"]["after_set_off"].values():
                self.assertGreaterEqual(Decimal(v), Decimal("0.00"))

            # Permutation invariance: shuffled lots give exact same result
            shuffled = copy.deepcopy(doc)
            rng.shuffle(shuffled["brought_forward_losses"])
            res_shuf = rm.run(shuffled, params=params)
            self.assertEqual(res_shuf["results"]["after_set_off"], res["results"]["after_set_off"])
            self.assertEqual(res_shuf["results"]["totals"], res["results"]["totals"])
            self.assertEqual(res_shuf["results"]["carry_forward_by_ay"], res["results"]["carry_forward_by_ay"])

            # Monotonicity on extra eligible STCL added
            if idx % 4 == 0:
                more = copy.deepcopy(doc)
                more["brought_forward_losses"].append(
                    {
                        "id": "EXTRA_STCL",
                        "loss_ay": "AY2025-26",
                        "loss_type": "STCL",
                        "amount": "10000.00",
                        "filing_timeliness": "ON_TIME",
                    }
                )
                res_more = rm.run(more, params=params)
                self.assertLessEqual(
                    Decimal(res_more["results"]["totals"]["net_eligible_cg"]),
                    Decimal(res["results"]["totals"]["net_eligible_cg"]),
                )


class HostileAndParameterTests(unittest.TestCase):
    def _base(self) -> dict:
        return {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "current_year_gains": {"STCG_NORMAL": "10000.00"},
            "brought_forward_losses": [
                {"id": "H1", "loss_ay": "AY2024-25", "loss_type": "STCL", "amount": "5000.00", "filing_timeliness": "ON_TIME"}
            ],
        }

    def test_hostile_money_and_types_blocked(self) -> None:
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
            100,
        ]
        for bm in bad_money:
            d = self._base()
            d["current_year_gains"]["STCG_NORMAL"] = bm
            res = rm.run(d)
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=repr(bm))
            if bm == "-0.00":
                self.assertEqual(res["scope_blocked"][0]["code"], "NEGATIVE_ZERO")

        # Cyclic structure
        cyc = self._base()
        bad_cyc: list = []
        bad_cyc.append(bad_cyc)
        cyc["brought_forward_losses"] = bad_cyc
        self.assertEqual(rm.run(cyc)["status"], "SCOPE_BLOCKED")

        # Duplicate JSON key
        dup_json = '{"period":"FY2025-26","period":"FY2025-26","act":"ITA_1961","current_year_gains":{},"brought_forward_losses":[]}'
        res_dup = rm.run_json(dup_json)
        self.assertEqual(res_dup["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_dup["scope_blocked"][0]["code"], "DUPLICATE_KEY")

        # Invalid AY variants
        for bad_ay in ("AY2025-27", "FY2024-25", "2024-25", "AY2026-27", "AY2030-31"):
            d = self._base()
            d["brought_forward_losses"][0]["loss_ay"] = bad_ay
            self.assertEqual(rm.run(d)["status"], "SCOPE_BLOCKED", msg=bad_ay)

    def test_deleting_any_param_fails_closed(self) -> None:
        base_params = rm.load_params()
        doc = self._base()
        for key in list(base_params.keys()):
            mutated = copy.deepcopy(base_params)
            del mutated[key]
            res = rm.run(doc, params=mutated)
            self.assertEqual(res["status"], "SCOPE_BLOCKED", msg=key)
            self.assertEqual(res["scope_blocked"][0]["code"], "MISSING_PARAMETER", msg=key)

    def test_custom_params_strictly_honored(self) -> None:
        # Shrink carry-forward window to 3 AYs -> AY2022-23 (age 4 > 3) expires
        p_window = rm.load_params()
        p_window["L_BFCL_CARRY_FORWARD_YEARS"]["value"] = 3
        doc_w = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "current_year_gains": {"STCG_NORMAL": "10000.00"},
            "brought_forward_losses": [
                {"id": "W1", "loss_ay": "AY2022-23", "loss_type": "STCL", "amount": "10000.00", "filing_timeliness": "ON_TIME"}
            ],
        }
        r_w = rm.run(doc_w, params=p_window)
        self.assertEqual(r_w["results"]["totals"]["bf_loss_expired_before_current"], "10000.00")

        # Disable timely return condition -> BELATED lot allowed even under DISALLOW_BELATED
        p_tl = rm.load_params()
        p_tl["L_BFCL_REQUIRES_TIMELY_RETURN"]["value"] = False
        doc_tl = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "current_year_gains": {"STCG_NORMAL": "10000.00"},
            "brought_forward_losses": [
                {"id": "T1", "loss_ay": "AY2024-25", "loss_type": "STCL", "amount": "10000.00", "filing_timeliness": "BELATED"}
            ],
        }
        self.assertEqual(rm.run(doc_tl, params=p_tl)["results"]["totals"]["bfcl_set_off_total"], "10000.00")

        # Restrict LTCL targets to LTCG_112A only -> LTCG_112_NO_INDEX skipped
        p_lt = rm.load_params()
        p_lt["L_BFCL_LTCL_TARGET_BUCKETS"]["value"] = ["LTCG_112A"]
        doc_lt = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "current_year_gains": {"LTCG_112_NO_INDEX": "50000.00"},
            "brought_forward_losses": [
                {"id": "LT1", "loss_ay": "AY2024-25", "loss_type": "LTCL", "amount": "50000.00", "filing_timeliness": "ON_TIME"}
            ],
        }
        self.assertEqual(rm.run(doc_lt, params=p_lt)["results"]["totals"]["bfcl_set_off_total"], "0.00")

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
        local_ri_ok = {
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1990-01-01"},
            "screening": {"brought_forward_losses": False},
        }
        res_ok = rm.run(rm.from_return_input(local_ri_ok))
        self.assertEqual(res_ok["status"], "CALCULATED_UNAPPROVED")

        local_ri_bf = copy.deepcopy(local_ri_ok)
        local_ri_bf["screening"]["brought_forward_losses"] = True
        res_blk = rm.run(rm.from_return_input(local_ri_bf))
        self.assertEqual(res_blk["status"], "SCOPE_BLOCKED")
        self.assertEqual(res_blk["scope_blocked"][0]["code"], "BROUGHT_FORWARD_LEDGER_MISSING")

        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "current_year_gains": {"STCG_111A": "120000.00"},
                "brought_forward_losses": [
                    {"id": "A1", "loss_ay": "AY2024-25", "loss_type": "STCL", "amount": "40000.00", "filing_timeliness": "ON_TIME"},
                ],
            }
        )
        frag = rm.to_ici_part(sample_res)
        self.assertEqual(frag["capital_gains"]["special"], [{"bucket": "STCG_111A", "amount": "80000.00"}])
        self.assertEqual(frag["set_off"]["applied"], {"BF_STCL_USED": "40000.00"})

    @unittest.skipUnless(CONTRACTS_AVAILABLE, "_contracts not present outside monorepo checkout")
    def test_ici_0_1_and_return_input_adapters(self) -> None:
        spec = importlib.util.spec_from_file_location("ici_0_1_ref", str(ICI_SPEC_DIR / "reference_model.py"))
        assert spec and spec.loader
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        # 1. RETURN_INPUT_V1 positive and BFCL-screening cases
        ri_files = sorted(RI_EXAMPLES_DIR.glob("*.json"))
        self.assertGreaterEqual(len(ri_files), 1)
        for rf in ri_files:
            ri_doc = json.loads(rf.read_text(encoding="utf-8"))
            bf_in = rm.from_return_input(ri_doc)
            res = rm.run(bf_in)
            if ri_doc.get("period", {}).get("act") != "ITA_1961":
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
            elif ri_doc.get("screening", {}).get("brought_forward_losses"):
                self.assertEqual(res["status"], "SCOPE_BLOCKED")
                self.assertEqual(res["scope_blocked"][0]["code"], "BROUGHT_FORWARD_LEDGER_MISSING")
            else:
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

        # 2. Explicit local test double flagging brought_forward_losses
        ri_bf = json.loads(ri_files[0].read_text(encoding="utf-8"))
        ri_bf["screening"]["brought_forward_losses"] = True
        bf_blocked = rm.run(rm.from_return_input(ri_bf))
        self.assertEqual(bf_blocked["status"], "SCOPE_BLOCKED")
        self.assertEqual(bf_blocked["scope_blocked"][0]["code"], "BROUGHT_FORWARD_LEDGER_MISSING")

        # 3. Validate to_ici_part against real SINGLE and DUAL ICI 0.1.0 examples
        ici_single = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V02_single_new_salary_12_lakh.json").read_text(encoding="utf-8"))
        ici_dual = json.loads((ICI_SPEC_DIR / "examples" / "valid" / "V10_dual_both_regimes.json").read_text(encoding="utf-8"))
        sample_res = rm.run(
            {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "current_year_gains": {"STCG_111A": "120000.00", "LTCG_112_NO_INDEX": "50000.00"},
                "brought_forward_losses": [
                    {"id": "A1", "loss_ay": "AY2024-25", "loss_type": "STCL", "amount": "40000.00", "filing_timeliness": "ON_TIME"},
                    {"id": "A2", "loss_ay": "AY2024-25", "loss_type": "LTCL", "amount": "70000.00", "filing_timeliness": "ON_TIME"},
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
