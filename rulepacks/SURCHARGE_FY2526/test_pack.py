"""Comprehensive verification suite for SURCHARGE_FY2526 (DRAFT_UNAPPROVED)."""

from __future__ import annotations

import ast
import copy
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
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as rm  # noqa: E402

MONEY_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")
CAPPED_BUCKETS = {"STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "DIVIDEND"}
UNCAPPED_BUCKETS = {"VDA_115BBH", "WINNINGS_115BB"}
RATES_SPEC = {
    "STCG_111A": Fraction(1, 5),
    "LTCG_112A": Fraction(1, 8),
    "LTCG_112_NO_INDEX": Fraction(1, 8),
    "LTCG_112_INDEXED_OPTION": Fraction(1, 5),
    "VDA_115BBH": Fraction(3, 10),
    "WINNINGS_115BB": Fraction(3, 10),
    "DIVIDEND": Fraction(3, 10),
}


def _frac_round_half_up_2dp(f: Fraction) -> Decimal:
    scaled = f.numerator * 100
    q, r = divmod(scaled, f.denominator)
    if 2 * r >= f.denominator:
        q += 1
    return (Decimal(q) / Decimal(100)).quantize(Decimal("0.01"))


def _frac_floor_2dp(f: Fraction) -> Decimal:
    q = (f.numerator * 100) // f.denominator
    return (Decimal(q) / Decimal(100)).quantize(Decimal("0.01"))


def _slab_normal_tax_exact(income: Fraction, regime: str) -> Fraction:
    """Exact statutory slab tax function (post-24L/10L 30%) used to build realistic grids."""
    if income <= 0:
        return Fraction(0)
    if regime == "NEW":
        slabs = [
            (Fraction(0), Fraction(400000), Fraction(0)),
            (Fraction(400000), Fraction(800000), Fraction(5, 100)),
            (Fraction(800000), Fraction(1200000), Fraction(10, 100)),
            (Fraction(1200000), Fraction(1600000), Fraction(15, 100)),
            (Fraction(1600000), Fraction(2000000), Fraction(20, 100)),
            (Fraction(2000000), Fraction(2400000), Fraction(25, 100)),
            (Fraction(2400000), None, Fraction(30, 100)),
        ]
    else:
        slabs = [
            (Fraction(0), Fraction(250000), Fraction(0)),
            (Fraction(250000), Fraction(500000), Fraction(5, 100)),
            (Fraction(500000), Fraction(1000000), Fraction(20, 100)),
            (Fraction(1000000), None, Fraction(30, 100)),
        ]
    tax = Fraction(0)
    for lo, hi, rt in slabs:
        if income <= lo:
            break
        top = income if hi is None else min(income, hi)
        if top > lo:
            tax += (top - lo) * rt
    return tax


def _oracle_surcharge_exact(
    regime: str,
    ti: Fraction,
    normal_tax: Fraction,
    special_taxes: dict[str, Fraction],
    capped_15_inc: Fraction | None = None,
    tax_thresholds: dict[Fraction, tuple[Fraction, Fraction]] | None = None,
    rd_01: str = "ESTIMATE_CAPPED_INCOME_FROM_TAX",
    rd_02: str = "NORMAL_ON_TOP",
) -> dict[str, Decimal]:
    """Independent Fraction-based surcharge oracle implementing Finance Act First Schedule."""
    uncapped_spec = sum((special_taxes.get(k, Fraction(0)) for k in UNCAPPED_BUCKETS), Fraction(0))
    capped_tax = sum((special_taxes.get(k, Fraction(0)) for k in CAPPED_BUCKETS), Fraction(0))
    uncapped_tax = normal_tax + uncapped_spec
    basic_tax = uncapped_tax + capped_tax

    def _band_rate(inc: Fraction) -> Fraction:
        if inc <= Fraction(5000000):
            return Fraction(0)
        if inc <= Fraction(10000000):
            return Fraction(10, 100)
        if inc <= Fraction(20000000):
            return Fraction(15, 100)
        if regime == "NEW" or inc <= Fraction(50000000):
            return Fraction(25, 100)
        return Fraction(37, 100)

    def _eval(
        t_inc: Fraction,
        u_tax: Fraction,
        c_tax: Fraction,
        n_tax: Fraction,
        s_map: dict[str, Fraction],
        c_inc_opt: Fraction | None,
    ) -> tuple[Fraction, Fraction, Fraction | None]:
        # Returns (payable_exact, surcharge_exact, max_allowed_cap_exact)
        if c_inc_opt is not None:
            eff_c = c_inc_opt
        elif c_tax == 0 or rd_01 == "USE_TOTAL_INCOME_THRESHOLD":
            eff_c = Fraction(0)
        else:
            est = sum(
                (s_map.get(b, Fraction(0)) / RATES_SPEC[b] for b in CAPPED_BUCKETS if s_map.get(b, Fraction(0)) > 0),
                Fraction(0),
            )
            eff_c = min(t_inc, est)

        b_rate = _band_rate(t_inc)
        c_rate = min(b_rate, Fraction(15, 100))
        excl = max(Fraction(0), t_inc - eff_c)
        if b_rate <= Fraction(15, 100):
            u_rate = b_rate
        elif regime == "NEW":
            u_rate = Fraction(25, 100) if excl > Fraction(20000000) else Fraction(15, 100)
        else:
            if b_rate == Fraction(37, 100):
                if excl > Fraction(50000000):
                    u_rate = Fraction(37, 100)
                elif excl > Fraction(20000000):
                    u_rate = Fraction(25, 100)
                else:
                    u_rate = Fraction(15, 100)
            else:
                u_rate = Fraction(25, 100) if excl > Fraction(20000000) else Fraction(15, 100)

        raw_sur = u_tax * u_rate + c_tax * c_rate
        raw_pay = u_tax + c_tax + raw_sur
        if raw_sur == 0:
            return u_tax + c_tax, Fraction(0), None

        thresholds = [Fraction(5000000), Fraction(10000000), Fraction(20000000)]
        if regime == "OLD":
            thresholds.append(Fraction(50000000))

        def _peel_state(excess: Fraction, curr_s: dict[str, Fraction], curr_n: Fraction) -> tuple[Fraction, Fraction, Fraction | None]:
            r_need = excess
            n_left = curr_n
            s_left = dict(curr_s)
            peel_order = [
                "VDA_115BBH",
                "WINNINGS_115BB",
                "STCG_111A",
                "LTCG_112_INDEXED_OPTION",
                "LTCG_112_NO_INDEX",
                "LTCG_112A",
                "DIVIDEND",
            ]

            def peel_n(need: Fraction) -> Fraction:
                nonlocal n_left
                if need <= 0 or n_left <= 0:
                    return need
                take = min(need, n_left / Fraction(3, 10))
                n_left -= take * Fraction(3, 10)
                return need - take

            def peel_s(need: Fraction) -> Fraction:
                for b in peel_order:
                    if need <= 0:
                        break
                    val = s_left.get(b, Fraction(0))
                    if val <= 0:
                        continue
                    take = min(need, val / RATES_SPEC[b])
                    s_left[b] = val - take * RATES_SPEC[b]
                    need -= take
                return need

            if rd_02 == "NORMAL_ON_TOP":
                r_need = peel_n(r_need)
                if r_need > 0:
                    peel_s(r_need)
            else:
                r_need = peel_s(r_need)
                if r_need > 0:
                    peel_n(r_need)

            u_b = n_left + sum((s_left.get(k, Fraction(0)) for k in UNCAPPED_BUCKETS), Fraction(0))
            c_b = sum((s_left.get(k, Fraction(0)) for k in CAPPED_BUCKETS), Fraction(0))
            c_inc_b = None
            if c_inc_opt is not None:
                peeled_c = sum(
                    ((curr_s.get(k, Fraction(0)) - s_left.get(k, Fraction(0))) / RATES_SPEC[k] for k in CAPPED_BUCKETS),
                    Fraction(0),
                )
                c_inc_b = max(Fraction(0), c_inc_opt - peeled_c)
            return u_b, c_b, c_inc_b

        ceilings: list[Fraction] = []
        for thr in thresholds:
            if t_inc <= thr:
                continue
            ex = t_inc - thr
            if tax_thresholds and thr in tax_thresholds:
                bu, bc = tax_thresholds[thr]
                b_pay, _, _ = _eval(thr, bu, bc, bu, {"LTCG_112A": bc} if bc > 0 else {}, min(thr, eff_c) if c_inc_opt is not None else None)
            else:
                bu, bc, bc_inc = _peel_state(ex, s_map, n_tax)
                # Build synthetic boundary normal/special dict matching _peel_state
                b_spec = {"LTCG_112A": bc} if bc > 0 else {}
                b_norm = min(n_tax, bu)
                if bu > b_norm:
                    b_spec["VDA_115BBH"] = bu - b_norm
                b_pay, _, _ = _eval(thr, bu, bc, b_norm, b_spec, bc_inc)
            ceilings.append(b_pay + ex)

        if eff_c > 0 and u_rate > Fraction(15, 100) and not tax_thresholds:
            for b_e in thresholds:
                if b_e >= Fraction(20000000) and excl > b_e:
                    ex_e = excl - b_e
                    u_only = {k: s_map[k] for k in UNCAPPED_BUCKETS if k in s_map}
                    bu, _, _ = _peel_state(ex_e, u_only, n_tax)
                    b_spec = {k: s_map[k] for k in CAPPED_BUCKETS if s_map.get(k, Fraction(0)) > 0}
                    b_norm = min(n_tax, bu)
                    if bu > b_norm:
                        b_spec["VDA_115BBH"] = bu - b_norm
                    b_pay_e, _, _ = _eval(b_e + eff_c, bu, c_tax, b_norm, b_spec, eff_c)
                    ceilings.append(b_pay_e + ex_e)

        best_cap = min(ceilings) if ceilings else None
        if best_cap is not None and raw_pay > best_cap:
            sur_final = max(Fraction(0), best_cap - (u_tax + c_tax))
            return u_tax + c_tax + sur_final, sur_final, best_cap
        return raw_pay, raw_sur, best_cap

    pay_ex, sur_ex, cap_ex = _eval(ti, uncapped_tax, capped_tax, normal_tax, special_taxes, capped_15_inc)
    basic_dec = _frac_round_half_up_2dp(basic_tax)
    raw_sur_dec = _frac_round_half_up_2dp(uncapped_tax * (Fraction(0) if sur_ex == 0 and basic_tax == 0 else Fraction(0)))  # unused
    sur_dec = _frac_round_half_up_2dp(sur_ex)
    if cap_ex is not None and (pay_ex < basic_tax + _eval_raw(regime, ti, normal_tax, special_taxes, capped_15_inc, rd_01)):
        max_floor = _frac_floor_2dp(cap_ex)
        sur_dec = min(sur_dec, max(Decimal("0.00"), max_floor - basic_dec))
    return {"basic_tax": basic_dec, "surcharge_amount": sur_dec, "tax_plus_surcharge": basic_dec + sur_dec}


def _eval_raw(regime: str, ti: Fraction, normal_tax: Fraction, special_taxes: dict[str, Fraction], capped_inc: Fraction | None, rd_01: str) -> Fraction:
    uncapped_spec = sum((special_taxes.get(k, Fraction(0)) for k in UNCAPPED_BUCKETS), Fraction(0))
    capped_tax = sum((special_taxes.get(k, Fraction(0)) for k in CAPPED_BUCKETS), Fraction(0))
    uncapped_tax = normal_tax + uncapped_spec
    if capped_inc is not None:
        eff_c = capped_inc
    elif capped_tax == 0 or rd_01 == "USE_TOTAL_INCOME_THRESHOLD":
        eff_c = Fraction(0)
    else:
        eff_c = min(ti, sum((special_taxes.get(b, Fraction(0)) / RATES_SPEC[b] for b in CAPPED_BUCKETS if special_taxes.get(b, Fraction(0)) > 0), Fraction(0)))
    excl = max(Fraction(0), ti - eff_c)
    if ti <= Fraction(5000000):
        b_rate = Fraction(0)
    elif ti <= Fraction(10000000):
        b_rate = Fraction(10, 100)
    elif ti <= Fraction(20000000):
        b_rate = Fraction(15, 100)
    elif regime == "NEW" or ti <= Fraction(50000000):
        b_rate = Fraction(25, 100)
    else:
        b_rate = Fraction(37, 100)
    c_rate = min(b_rate, Fraction(15, 100))
    if b_rate <= Fraction(15, 100):
        u_rate = b_rate
    elif regime == "NEW":
        u_rate = Fraction(25, 100) if excl > Fraction(20000000) else Fraction(15, 100)
    else:
        u_rate = Fraction(37, 100) if excl > Fraction(50000000) else (Fraction(25, 100) if excl > Fraction(20000000) else Fraction(15, 100))
    return uncapped_tax * u_rate + capped_tax * c_rate


def _assert_valid_envelope(tc: unittest.TestCase, env: dict) -> None:
    for key in ("pack_id", "pack_version", "status", "draft_label", "period", "act", "reason_codes", "claims", "results"):
        tc.assertIn(key, env)
    tc.assertEqual(env["draft_label"], "DRAFT_UNAPPROVED")
    tc.assertIn(env["status"], {"CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"})
    claims = env["claims"]
    tc.assertIsInstance(claims, dict)
    for k, v in claims.items():
        tc.assertFalse(v, f"Claim flag {k} must stay False")
    if env["status"] == "CALCULATED_UNAPPROVED":
        res = env["results"]
        for mf in (
            "total_income",
            "normal_rate_tax",
            "uncapped_tax",
            "capped_15_tax",
            "total_basic_tax",
            "surcharge_before_relief",
            "marginal_relief",
            "surcharge_amount",
            "tax_plus_surcharge",
        ):
            tc.assertRegex(res[mf], MONEY_RE)


class TestSurchargeFY2526(unittest.TestCase):
    def test_hand_derived_scenarios_and_fraction_oracle(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
        self.assertGreaterEqual(len(scenarios), 25)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                inp = sc["input"]
                res = rm.run(inp)
                _assert_valid_envelope(self, res)
                exp = sc["expected"]
                self.assertEqual(res["status"], exp["status"])
                self.assertEqual(res["order_dependent"], exp["order_dependent"])
                if "alternative_total" in exp:
                    self.assertEqual(res["alternative_total"], exp["alternative_total"])
                r = res["results"]
                self.assertEqual(r["surcharge_amount"], exp["surcharge_amount"])
                if "marginal_relief" in exp:
                    self.assertEqual(r["marginal_relief"], exp["marginal_relief"])
                if "tax_plus_surcharge" in exp:
                    self.assertEqual(r["tax_plus_surcharge"], exp["tax_plus_surcharge"])

                # Compare against independent Fraction oracle
                spec_f = {k: Fraction(Decimal(v)) for k, v in inp["special_rate_tax_by_bucket"].items()}
                c_inc_f = Fraction(Decimal(inp["capped_15_income"])) if "capped_15_income" in inp else None
                t_thr = (
                    {
                        Fraction(Decimal(k)): (Fraction(Decimal(v["uncapped_tax"])), Fraction(Decimal(v["capped_15_tax"])))
                        for k, v in inp["tax_at_thresholds"].items()
                    }
                    if "tax_at_thresholds" in inp
                    else None
                )
                ora = _oracle_surcharge_exact(
                    inp["regime"],
                    Fraction(Decimal(inp["total_income"])),
                    Fraction(Decimal(inp["normal_rate_tax"])),
                    spec_f,
                    c_inc_f,
                    t_thr,
                )
                self.assertEqual(Decimal(r["surcharge_amount"]), ora["surcharge_amount"])
                self.assertEqual(Decimal(r["tax_plus_surcharge"]), ora["tax_plus_surcharge"])

    def test_valid_and_invalid_examples(self) -> None:
        vdir = PACK_DIR / "examples" / "valid"
        idir = PACK_DIR / "examples" / "invalid"
        vfiles = sorted(vdir.glob("*.input.json"))
        ifiles = sorted(idir.glob("*.input.json"))
        self.assertGreaterEqual(len(vfiles), 12)
        self.assertGreaterEqual(len(ifiles), 12)

        for vf in vfiles:
            with self.subTest(valid=vf.name):
                exp = json.loads(vf.with_name(vf.name.replace(".input.json", ".output.json")).read_text(encoding="utf-8"))
                out = rm.run_json(vf.read_text(encoding="utf-8"))
                _assert_valid_envelope(self, out)
                self.assertEqual(out["status"], exp["status"])
                self.assertEqual(out["results"]["surcharge_amount"], exp["surcharge_amount"])
                self.assertEqual(out["results"]["tax_plus_surcharge"], exp["tax_plus_surcharge"])

        for inf in ifiles:
            with self.subTest(invalid=inf.name):
                exp = json.loads(inf.with_name(inf.name.replace(".input.json", ".output.json")).read_text(encoding="utf-8"))
                out = rm.run_json(inf.read_text(encoding="utf-8"))
                _assert_valid_envelope(self, out)
                self.assertEqual(out["status"], "SCOPE_BLOCKED")
                self.assertIn(exp["violates_rule"], out["reason_codes"])

    def test_monotonicity_grid_over_5500_incomes_both_regimes(self) -> None:
        """Property test: total tax + surcharge is strictly non-decreasing across >= 5,500 income grid points."""
        params = rm.load_params()
        grid: list[int] = []  # in paise!
        # Dense around every statutory threshold (50L, 1Cr, 2Cr, 5Cr): +- 200 rupees + fine paise steps
        for b_inr in (5000000, 10000000, 20000000, 50000000):
            base_p = b_inr * 100
            for delta in range(-25, 26):  # every 1 paisa across boundary!
                grid.append(base_p + delta)
            for step in range(1, 350):  # every 10 INR across MR window (3,500 INR above boundary)
                grid.append(base_p + step * 1000)
        # Coarse steps across 0..7.5Cr (~1,500 points per regime)
        for rs in range(0, 75000001, 50000):
            grid.append(rs * 100)
        grid = sorted(set(p for p in grid if p >= 0))
        self.assertGreaterEqual(len(grid) * 2, 5500)

        checked = 0
        for regime in ("NEW", "OLD"):
            prev_pay = Decimal("-1.00")
            for p in grid:
                ti_frac = Fraction(p, 100)
                ti_dec = (Decimal(p) / Decimal(100)).quantize(Decimal("0.01"))
                norm_dec = _frac_round_half_up_2dp(_slab_normal_tax_exact(ti_frac, regime))
                doc = {
                    "period": "FY2025-26",
                    "act": "ITA_1961",
                    "regime": regime,
                    "total_income": f"{ti_dec:.2f}",
                    "normal_rate_tax": f"{norm_dec:.2f}",
                    "special_rate_tax_by_bucket": {},
                }
                res = rm.run(doc, params=params)
                self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
                pay = Decimal(res["results"]["tax_plus_surcharge"])
                self.assertGreaterEqual(pay, prev_pay, f"Monotonicity broken in {regime} at TI={ti_dec}")
                if res["results"]["boundary_check"] is not None:
                    self.assertTrue(res["results"]["boundary_check"]["non_exceedance_verified"])
                prev_pay = pay
                checked += 1
        self.assertGreaterEqual(checked, 5500)

    def test_mixed_proviso_monotonicity_and_randomized_properties(self) -> None:
        """Random seed 12345 (>= 250 cases per property): oracle match, bounds, permutation invariance, 15% cap."""
        params = rm.load_params()
        rng = random.Random(12345)

        # Mixed normal + fixed 50L LTCG_112A across uncapped 2Cr threshold (sorted strictly increasing!)
        prev_mix = Decimal("-1.00")
        deltas_p = sorted(set([d * 100 for d in range(-5000, 10001, 100)] + list(range(-5, 6))))
        for dp in deltas_p:
            norm_frac = Fraction(20000000 * 100 + dp, 100)
            tot_frac = norm_frac + Fraction(5000000)
            doc = {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "regime": "NEW",
                "total_income": f"{_frac_round_half_up_2dp(tot_frac):.2f}",
                "normal_rate_tax": f"{_frac_round_half_up_2dp(_slab_normal_tax_exact(norm_frac, 'NEW')):.2f}",
                "special_rate_tax_by_bucket": {"LTCG_112A": "625000.00"},
                "capped_15_income": "5000000.00",
            }
            out = rm.run(doc, params=params)
            pay = Decimal(out["results"]["tax_plus_surcharge"])
            self.assertGreaterEqual(pay, prev_mix)
            prev_mix = pay

        # Randomized oracle & algebraic property verification (260 cases)
        for _ in range(260):
            regime = rng.choice(["NEW", "OLD"])
            band_pick = rng.choice([4500000, 5000500, 7500000, 10002000, 15000000, 20005000, 45000000, 50003000, 62000000])
            jitter = rng.randint(-5000, 25000)
            ti_rs = max(100000, band_pick + jitter)
            share_cap = Fraction(rng.randint(0, 60), 100)
            share_unc_spec = Fraction(rng.randint(0, 20), 100)
            ti_f = Fraction(ti_rs, 1)
            cap_inc = (ti_f * share_cap).limit_denominator(1)
            vda_inc = (ti_f * share_unc_spec).limit_denominator(1)
            norm_inc = ti_f - cap_inc - vda_inc

            norm_tax = _slab_normal_tax_exact(norm_inc, regime)
            stcg_tax = cap_inc * Fraction(1, 5)
            vda_tax = vda_inc * Fraction(3, 10)
            spec_dec_map = {}
            spec_frac_map = {}
            if stcg_tax > 0:
                spec_dec_map["STCG_111A"] = f"{_frac_round_half_up_2dp(stcg_tax):.2f}"
                spec_frac_map["STCG_111A"] = Fraction(Decimal(spec_dec_map["STCG_111A"]))
            if vda_tax > 0:
                spec_dec_map["VDA_115BBH"] = f"{_frac_round_half_up_2dp(vda_tax):.2f}"
                spec_frac_map["VDA_115BBH"] = Fraction(Decimal(spec_dec_map["VDA_115BBH"]))

            doc = {
                "period": "FY2025-26",
                "act": "ITA_1961",
                "regime": regime,
                "total_income": f"{_frac_round_half_up_2dp(ti_f):.2f}",
                "normal_rate_tax": f"{_frac_round_half_up_2dp(norm_tax):.2f}",
                "special_rate_tax_by_bucket": spec_dec_map,
                "capped_15_income": f"{_frac_round_half_up_2dp(cap_inc):.2f}",
            }
            out1 = rm.run(doc, params=params)
            # Reversed dict key insertion order -> identical deterministic output
            rev_doc = dict(doc)
            rev_doc["special_rate_tax_by_bucket"] = dict(reversed(list(spec_dec_map.items())))
            out2 = rm.run(rev_doc, params=params)
            self.assertEqual(out1, out2)

            r1 = out1["results"]
            ora = _oracle_surcharge_exact(
                regime,
                Fraction(Decimal(doc["total_income"])),
                Fraction(Decimal(doc["normal_rate_tax"])),
                spec_frac_map,
                Fraction(Decimal(doc["capped_15_income"])),
            )
            self.assertEqual(Decimal(r1["surcharge_amount"]), ora["surcharge_amount"])
            self.assertEqual(Decimal(r1["tax_plus_surcharge"]), ora["tax_plus_surcharge"])
            self.assertGreaterEqual(Decimal(r1["surcharge_amount"]), Decimal("0.00"))
            self.assertLessEqual(Decimal(r1["surcharge_amount"]), Decimal(r1["surcharge_before_relief"]))
            self.assertLessEqual(Decimal(r1["capped_15_rate_applied"]), Decimal("0.15"))
            self.assertEqual(
                Decimal(r1["marginal_relief"]),
                Decimal(r1["surcharge_before_relief"]) - Decimal(r1["surcharge_amount"]),
            )
            if regime == "NEW":
                self.assertLessEqual(Decimal(r1["uncapped_rate_applied"]), Decimal("0.25"))

    def test_hostile_inputs_fail_closed(self) -> None:
        base = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "regime": "NEW",
            "total_income": "6000000.00",
            "normal_rate_tax": "1380000.00",
            "special_rate_tax_by_bucket": {},
        }
        bad_moneys = [
            "1.00\n",
            "10000000.00\n",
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
            "-100.00",
            "9999999999999.999",
            "10000000000000.00",
        ]
        for bm in bad_moneys:
            doc = dict(base, total_income=bm)
            res = rm.run(doc)
            self.assertEqual(res["status"], "SCOPE_BLOCKED", f"Accepted hostile total_income={bm!r}")

        for raw in (
            "",
            "[]",
            '{"a": NaN}',
            '{"a": Infinity}',
            '{"period":"FY2025-26","period":"FY2025-26"}',
            '{"period":"FY2025-26","act":"ITA_1961","regime":"NEW","total_income":10.5,"normal_rate_tax":"0.00","special_rate_tax_by_bucket":{}}',
            "{" * 20 + '"k":"v"' + "}" * 20,
        ):
            res = rm.run_json(raw)
            self.assertEqual(res["status"], "SCOPE_BLOCKED")

        # Unknown taxpayer keys & unsupported taxpayer type
        self.assertEqual(
            rm.run({**base, "taxpayer": {"taxpayer_type": "HUF"}})["status"],
            "SCOPE_BLOCKED",
        )
        self.assertEqual(
            rm.run({**base, "taxpayer": {"taxpayer_type": "INDIVIDUAL", "bad": 1}})["status"],
            "SCOPE_BLOCKED",
        )

    def test_missing_and_custom_params_and_no_float_ast(self) -> None:
        base_params = rm.load_params()
        base_doc = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "regime": "NEW",
            "total_income": "60000000.00",
            "normal_rate_tax": "17580000.00",
            "special_rate_tax_by_bucket": {},
        }
        for key in list(base_params["parameters"].keys()):
            broken = copy.deepcopy(base_params)
            del broken["parameters"][key]
            out = rm.run(base_doc, params=broken)
            self.assertEqual(out["status"], "SCOPE_BLOCKED", f"Deleting {key} did not fail closed")
            self.assertIn("MISSING_PARAMETER", out["reason_codes"])

        # Custom params override proves config-driven behavior (change L_NEW_SURCHARGE_MAX_RATE -> 0.20)
        custom = copy.deepcopy(base_params)
        custom["parameters"]["L_NEW_SURCHARGE_MAX_RATE"]["value"] = "0.20"
        out_custom = rm.run(base_doc, params=custom)
        self.assertEqual(out_custom["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out_custom["results"]["band_rate"], "0.20")
        self.assertEqual(out_custom["results"]["uncapped_rate_applied"], "0.20")

        # Recursive boundary marginal relief composition test (tight custom thresholds: 50L -> 50.01L)
        nested_params = copy.deepcopy(base_params)
        nested_params["parameters"]["L_SURCHARGE_BANDS_BY_REGIME"]["value"]["NEW"] = [
            {"lower": "0.00", "upper": "5000000.00", "rate": "0.00"},
            {"lower": "5000000.00", "upper": "5001000.00", "rate": "0.10"},
            {"lower": "5001000.00", "upper": None, "rate": "0.20"},
        ]
        nested_doc = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "regime": "NEW",
            "total_income": "5002000.00",
            "normal_rate_tax": "1080600.00",
            "special_rate_tax_by_bucket": {},
        }
        out_nested = rm.run(nested_doc, params=nested_params)
        self.assertEqual(out_nested["status"], "CALCULATED_UNAPPROVED")
        # At 50L: 1080000; at 50,01,000 capped at 1081000 (not 1080300*1.1); at 50,02,000 capped at 1082000 -> surcharge=1400.00
        self.assertEqual(out_nested["results"]["surcharge_amount"], "1400.00")
        self.assertEqual(out_nested["results"]["tax_plus_surcharge"], "1082000.00")

        # AST check: ZERO float constants or float() calls anywhere in reference_model.py
        tree = ast.parse((PACK_DIR / "reference_model.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Found forbidden float literal {node.value!r} in reference_model.py")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                self.fail("Found forbidden float() call in reference_model.py")

    def test_adapters_and_ici_contract(self) -> None:
        ici_dir = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1"
        ri_dir = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1"

        # Standalone adapter contract checks (run identically inside isolated fresh zip dir)
        local_ri = {
            "return_input_version": "1.0",
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "2000-10-15"},
            "regime": "NEW",
        }
        adapted_none = rm.from_return_input(local_ri)
        out_none = rm.run(adapted_none)
        self.assertEqual(out_none["status"], "SCOPE_BLOCKED")
        self.assertIn("UPSTREAM_TAX_INPUT_MISSING", out_none["reason_codes"])

        adapted_val = rm.from_return_input(
            local_ri,
            tax_context={"total_income": "6000000.00", "normal_rate_tax": "1380000.00", "special_rate_tax_by_bucket": {}},
        )
        out_val = rm.run(adapted_val)
        self.assertEqual(out_val["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(out_val["results"]["surcharge_amount"], "138000.00")
        frag = rm.to_ici_part(out_val)
        self.assertEqual(frag["surcharge_amount"], "138000.00")
        self.assertFalse(frag["claims"]["approved"])

        if not (ici_dir / "reference_model.py").exists():
            return

        # Full repo contract suite against REAL ICI_0_1 and RETURN_INPUT_V1 files
        spec = importlib.util.spec_from_file_location("ici_ref", ici_dir / "reference_model.py")
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        for vname in ("V02_single_new_salary_12_lakh.json", "V07_single_new_all_special_buckets.json", "V10_dual_both_regimes.json"):
            ici_doc = json.loads((ici_dir / "examples" / "valid" / vname).read_text(encoding="utf-8"))
            passed_ici = rm.to_ici_part(out_val, template_ici=ici_doc)
            self.assertTrue(ici_mod.compute(passed_ici)["results"]["valid"])

        for iname in ("I02_float_money.json", "I04_negative_salary.json", "I06_bad_regime_enum.json"):
            bad_ici = json.loads((ici_dir / "examples" / "invalid" / iname).read_text(encoding="utf-8"))
            self.assertFalse(ici_mod.compute(rm.to_ici_part(out_val, template_ici=bad_ici))["results"]["valid"])

        for rname in ("V02_new_salary_12l.json", "V12_unmodelled_income_112a.json", "V15_agricultural_and_credits.json"):
            ri_doc = json.loads((ri_dir / "examples" / "valid" / rname).read_text(encoding="utf-8"))
            out_missing = rm.run(rm.from_return_input(ri_doc))
            self.assertEqual(out_missing["status"], "SCOPE_BLOCKED")
            self.assertIn("UPSTREAM_TAX_INPUT_MISSING", out_missing["reason_codes"])

            out_ok = rm.run(
                rm.from_return_input(
                    ri_doc,
                    tax_context={
                        "total_income": "6000000.00",
                        "normal_rate_tax": "1380000.00",
                        "special_rate_tax_by_bucket": {},
                    },
                )
            )
            self.assertEqual(out_ok["status"], "CALCULATED_UNAPPROVED")
            self.assertEqual(out_ok["results"]["surcharge_amount"], "138000.00")

    def test_f05_dividend_fallback_warning_and_explicit_suppression(self) -> None:
        base = {
            "period": "FY2025-26",
            "act": "ITA_1961",
            "regime": "NEW",
            "total_income": "25000000.00",
            "normal_rate_tax": "6500000.00",
            "special_rate_tax_by_bucket": {"DIVIDEND": "300000.00"},
        }
        res_fb = rm.run(base)
        self.assertEqual(res_fb["status"], "CALCULATED_UNAPPROVED")
        self.assertTrue(any("DIVIDEND_SLAB_RATE_FALLBACK_HEURISTIC" in w for w in res_fb["warnings"]))

        res_exp = rm.run({**base, "capped_15_income": "1000000.00"})
        self.assertEqual(res_exp["status"], "CALCULATED_UNAPPROVED")
        self.assertFalse(any("DIVIDEND_SLAB_RATE_FALLBACK_HEURISTIC" in w for w in res_exp["warnings"]))


if __name__ == "__main__":
    unittest.main()
