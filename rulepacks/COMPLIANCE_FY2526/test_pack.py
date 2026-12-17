"""Comprehensive verification suite for COMPLIANCE_FY2526 (DRAFT_UNAPPROVED)."""

from __future__ import annotations

import ast
import calendar
import copy
from datetime import date, timedelta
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


def _floor100(f: Fraction) -> Fraction:
    return (max(Fraction(0), f) // 100) * 100


def _ora_months(start_excl: date, end_incl: date) -> int:
    if end_incl <= start_excl:
        return 0
    count = 0
    cur = start_excl
    while cur < end_incl:
        count += 1
        y = start_excl.year + (start_excl.month - 1 + count) // 12
        m = (start_excl.month - 1 + count) % 12 + 1
        d = min(start_excl.day, calendar.monthrange(y, m)[1])
        cur = date(y, m, d)
    return count


def _oracle_compliance(doc: dict) -> dict[str, Decimal]:
    """Independent Fraction-based oracle written iteratively via month-stepping loop."""
    ti = Fraction(Decimal(doc["total_income"]))
    assessed = Fraction(Decimal(doc["assessed_tax"]))
    tds = Fraction(Decimal(doc["tds"]))
    tcs = Fraction(Decimal(doc["tcs"]))
    rel = Fraction(Decimal(doc.get("relief_89_90", "0.00")))
    due = date.fromisoformat(doc["due_date"])
    filing = date.fromisoformat(doc["filing_date"])
    pays = sorted((date.fromisoformat(p["date"]), p["kind"], Fraction(Decimal(p["amount"]))) for p in doc["payments"])

    tp = doc.get("taxpayer", {})
    senior_ex = tp.get("residency", "ROR") == "ROR" and tp.get("age_category", "BELOW_60") in ("SENIOR", "SUPER_SENIOR") and not tp.get("has_business_profession", False)
    net_tds = max(Fraction(0), assessed - tds - tcs - rel)
    adv_liab = (not senior_ex) and net_tds >= Fraction(10000)

    adv_fy = sum((amt for d, k, amt in pays if k == "ADVANCE_TAX" and d <= date(2026, 3, 31)), Fraction(0))
    sat_due = sum((amt for d, k, amt in pays if k == "SELF_ASSESSMENT" and d <= due), Fraction(0))

    # 234A
    if filing <= due:
        i234a = Fraction(0)
    else:
        p234a = max(Fraction(0), assessed - tds - tcs - rel - adv_fy - sat_due)
        i234a = _floor100(p234a) * Fraction(1, 100) * _ora_months(due, filing)

    # 234B
    if not adv_liab or net_tds <= 0 or adv_fy >= net_tds * Fraction(90, 100) or filing <= date(2026, 3, 31):
        i234b = Fraction(0)
    else:
        sats = sorted((d, amt) for d, k, amt in pays if k == "SELF_ASSESSMENT" and date(2026, 4, 1) <= d < filing)
        rem_sf = max(Fraction(0), net_tds - adv_fy)
        cur_ex = date(2026, 3, 31)
        i234b = Fraction(0)
        for sd, sa in sats:
            if rem_sf <= 0:
                break
            if sd > cur_ex:
                ms = _ora_months(cur_ex, sd)
                i234b += _floor100(rem_sf) * Fraction(1, 100) * ms
                y = cur_ex.year + (cur_ex.month - 1 + ms) // 12
                m = (cur_ex.month - 1 + ms) % 12 + 1
                cur_ex = date(y, m, min(cur_ex.day, calendar.monthrange(y, m)[1]))
            rem_sf = max(Fraction(0), rem_sf - sa)
        if rem_sf > 0 and filing > cur_ex:
            i234b += _floor100(rem_sf) * Fraction(1, 100) * _ora_months(cur_ex, filing)

    # 234C
    i234c = Fraction(0)
    if adv_liab and net_tds > 0:
        is_p = doc.get("is_presumptive_44ad_or_44ada", False)
        sched = [(date(2026, 3, 15), Fraction(1), Fraction(1), 1)] if is_p else [
            (date(2025, 6, 15), Fraction(15, 100), Fraction(12, 100), 3),
            (date(2025, 9, 15), Fraction(45, 100), Fraction(36, 100), 3),
            (date(2025, 12, 15), Fraction(75, 100), Fraction(75, 100), 3),
            (date(2026, 3, 15), Fraction(1), Fraction(1), 1),
        ]
        cgs = [(date.fromisoformat(e["date"]), Fraction(Decimal(e["tax_attributable"]))) for e in doc.get("capital_gains_events", []) or []]
        tot_cg = sum((a for _d, a in cgs), Fraction(0))
        cg_ok = bool(cgs) and max(Fraction(0), adv_fy - max(Fraction(0), net_tds - tot_cg)) >= tot_cg
        for dt, tgt, safe, mo in sched:
            later_cg = sum((a for d, a in cgs if d > dt), Fraction(0)) if cg_ok else Fraction(0)
            base_liab = max(Fraction(0), net_tds - later_cg)
            paid = sum((a for pd, k, a in pays if k == "ADVANCE_TAX" and pd <= dt), Fraction(0))
            sf = Fraction(0) if paid >= base_liab * safe else max(Fraction(0), base_liab * tgt - paid)
            i234c += _floor100(sf) * Fraction(1, 100) * mo

    # 234F
    bel = {"NEW": Fraction(400000), "OLD": {"BELOW_60": Fraction(250000), "SENIOR": Fraction(300000), "SUPER_SENIOR": Fraction(500000)}[tp.get("age_category", "BELOW_60")] if doc["regime"] == "OLD" else Fraction(400000)}
    bel_val = Fraction(400000) if doc["regime"] == "NEW" else bel["OLD"]
    if filing <= due or (ti <= bel_val and not doc.get("mandatory_return_trigger", False)):
        f234f = Fraction(0)
    else:
        f234f = Fraction(1000) if ti <= Fraction(500000) else Fraction(5000)

    def _d2(fr: Fraction) -> Decimal:
        q, r = divmod(fr.numerator * 100, fr.denominator)
        if 2 * r >= fr.denominator:
            q += 1
        return (Decimal(q) / Decimal(100)).quantize(Decimal("0.01"))

    return {
        "interest_234a": _d2(i234a),
        "interest_234b": _d2(i234b),
        "interest_234c": _d2(i234c),
        "fee_234f": _d2(f234f),
        "total_interest_and_fee": _d2(i234a + i234b + i234c + f234f),
    }


def _assert_valid_envelope(tc: unittest.TestCase, env: dict) -> None:
    for key in ("pack_id", "pack_version", "status", "draft_label", "period", "act", "reason_codes", "claims", "results"):
        tc.assertIn(key, env)
    tc.assertEqual(env["draft_label"], "DRAFT_UNAPPROVED")
    for k, v in env["claims"].items():
        tc.assertFalse(v, f"Claim {k} must stay False")
    if env["status"] == "CALCULATED_UNAPPROVED":
        res = env["results"]
        for mf in ("interest_234a", "interest_234b", "interest_234c", "fee_234f", "total_interest_and_fee", "interest_244a", "total_payable_with_compliance", "net_refund_with_interest"):
            tc.assertRegex(res[mf], MONEY_RE)


class TestComplianceFY2526(unittest.TestCase):
    def test_hand_derived_scenarios_and_fraction_oracle(self) -> None:
        scen = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
        self.assertGreaterEqual(len(scen), 28)
        for sc in scen:
            with self.subTest(scenario=sc["id"]):
                out = rm.run(sc["input"])
                _assert_valid_envelope(self, out)
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
                exp = sc["expected"]
                r = out["results"]
                for k in ("interest_234a", "interest_234b", "interest_234c", "fee_234f", "total_interest_and_fee", "interest_244a", "net_refund_with_interest"):
                    if k in exp:
                        self.assertEqual(r[k], exp[k])
                if "order_dependent" in exp:
                    self.assertEqual(out["order_dependent"], exp["order_dependent"])
                if "alternative_total" in exp:
                    self.assertEqual(out["alternative_total"], exp["alternative_total"])

                ora = _oracle_compliance(sc["input"])
                for k, v in ora.items():
                    self.assertEqual(Decimal(r[k]), v)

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
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
                for k, v in exp.items():
                    if k in ("order_dependent", "alternative_total"):
                        self.assertEqual(out[k], v)
                    elif k != "status":
                        self.assertEqual(out["results"][k], v)

        for inf in ifiles:
            with self.subTest(invalid=inf.name):
                exp = json.loads(inf.with_name(inf.name.replace(".input.json", ".output.json")).read_text(encoding="utf-8"))
                out = rm.run_json(inf.read_text(encoding="utf-8"))
                _assert_valid_envelope(self, out)
                self.assertEqual(out["status"], "SCOPE_BLOCKED")
                self.assertIn(exp["violates_rule"], out["reason_codes"])

    def test_randomized_properties_and_rule_119a_invariants(self) -> None:
        """Seed 12345 (>= 260 cases): oracle parity, payment order invariance, non-negativity, filing delay monotonicity."""
        params = rm.load_params()
        rng = random.Random(12345)

        # Direct Rule 119A boundary unit assertions (0 on exact boundary, 1 on part-month)
        self.assertEqual(rm._rule_119a_months(date(2026, 7, 31), date(2026, 7, 31)), 0)
        self.assertEqual(rm._rule_119a_months(date(2026, 7, 31), date(2026, 8, 1)), 1)
        self.assertEqual(rm._rule_119a_months(date(2026, 7, 31), date(2026, 8, 31)), 1)
        self.assertEqual(rm._rule_119a_months(date(2026, 7, 31), date(2026, 9, 1)), 2)

        for _ in range(260):
            ti = rng.randint(200000, 3000000)
            assessed = rng.randint(0, 600000)
            tds = rng.randint(0, assessed + 150000)
            due_d = rng.choice(["2026-07-31", "2026-09-15", "2026-10-31"])
            f_off = rng.randint(-15, 120)
            due_obj = date.fromisoformat(due_d)
            filing_obj = due_obj + timedelta(days=f_off)
            pays = []
            for _j in range(rng.randint(0, 5)):
                kind = rng.choice(["ADVANCE_TAX", "SELF_ASSESSMENT"])
                if kind == "ADVANCE_TAX":
                    pdt = date(2025, 4, 1) + timedelta(days=rng.randint(0, 364))
                else:
                    pdt = date(2026, 4, 1) + timedelta(days=rng.randint(0, max(1, (filing_obj - date(2026, 4, 1)).days)))
                pays.append({"kind": kind, "date": pdt.isoformat(), "amount": f"{rng.randint(50, 80000)}.00"})

            doc = {
                "period": "FY2025-26", "act": "ITA_1961", "regime": rng.choice(["NEW", "OLD"]),
                "total_income": f"{ti}.00", "assessed_tax": f"{assessed}.00",
                "tds": f"{tds}.00", "tcs": "0.00",
                "payments": pays,
                "due_date": due_d, "filing_date": filing_obj.isoformat(),
            }
            out = rm.run(doc, params=params)
            self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
            r = out["results"]
            ora = _oracle_compliance(doc)
            for k, v in ora.items():
                self.assertEqual(Decimal(r[k]), v)
                self.assertGreaterEqual(v, Decimal("0.00"))
            # Base floor multiple of 100
            self.assertEqual(Decimal(r["base_234a_rounded_100"]) % 100, Decimal("0.00"))
            self.assertEqual(Decimal(r["base_234b_rounded_100"]) % 100, Decimal("0.00"))
            # Order-independence of payment list
            shuf = copy.deepcopy(doc)
            shuf["payments"] = list(reversed(pays))
            self.assertEqual(out, rm.run(shuf, params=params))
            # Later filing_date never lowers 234A
            later_doc = copy.deepcopy(doc)
            later_doc["filing_date"] = (filing_obj + timedelta(days=32)).isoformat()
            out_later = rm.run(later_doc, params=params)
            self.assertGreaterEqual(Decimal(out_later["results"]["interest_234a"]), Decimal(r["interest_234a"]))

    def test_hostile_inputs_missing_params_and_no_float_ast(self) -> None:
        base = {
            "period": "FY2025-26", "act": "ITA_1961", "regime": "NEW",
            "total_income": "1500000.00", "assessed_tax": "100000.00", "tds": "0.00", "tcs": "0.00",
            "payments": [], "due_date": "2026-07-31", "filing_date": "2026-08-15",
        }
        for bad_m in ("1.00\n", " 1.00", "1,000.00", "1e3", "01.00", "1.0", "1.000", "-0.00", "+5.00", "NaN", "Infinity", "", None, True, [], {}, "9" * 10000 + ".00", "\u0661\u0660.00", "\uff11\uff10.00", "-10.00", "10000000000000.00"):
            self.assertEqual(rm.run({**base, "total_income": bad_m})["status"], "SCOPE_BLOCKED")
            self.assertEqual(rm.run({**base, "assessed_tax": bad_m})["status"], "SCOPE_BLOCKED")
        for bad_d in ("2026-02-29", "2026-13-01", "2026/07/31", "", None, 20260731):
            self.assertEqual(rm.run({**base, "filing_date": bad_d})["status"], "SCOPE_BLOCKED")
        for raw in ("", "[]", '{"a": NaN}', '{"period":"FY2025-26","period":"FY2025-26"}', '{"period":"FY2025-26","act":"ITA_1961","regime":"NEW","total_income":10.5,"assessed_tax":"0.00","tds":"0.00","tcs":"0.00","payments":[],"due_date":"2026-07-31","filing_date":"2026-07-31"}', "{" * 20 + '"k":"v"' + "}" * 20):
            self.assertEqual(rm.run_json(raw)["status"], "SCOPE_BLOCKED")

        # Missing every parameter fails closed
        pdoc = rm.load_params()
        for key in list(pdoc["parameters"].keys()):
            broken = copy.deepcopy(pdoc)
            del broken["parameters"][key]
            out = rm.run(base, params=broken)
            self.assertEqual(out["status"], "SCOPE_BLOCKED")
            self.assertIn("MISSING_PARAMETER", out["reason_codes"])

        # AST zero float verification
        tree = ast.parse((PACK_DIR / "reference_model.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                self.fail(f"Forbidden float literal {node.value!r}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                self.fail("Forbidden float() call")

    def test_adapters_and_contract_examples(self) -> None:
        local_ri = {
            "return_input_version": "1.0",
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1990-01-31"},
            "regime": "NEW",
            "filing": {"return_type": "BELATED", "filing_date": "2026-08-15", "due_date": "2026-07-31"},
            "credits": {"tds": "10000.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        }
        self.assertIn("UPSTREAM_TAX_INPUT_MISSING", rm.run(rm.from_return_input(local_ri))["reason_codes"])
        res = rm.run(rm.from_return_input(local_ri, tax_summary={"total_income": "1500000.00", "assessed_tax": "100000.00", "payments": []}))
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(res["results"]["fee_234f"], "5000.00")
        frag = rm.to_ici_part(res)
        self.assertFalse(frag["claims"]["approved"])

        ici_dir = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1"
        ri_dir = REPO_ROOT / "rulepacks" / "_contracts" / "RETURN_INPUT_V1"
        if not (ici_dir / "reference_model.py").exists():
            return
        spec = importlib.util.spec_from_file_location("ici_comp_ref", ici_dir / "reference_model.py")
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)
        for vname in ("V02_single_new_salary_12_lakh.json", "V07_single_new_all_special_buckets.json", "V10_dual_both_regimes.json"):
            doc = json.loads((ici_dir / "examples" / "valid" / vname).read_text(encoding="utf-8"))
            self.assertTrue(ici_mod.compute(rm.to_ici_part(res, template_ici=doc))["results"]["valid"])
        for rname in ("V02_new_salary_12l.json", "V06_belated_return_r16.json", "V15_agricultural_and_credits.json"):
            rdoc = json.loads((ri_dir / "examples" / "valid" / rname).read_text(encoding="utf-8"))
            r_out = rm.run(rm.from_return_input(rdoc, tax_summary={"total_income": "1000000.00", "assessed_tax": "50000.00", "payments": []}))
            self.assertEqual(r_out["status"], "CALCULATED_UNAPPROVED")


if __name__ == "__main__":
    unittest.main()
