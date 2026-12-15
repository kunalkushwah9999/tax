"""Comprehensive test suite for SALEXEMP_FY2526 M2 (stdlib unittest + Fraction oracle + properties + adapters + 30 golden cases)."""

from __future__ import annotations

import copy
import importlib.util
import json
import random
import sys
import unittest
from fractions import Fraction
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as sal


def _oracle_paisa_round(f: Fraction) -> Fraction:
    cents = f * 100
    num = cents.numerator
    den = cents.denominator
    q, r = divmod(num, den)
    if r * 2 >= den:
        q += 1
    return Fraction(q, 100)


def _oracle_fmt(f: Fraction) -> str:
    cents = int((_oracle_paisa_round(f) * 100))
    return f"{cents // 100}.{cents % 100:02d}"


def _oracle_salary(doc: dict) -> dict[str, str]:
    emps = doc["salary_by_employer"]
    gross = sum((Fraction(e["gross_salary_before_standard_deduction"]) for e in emps), Fraction(0))
    pt_paid = sum((Fraction(e.get("professional_tax_paid", "0.00")) for e in emps), Fraction(0))

    hra_old = Fraction(0)
    lta_old = Fraction(0)
    cp_ex = Fraction(0)

    # Check taxpayer-wide LTA block limit first.
    lta_emps = [e["lta_details"] for e in emps if e.get("lta_details") is not None]
    lta_prior = max((int(l["block_year_prior_claims_count"]) for l in lta_emps), default=0)
    rem_lta_slots = max(0, 2 - lta_prior)

    # Prior lifetime exemptions.
    grat_prior = max((Fraction(e["gratuity_details"].get("prior_exempt_gratuity_claimed", "0.00")) for e in emps if e.get("gratuity_details")), default=Fraction(0))
    grat_rem = max(Fraction(0), Fraction(2000000) - grat_prior)

    leave_prior = max((Fraction(e["leave_encashment_details"].get("prior_exempt_leave_encashment", "0.00")) for e in emps if e.get("leave_encashment_details")), default=Fraction(0))
    leave_rem = max(Fraction(0), Fraction(2500000) - leave_prior)

    vrs_rem = Fraction(500000)

    grat_ex = Fraction(0)
    leave_ex = Fraction(0)
    vrs_ex = Fraction(0)

    for e in emps:
        h = e.get("hra_details")
        if h:
            basic = Fraction(h["basic_plus_da"])
            recv = Fraction(h["hra_received"])
            rent = Fraction(h["rent_paid"])
            if recv > 0 and rent > 0 and basic > 0:
                l1 = recv
                l2 = max(Fraction(0), rent - _oracle_paisa_round(basic * Fraction(1, 10)))
                ratio = Fraction(1, 2) if h["is_metro"] else Fraction(2, 5)
                l3 = _oracle_paisa_round(basic * ratio)
                hra_old += min(l1, l2, l3)

        lta = e.get("lta_details")
        if lta and lta["within_india"] and lta["journey_count_in_block"] > 0 and rem_lta_slots > 0:
            lta_old += min(
                Fraction(lta["lta_received"]),
                Fraction(lta["actual_travel_fare_spent"]),
                Fraction(lta["permissible_limit_fare"]),
            )

        g = e.get("gratuity_details")
        if g:
            g_recv = Fraction(g["gratuity_received"])
            if g["employee_category"] == "GOVERNMENT":
                grat_ex += g_recv
            else:
                if g["employee_category"] == "COVERED_POGA":
                    ey = g["completed_years_service"] + (1 if g["excess_months_service"] > 6 else 0)
                    raw_g = min(g_recv, _oracle_paisa_round(Fraction(g["last_drawn_salary_basic_da"]) * ey * Fraction(15, 26)))
                else:
                    ey = g["completed_years_service"]
                    raw_g = min(g_recv, _oracle_paisa_round(Fraction(g["last_drawn_salary_basic_da"]) * ey * Fraction(15, 30)))
                kept_g = min(raw_g, grat_rem)
                grat_rem -= kept_g
                grat_ex += kept_g

        le = e.get("leave_encashment_details")
        if le and le["on_retirement_or_separation"]:
            le_recv = Fraction(le["leave_encashment_received"])
            if le["is_government_employee"]:
                leave_ex += le_recv
            else:
                eff_days = min(le["unavailed_earned_leave_days"], le["completed_years_service"] * 30)
                avg = Fraction(le["ten_month_avg_salary"])
                cash_eq = _oracle_paisa_round(Fraction(eff_days, 30) * avg)
                ten_m = _oracle_paisa_round(avg * 10)
                raw_le = min(le_recv, cash_eq, ten_m)
                kept_le = min(raw_le, leave_rem)
                leave_rem -= kept_le
                leave_ex += kept_le

        cp = e.get("commuted_pension_details")
        if cp:
            cp_recv = Fraction(cp["commuted_pension_received"])
            if cp["is_government_employee"]:
                cp_ex += cp_recv
            else:
                frac = Fraction(1, 3) if cp["receives_gratuity"] else Fraction(1, 2)
                cp_ex += min(cp_recv, _oracle_paisa_round(Fraction(cp["full_commutable_pension_value"]) * frac))

        vrs = e.get("vrs_details")
        if vrs and vrs["scheme_meets_rule_2ba"] and not vrs["prior_s10_10c_claimed"]:
            raw_v = Fraction(vrs["vrs_compensation_received"])
            kept_v = min(raw_v, vrs_rem)
            vrs_rem -= kept_v
            vrs_ex += kept_v

    regs = ("NEW", "OLD") if doc["regime"] == "DUAL" else (doc["regime"],)
    out = {}
    for reg in regs:
        if reg == "NEW":
            s10_ex = grat_ex + leave_ex + cp_ex + vrs_ex
            after_ex = max(Fraction(0), gross - s10_ex)
            std = min(after_ex, Fraction(75000))
            pt = Fraction(0)
        else:
            s10_ex = hra_old + lta_old + grat_ex + leave_ex + cp_ex + vrs_ex
            after_ex = max(Fraction(0), gross - s10_ex)
            std = min(after_ex, Fraction(50000))
            rem = max(Fraction(0), after_ex - std)
            pt = min(rem, pt_paid, Fraction(2500))
        net = max(Fraction(0), after_ex - std - pt)
        out[reg] = _oracle_fmt(net)
    return out


class TestSalExempFy2526(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.vdir = PACK_DIR / "examples" / "valid"
        self.idir = PACK_DIR / "examples" / "invalid"
        self.v06 = json.loads((self.vdir / "V06_above_cap_dual_1275000.json").read_text(encoding="utf-8"))

    def test_valid_examples_and_fraction_oracle(self) -> None:
        files = sorted(self.vdir.glob("*.json"))
        self.assertGreaterEqual(len(files), 35)
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                out = sal.run_json(raw)
                self.assertIn(out["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))
                if out["status"] == "CALCULATED_UNAPPROVED":
                    for k, v in out["results"]["claims"].items():
                        self.assertIs(v, False)
                    doc = json.loads(raw.decode("utf-8"))
                    want = _oracle_salary(doc)
                    for reg, net_str in want.items():
                        self.assertEqual(out["results"]["by_regime"][reg]["salary_net"], net_str)
                else:
                    for k, v in out["scope_blocked"]["claims"].items():
                        self.assertIs(v, False)

    def test_invalid_examples_rejected(self) -> None:
        files = sorted(self.idir.glob("*.json"))
        self.assertGreaterEqual(len(files), 21)
        expected = {
            "I01_wrong_period.json": "PERIOD_NOT_SUPPORTED",
            "I02_wrong_act.json": "ACT_NOT_SUPPORTED",
            "I03_bad_regime.json": "BAD_REGIME",
            "I04_duplicate_employer_id.json": "DUPLICATE_EMPLOYER_ID",
            "I05_negative_gross.json": "BAD_MONEY",
            "I06_negative_zero_gross.json": "BAD_MONEY",
            "I07_one_decimal_gross.json": "BAD_MONEY",
            "I08_unicode_digits_gross.json": "BAD_MONEY",
            "I09_negative_pt.json": "BAD_MONEY",
            "I10_hra_exceeds_gross.json": "HRA_EXCEEDS_GROSS_SALARY",
            "I11_hra_is_metro_string.json": "BAD_TYPE",
            "I12_unknown_top_key.json": "UNKNOWN_FIELD",
            "I13_unknown_employer_key.json": "UNKNOWN_FIELD",
            "I14_missing_salary_list.json": "MISSING_FIELD",
            "I15_empty_employer_id.json": "BAD_EMPLOYER_ID",
            "I16_non_bool_unmodelled_flag.json": "BAD_TYPE",
            "I17_hra_basic_exceeds_gross.json": "HRA_BASIC_EXCEEDS_GROSS",
            "I18_too_many_employers_21.json": "ARRAY_BOUNDS",
            "I19_form16_gross_mismatch.json": "FORM16_GROSS_MISMATCH",
            "I20_exempt_receipts_exceed_gross.json": "EXEMPT_RECEIPTS_EXCEED_GROSS",
            "I21_bad_employment_date_range.json": "BAD_DATE_RANGE",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                out = sal.run_json(fp.read_bytes())
                self.assertEqual(out["status"], "INPUT_REJECTED", msg=fp.name)
                self.assertEqual(out["results"]["error"]["code"], expected[fp.name])
                for ck, cv in out["results"]["claims"].items():
                    self.assertIs(cv, False, msg=f"{fp.name} claim {ck}")

    def test_scenarios(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(scenarios), 40)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                out = sal.run_json((PACK_DIR / sc["file"]).read_bytes())
                self.assertEqual(out["status"], sc["expect_status"])
                if sc["expect_status"] == "CALCULATED_UNAPPROVED":
                    for reg, net_val in sc["expected_net"].items():
                        self.assertEqual(out["results"]["by_regime"][reg]["salary_net"], net_val)
                elif sc["expect_status"] == "INPUT_REJECTED":
                    self.assertEqual(out["results"]["error"]["code"], sc["expected_error"])

    def test_hostile_inputs(self) -> None:
        vbytes = (self.vdir / "V06_above_cap_dual_1275000.json").read_bytes()
        for label, payload, code in (
            ("bom", b"\xef\xbb\xbf" + vbytes, "BAD_JSON"),
            ("str_bom", "\ufeff" + vbytes.decode("utf-8"), "BAD_JSON"),
            ("bad_utf8", b"\xff\xfe" + vbytes, "BAD_JSON"),
            ("trailing", vbytes + b"{}", "BAD_JSON"),
            ("dup_key", b'{"period":"FY2025-26","period":"FY2025-26"}', "DUPLICATE_KEY"),
            ("float_json", vbytes.replace(b'"1275000.00"', b"1275000.5"), "BAD_NUMBER"),
            ("nan_json", b'{"a":NaN}', "BAD_NUMBER"),
            ("inf_json", b'{"a":Infinity}', "BAD_NUMBER"),
            ("oversize", b" " * (sal.PARAMS["max_json_bytes"] + 1), "BODY_TOO_LARGE"),
            ("deep", '{"a":' * 18 + "1" + "}" * 18, "BAD_JSON"),
        ):
            with self.subTest(raw=label):
                out = sal.run_json(payload)
                self.assertEqual(out["status"], "INPUT_REJECTED")
                self.assertEqual(out["results"]["error"]["code"], code)

        cyc: dict = {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": []}
        cyc["self_ref"] = cyc
        huge_digits = "9" * 10000 + ".00"
        for name, bad_doc in (
            ("non_dict", ["bad"]),
            ("cyclic", cyc),
            ("too_many_employers", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": f"E{i}", "gross_salary_before_standard_deduction": "0.00"} for i in range(21)]}),
            ("python_float", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": float("100.5")}]}),  # not money
            ("newline_money", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "100.00\n"}]}),
            ("comma_money", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "1,000.00"}]}),
            ("exp_money", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "1e3"}]}),
            ("leading_zero", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "0100.00"}]}),
            ("huge_digits", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": huge_digits}]}),
            ("arabic_unicode", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "\u0661\u0660\u0660.\u0660\u0660"}]}),
            ("bad_emp_id_chars", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "bad id!", "gross_salary_before_standard_deduction": "100.00"}]}),
            ("pt_bool", {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "100.00", "professional_tax_paid": True}]}),
            ("lta_bool_journeys", {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "100000.00", "lta_details": {"lta_received": "10000.00", "actual_travel_fare_spent": "10000.00", "permissible_limit_fare": "10000.00", "within_india": True, "journey_count_in_block": True, "block_year_prior_claims_count": 0}}]}),
            ("grat_bad_cat", {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "100000.00", "gratuity_details": {"gratuity_received": "10000.00", "employee_category": "OTHER", "completed_years_service": 5, "excess_months_service": 0, "last_drawn_salary_basic_da": "50000.00"}}]}),
            ("pension_full_lt_recv", {"period": "FY2025-26", "act": "ITA_1961", "regime": "OLD", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "200000.00", "commuted_pension_details": {"commuted_pension_received": "100000.00", "full_commutable_pension_value": "90000.00", "is_government_employee": False, "receives_gratuity": True}}]}),
            ("invalid_calendar_date", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "200000.00", "employment_period": {"from_date": "2025-02-30", "to_date": "2025-03-31"}}]}),
        ):
            with self.subTest(py=name):
                out = sal.run(bad_doc)
                self.assertEqual(out["status"], "INPUT_REJECTED")

    def test_missing_parameter_fails_closed(self) -> None:
        docs_by_key = {
            "hra_non_metro_ratio": json.loads((self.vdir / "V11_hra_non_metro_40_pct_binding.json").read_text(encoding="utf-8")),
            "gratuity_covered_numerator": json.loads((self.vdir / "V20_gratuity_covered_round_up_7m.json").read_text(encoding="utf-8")),
            "gratuity_covered_denominator": json.loads((self.vdir / "V20_gratuity_covered_round_up_7m.json").read_text(encoding="utf-8")),
            "gratuity_covered_round_up_months": json.loads((self.vdir / "V20_gratuity_covered_round_up_7m.json").read_text(encoding="utf-8")),
            "gratuity_non_covered_numerator": json.loads((self.vdir / "V22_gratuity_non_covered_11m_ignored.json").read_text(encoding="utf-8")),
            "gratuity_non_covered_denominator": json.loads((self.vdir / "V22_gratuity_non_covered_11m_ignored.json").read_text(encoding="utf-8")),
            "leave_encashment_months_cap": json.loads((self.vdir / "V25_leave_encashment_non_govt_10m_cap.json").read_text(encoding="utf-8")),
            "leave_encashment_days_per_year": json.loads((self.vdir / "V25_leave_encashment_non_govt_10m_cap.json").read_text(encoding="utf-8")),
            "commuted_pension_with_gratuity_num": json.loads((self.vdir / "V29_commuted_pension_with_gratuity_1_3.json").read_text(encoding="utf-8")),
            "commuted_pension_with_gratuity_den": json.loads((self.vdir / "V29_commuted_pension_with_gratuity_1_3.json").read_text(encoding="utf-8")),
            "commuted_pension_without_gratuity_num": json.loads((self.vdir / "V30_commuted_pension_no_gratuity_1_2.json").read_text(encoding="utf-8")),
            "commuted_pension_without_gratuity_den": json.loads((self.vdir / "V30_commuted_pension_no_gratuity_1_2.json").read_text(encoding="utf-8")),
        }
        v35 = json.loads((self.vdir / "V35_mixed_all_exemptions_dual.json").read_text(encoding="utf-8"))
        sample_ri = {
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1965-05-01"},
            "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        }
        v06_out = sal.run(self.v06)
        ici_keys = {"fy_end_month", "fy_end_day", "senior_age_threshold", "super_senior_age_threshold"}
        for key in sorted(sal.PARAMS):
            with self.subTest(missing=key):
                broken = dict(sal.PARAMS)
                del broken[key]
                if key == "max_json_bytes":
                    out = sal.run_json((self.vdir / "V06_above_cap_dual_1275000.json").read_bytes(), params=broken)
                    self.assertEqual(out["status"], "INPUT_REJECTED")
                    self.assertEqual(out["results"]["error"]["code"], "MISSING_PARAMETER")
                elif key in ici_keys:
                    with self.assertRaises(sal.PackInputError) as cm:
                        sal.to_ici_part(v06_out, return_input=sample_ri, params=broken)
                    self.assertEqual(cm.exception.code, "MISSING_PARAMETER")
                else:
                    out = sal.run(docs_by_key.get(key, v35), params=broken)
                    self.assertEqual(out["status"], "INPUT_REJECTED")
                    self.assertEqual(out["results"]["error"]["code"], "MISSING_PARAMETER")
        raw_out = sal.run_json((self.vdir / "V06_above_cap_dual_1275000.json").read_bytes(), params={})
        self.assertEqual(raw_out["status"], "INPUT_REJECTED")
        self.assertEqual(raw_out["results"]["error"]["code"], "MISSING_PARAMETER")

    def test_seeded_properties_and_oracle(self) -> None:
        rng = random.Random(12345)
        cats = ("GOVERNMENT", "COVERED_POGA", "NOT_COVERED")
        for trial in range(220):
            n_emp = rng.randint(0, 4)
            emps = []
            for i in range(n_emp):
                g_paise = rng.randint(1000000, 150000000) if trial > 5 else rng.randint(0, 5000000)
                pt_paise = rng.randint(0, 500000)
                entry: dict = {
                    "id": f"EMP_{i}",
                    "gross_salary_before_standard_deduction": f"{g_paise // 100}.{g_paise % 100:02d}",
                    "professional_tax_paid": f"{pt_paise // 100}.{pt_paise % 100:02d}",
                }
                budget = g_paise
                if budget > 0 and trial % 2 == 0:
                    hra_p = rng.randint(0, budget // 4)
                    basic_p = rng.randint(0, budget - hra_p)
                    rent_p = rng.randint(0, budget)
                    entry["hra_details"] = {
                        "basic_plus_da": f"{basic_p // 100}.{basic_p % 100:02d}",
                        "hra_received": f"{hra_p // 100}.{hra_p % 100:02d}",
                        "rent_paid": f"{rent_p // 100}.{rent_p % 100:02d}",
                        "is_metro": (i % 2 == 0),
                    }
                    budget -= hra_p
                if budget > 0 and trial % 3 == 0 and i == 0:
                    lta_p = rng.randint(0, budget // 5)
                    entry["lta_details"] = {
                        "lta_received": f"{lta_p // 100}.{lta_p % 100:02d}",
                        "actual_travel_fare_spent": f"{(lta_p + 100) // 100}.{(lta_p + 100) % 100:02d}",
                        "permissible_limit_fare": f"{lta_p // 100}.{lta_p % 100:02d}",
                        "within_india": (trial % 6 == 0),
                        "journey_count_in_block": 1,
                        "block_year_prior_claims_count": 0,
                    }
                    budget -= lta_p
                if budget > 0 and trial % 4 == 0:
                    gr_p = rng.randint(0, budget // 5)
                    entry["gratuity_details"] = {
                        "gratuity_received": f"{gr_p // 100}.{gr_p % 100:02d}",
                        "employee_category": cats[trial % 3],
                        "completed_years_service": rng.randint(0, 35),
                        "excess_months_service": rng.randint(0, 11),
                        "last_drawn_salary_basic_da": f"{rng.randint(1000000, 30000000) // 100}.00",
                    }
                    budget -= gr_p
                if budget > 0 and trial % 5 == 0:
                    le_p = rng.randint(0, budget // 5)
                    entry["leave_encashment_details"] = {
                        "leave_encashment_received": f"{le_p // 100}.{le_p % 100:02d}",
                        "is_government_employee": (trial % 10 == 0),
                        "on_retirement_or_separation": (trial % 15 != 0),
                        "completed_years_service": rng.randint(1, 30),
                        "unavailed_earned_leave_days": rng.randint(0, 600),
                        "ten_month_avg_salary": f"{rng.randint(2000000, 30000000) // 100}.00",
                    }
                    budget -= le_p
                if budget > 0 and trial % 7 == 0:
                    cp_p = rng.randint(0, budget // 5)
                    full_p = cp_p + rng.randint(0, 50000000)
                    entry["commuted_pension_details"] = {
                        "commuted_pension_received": f"{cp_p // 100}.{cp_p % 100:02d}",
                        "full_commutable_pension_value": f"{full_p // 100}.{full_p % 100:02d}",
                        "is_government_employee": (trial % 14 == 0),
                        "receives_gratuity": (trial % 2 == 0),
                    }
                    budget -= cp_p
                if budget > 0 and trial % 11 == 0:
                    vrs_p = rng.randint(0, budget // 5)
                    entry["vrs_details"] = {
                        "vrs_compensation_received": f"{vrs_p // 100}.{vrs_p % 100:02d}",
                        "scheme_meets_rule_2ba": (trial % 22 != 0),
                        "prior_s10_10c_claimed": False,
                    }
                emps.append(entry)

            doc = {"period": "FY2025-26", "act": "ITA_1961", "regime": "DUAL", "salary_by_employer": emps}
            out1 = sal.run(doc)
            out2 = sal.run_json(json.dumps(doc))
            # Idempotence + parse/format roundtrip
            self.assertEqual(out1, out2)
            self.assertEqual(out1["status"], "CALCULATED_UNAPPROVED")
            want = _oracle_salary(doc)
            for reg in ("NEW", "OLD"):
                rblock = out1["results"]["by_regime"][reg]
                self.assertEqual(rblock["salary_net"], want[reg])
                # Non-negative invariant
                self.assertGreaterEqual(Fraction(rblock["salary_net"]), Fraction(0))
            # Monotonicity: adding Rs 50,000 gross never lowers salary_net
            if emps:
                higher = copy.deepcopy(doc)
                g0 = Fraction(higher["salary_by_employer"][0]["gross_salary_before_standard_deduction"]) + Fraction(50000)
                higher["salary_by_employer"][0]["gross_salary_before_standard_deduction"] = _oracle_fmt(g0)
                out_hi = sal.run(higher)
                for reg in ("NEW", "OLD"):
                    self.assertGreaterEqual(
                        Fraction(out_hi["results"]["by_regime"][reg]["salary_net"]),
                        Fraction(out1["results"]["by_regime"][reg]["salary_net"]),
                    )
            # Order independence when only non-cumulative (HRA+PT) components exist or 1 employer
            if len(emps) >= 2 and all("gratuity_details" not in e and "leave_encashment_details" not in e and "vrs_details" not in e and "lta_details" not in e for e in emps):
                rev = copy.deepcopy(doc)
                rev["salary_by_employer"].reverse()
                out_rev = sal.run(rev)
                self.assertEqual(out_rev["results"]["by_regime"]["NEW"]["salary_net"], out1["results"]["by_regime"]["NEW"]["salary_net"])
                self.assertEqual(out_rev["results"]["by_regime"]["OLD"]["salary_net"], out1["results"]["by_regime"]["OLD"]["salary_net"])

    def test_form16_counts_1_2_5_20_and_21(self) -> None:
        for count in (1, 2, 5, sal.PARAMS["max_employers"]):
            with self.subTest(employer_count=count):
                emps = [
                    {
                        "id": f"F16_{i}",
                        "gross_salary_before_standard_deduction": "100000.00",
                        "form16_details": {"salary_17_1": "90000.00", "perquisites_17_2": "10000.00", "profits_in_lieu_17_3": "0.00", "tds_deducted": "1000.00"},
                    }
                    for i in range(count)
                ]
                out = sal.run({"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "salary_by_employer": emps})
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
                self.assertEqual(out["results"]["employer_count"], count)
                self.assertEqual(out["results"]["form16_tds_total"], f"{count * 1000}.00")
        over = sal.run({
            "period": "FY2025-26", "act": "ITA_1961", "regime": "NEW",
            "salary_by_employer": [{"id": f"E{i}", "gross_salary_before_standard_deduction": "10000.00"} for i in range(sal.PARAMS["max_employers"] + 1)],
        })
        self.assertEqual(over["status"], "INPUT_REJECTED")
        self.assertEqual(over["results"]["error"]["code"], "ARRAY_BOUNDS")

    def test_warnings_and_regime_workings_clarity(self) -> None:
        v34 = json.loads((self.vdir / "V34_part_year_overlapping_dates_warning.json").read_text(encoding="utf-8"))
        out34 = sal.run(v34)
        self.assertEqual(out34["status"], "CALCULATED_UNAPPROVED")
        wcodes = {w["code"] for w in out34["warnings"]}
        self.assertIn("OVERLAPPING_EMPLOYMENT_DATES", wcodes)
        self.assertIn("MULTI_EMPLOYER_HRA_CHECK", wcodes)

        v15 = json.loads((self.vdir / "V15_lta_old_only_block_warning.json").read_text(encoding="utf-8"))
        out15 = sal.run(v15)
        self.assertIn("LTA_BLOCK_YEAR_CHECK_BY_USER", {w["code"] for w in out15["warnings"]})
        steps = {w["step"] for w in out15["workings"]}
        self.assertIn("SAL-NEW-REGIME", steps)
        self.assertIn("SAL-OLD-REGIME", steps)

    def test_params_file_parity_with_rules(self) -> None:
        pfile = json.loads((PACK_DIR / "params" / "FY2025-26.json").read_text(encoding="utf-8"))
        params = pfile["parameters"]
        self.assertEqual(set(params.keys()), set(sal.PARAMS.keys()))
        allowed_levels = {"PRIMARY_TEXT_READ", "EXCERPT", "SECONDARY_SOURCE", "OFFICIAL_SUMMARY_READ", "MEMORY_ONLY", "NEEDS_VERIFICATION"}
        for k, spec in params.items():
            self.assertEqual(spec["value"], sal.PARAMS[k])
            self.assertIn(spec["reading_level"], allowed_levels)

    def test_adapters_standalone_and_contract_parity(self) -> None:
        # Standalone Section 8 adapter test (works even in isolated fresh/ unzip dir!)
        sample_ri = {
            "return_input_version": "1.0",
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1965-05-01"},
            "regime": "BOTH",
            "salary_by_employer": [
                {"id": "E1", "gross_salary_before_standard_deduction": "1000000.00", "professional_tax": "2500.00", "basic_plus_da": "500000.00", "hra_received": "200000.00", "rent_paid": "180000.00", "metro_city": True}
            ],
            "credits": {"tds": "10000.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
            "fact_status": {"salary": "CONFIRMED"},
        }
        adapted = sal.from_return_input(sample_ri)
        res = sal.run(adapted)
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        frag = sal.to_ici_part(res)
        self.assertIn("by_regime", frag)
        self.assertEqual(frag["by_regime"]["NEW"]["heads"]["salary"]["net"], "925000.00")
        self.assertEqual(frag["by_regime"]["OLD"]["heads"]["salary"]["net"], "817500.00")
        full_ici = sal.to_ici_part(res, return_input=sample_ri)
        self.assertEqual(full_ici["ici_version"], "0.1")
        self.assertEqual(full_ici["taxpayer"]["age_category"], "SENIOR")

        # Real RETURN_INPUT_V1 + ICI_0_1 + 30 golden cases when running in full repo
        repo_root = PACK_DIR.parent.parent
        ri_dir = repo_root / "rulepacks" / "_contracts" / "RETURN_INPUT_V1" / "examples"
        ici_path = repo_root / "rulepacks" / "_contracts" / "ICI_0_1" / "reference_model.py"
        gc_path = repo_root / "taxdesk" / "golden_cases_v0.json"
        if not (ri_dir.is_dir() and ici_path.is_file() and gc_path.is_file()):
            return

        spec = importlib.util.spec_from_file_location("frozen_ici_sal", ici_path)
        assert spec is not None and spec.loader is not None
        ici_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ici_mod)

        for fn in ("V01_zero_confirmed.json", "V02_new_salary_12l.json", "V04_old_senior_boundary.json"):
            ri_doc = json.loads((ri_dir / "valid" / fn).read_text(encoding="utf-8"))
            out = sal.run(sal.from_return_input(ri_doc))
            self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
            ici_out = sal.to_ici_part(out, return_input=ri_doc)
            self.assertTrue(ici_mod.compute(ici_out)["results"]["valid"], msg=fn)

        # Invalid RETURN_INPUT_V1 salary scenarios fail closed when adapted
        with self.assertRaises(sal.PackInputError):
            sal.from_return_input([])  # type: ignore[arg-type]

        gc = json.loads(gc_path.read_text(encoding="utf-8"))
        self.assertEqual(len(gc["cases"]), 30)
        for case in gc["cases"]:
            with self.subTest(case=case["case_id"]):
                reg = "DUAL" if case["regime"] == "BOTH" else case["regime"]
                s_in = {"period": "FY2025-26", "act": "ITA_1961", "regime": reg, "salary_by_employer": case["salary_by_employer"]}
                out = sal.run(s_in)
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", msg=case["case_id"])
                ri_synth = {
                    "period": case["period"],
                    "taxpayer": {"type": case["taxpayer_type"], "residency": case["residency"], "dob": case["dob"]},
                    "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
                }
                ici_doc = sal.to_ici_part(out, return_input=ri_synth)
                self.assertTrue(ici_mod.compute(ici_doc)["results"]["valid"], msg=case["case_id"])


if __name__ == "__main__":
    unittest.main()
