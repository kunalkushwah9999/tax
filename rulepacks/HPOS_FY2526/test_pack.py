"""Tests for HPOS_FY2526 (DEV-01, M1). Run from this folder: python3 -m unittest -v

Covers every vector (exact equality of results), determinism, no input mutation, no floats,
input validation, every SCOPE_BLOCKED path, seeded property tests and consistency of the pack files.
"""
import copy
import json
import math
import os
import random
import re
import sys
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import reference_impl as ri  # noqa: E402


def _load(name):
    with open(os.path.join(HERE, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


VECTORS = _load("vectors.json")
RULES = _load("rules.json")
SOURCES = _load("sources.json")
PACK = _load("pack.json")
PERIOD = {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None}
SOPX = dict(construction_year_end="2023-24", loan_purpose="ACQUISITION_OR_CONSTRUCTION",
            capital_borrowed_fy="2021-22", lender_certificate_available=True)


def m(paise):
    return "%d.%02d" % divmod(paise, 100)


def prop(pid="HP1", typ="LET_OUT", **kw):
    d = {"property_id": pid, "type": typ, "ownership_share_percent": "100", "rent_received_or_receivable": "0.00",
         "municipal_value": "0.00", "fair_rent": "0.00", "standard_rent": "0.00", "vacancy_months": 0,
         "municipal_taxes_paid": "0.00", "unrealised_rent": "0.00", "arrears_received": "0.00",
         "interest_paid_current_year": "0.00", "pre_construction_interest_total": "0.00", "construction_year_end": None}
    d.update(kw)
    return d


def osr(**kw):
    d = {"interest_savings": "0.00", "interest_deposits": "0.00", "interest_refund": "0.00", "dividends": "0.00",
         "family_pension": "0.00", "gifts_non_relative_total": "0.00", "winnings": "0.00"}
    d.update(kw)
    return d


def case(props, o=None, regime="OLD"):
    return {"period": dict(PERIOD), "regime": regime, "as_of": "2026-12-08", "house_properties": props,
            "other_sources": o if o is not None else osr()}


def hp(out):
    return out["results"]["house_property"]


def walk(x):
    """Yield every leaf of a nested structure."""
    if isinstance(x, dict):
        for v in x.values():
            yield from walk(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from walk(v)
    else:
        yield x


class TestVectors(unittest.TestCase):
    """One generated test per vector."""


def _make(v):
    def test(self):
        e = v["expected"]
        inp = copy.deepcopy(v["input"])
        if "error" in e:
            with self.assertRaises(ri.PackInputError) as cm:
                ri.compute(inp)
            self.assertEqual((cm.exception.code, cm.exception.field), (e["error"]["code"], e["error"]["field"]))
            return
        out = ri.compute(inp)
        self.assertEqual(out["status"], e["status"])
        self.assertEqual(out["pack_id"], "HPOS_FY2526")
        if e["status"] == "SCOPE_BLOCKED":
            self.assertIsNone(out["results"])
            self.assertEqual(out["scope_blocked"]["code"], e["scope_blocked_code"])
            self.assertTrue(out["scope_blocked"]["reasons"])
            return
        self.assertEqual(out["results"], e["results"])
        self.assertEqual(sorted(w["code"] for w in out["warnings"]), e.get("warning_codes", []))
        self.assertIsNone(out["scope_blocked"])
        self.assertTrue(out["workings"])
    return test


for _v in VECTORS:
    setattr(TestVectors, "test_" + _v["vector_id"].replace("-", "_"), _make(_v))


class TestContract(unittest.TestCase):
    def test_determinism_and_no_input_mutation(self):
        for v in VECTORS:
            if "error" in v["expected"]:
                continue
            inp = copy.deepcopy(v["input"])
            before = copy.deepcopy(inp)
            a = ri.compute(inp)
            b = ri.compute(inp)
            self.assertEqual(a, b, v["vector_id"])
            self.assertEqual(inp, before, v["vector_id"])

    def test_no_float_or_nan_and_money_format(self):
        money = re.compile(r"^-?\d+\.\d{2}$")
        for v in VECTORS:
            if "error" in v["expected"]:
                continue
            out = ri.compute(copy.deepcopy(v["input"]))
            for leaf in walk(out):
                self.assertNotIsInstance(leaf, float, v["vector_id"])
                if isinstance(leaf, float):
                    self.assertFalse(math.isnan(leaf))
            if out["results"] is not None:
                h = hp(out)
                for key in ("net", "loss_set_off_allowed_current_year", "loss_carry_forward_candidate", "loss_lapsed_new_regime", "aggregation_amount"):
                    self.assertRegex(h[key], money)
                    self.assertNotEqual(h[key], "-0.00")
                for row in h["properties"]:
                    for key in ("gross_annual_value", "net_annual_value", "standard_deduction", "interest_deduction", "income"):
                        self.assertRegex(row[key], money)

    def test_envelope_and_workings(self):
        rule_ids = {r["rule_id"] for r in RULES}
        out = ri.compute(case([prop(rent_received_or_receivable="240000.00", municipal_taxes_paid="12000.00", interest_paid_current_year="150000.00", construction_year_end="2023-24")]))
        self.assertEqual(set(out), {"pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked"})
        self.assertEqual(out["pack_version"], PACK["version"])
        for w in out["workings"]:
            self.assertEqual(set(w), {"step", "rule_id", "text", "values"})
            self.assertIn(w["rule_id"], rule_ids)
            for val in w["values"].values():
                self.assertIsInstance(val, str)

    def test_block_envelope(self):
        out = ri.compute(case([prop(), prop(pid="HP2"), prop(pid="HP3")]))
        self.assertEqual(set(out), {"pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked"})
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertEqual(set(out["scope_blocked"]), {"code", "reasons"})


class TestValidation(unittest.TestCase):
    def bad(self, c, code, field):
        with self.assertRaises(ri.PackInputError) as cm:
            ri.compute(c)
        self.assertEqual((cm.exception.code, cm.exception.field), (code, field))

    def test_property_field_errors(self):
        f = "house_properties[0]."
        self.bad(case([prop(rent_received_or_receivable=1000)]), "INVALID_MONEY", f + "rent_received_or_receivable")
        self.bad(case([prop(municipal_value="-5.00")]), "INVALID_MONEY", f + "municipal_value")
        self.bad(case([prop(ownership_share_percent="0")]), "INVALID_PERCENT", f + "ownership_share_percent")
        self.bad(case([prop(ownership_share_percent="100.01")]), "INVALID_PERCENT", f + "ownership_share_percent")
        self.bad(case([prop(ownership_share_percent=100)]), "INVALID_PERCENT", f + "ownership_share_percent")
        for bad_vac in (13, -1, True, "3"):
            self.bad(case([prop(vacancy_months=bad_vac)]), "INVALID_INT", f + "vacancy_months")
        self.bad(case([prop(construction_year_end="2025-27")]), "INVALID_FY", f + "construction_year_end")
        self.bad(case([prop(capital_borrowed_fy="20-21")]), "INVALID_FY", f + "capital_borrowed_fy")
        self.bad(case([prop(typ="OWNED")]), "INVALID_ENUM", f + "type")
        self.bad(case([prop(lender_certificate_available="yes")]), "INVALID_BOOL", f + "lender_certificate_available")
        self.bad(case([prop(loan_purpose="OTHER")]), "INVALID_ENUM", f + "loan_purpose")
        self.bad(case([prop(property_id="")]), "INVALID_TYPE", f + "property_id")

    def test_structure_errors(self):
        self.bad([], "NOT_AN_OBJECT", "")
        c = case([])
        del c["regime"]
        self.bad(c, "MISSING_FIELD", "regime")
        c = case([])
        c["house_properties"] = {}
        self.bad(c, "INVALID_TYPE", "house_properties")
        self.bad(case(["x"]), "NOT_AN_OBJECT", "house_properties[0]")
        self.bad(case([prop(), prop()]), "DUPLICATE_PROPERTY_ID", "house_properties")
        self.bad(case([], osr(foo="1.00")), "UNKNOWN_KEY", "other_sources.foo")
        self.bad(case([], osr(has_unmodelled_receipts="no")), "INVALID_BOOL", "other_sources.has_unmodelled_receipts")
        for bad_date in ("2026-02-30", "08-12-2026", 20261208):
            c = case([])
            c["as_of"] = bad_date
            self.bad(c, "INVALID_DATE", "as_of")
        c = case([])
        c["period"]["act"] = 1961
        self.bad(c, "INVALID_TYPE", "period.act")
        c = case([])
        c["period"]["tax_year"] = 5
        self.bad(c, "INVALID_TYPE", "period.tax_year")

    def test_consistency_errors(self):
        f = "house_properties[0]."
        self.bad(case([prop(rent_received_or_receivable="240000.00", unrealised_rent="300000.00", unrealised_rent_conditions_met=True)]),
                 "INCONSISTENT_INPUT", f + "unrealised_rent")
        self.bad(case([prop(typ="DEEMED_LET_OUT", vacancy_months=2)]), "INCONSISTENT_INPUT", f + "vacancy_months")
        self.bad(case([prop(pre_construction_interest_total="100000.00")]), "CONSTRUCTION_YEAR_REQUIRED", f + "construction_year_end")
        self.bad(case([prop(typ="SELF_OCCUPIED", interest_paid_current_year="10000.00", loan_purpose="ACQUISITION_OR_CONSTRUCTION",
                            construction_year_end="2023-24")]), "CAPITAL_BORROWED_FY_REQUIRED", f + "capital_borrowed_fy")
        self.bad(case([prop(typ="SELF_OCCUPIED", interest_paid_current_year="10000.00", loan_purpose="ACQUISITION_OR_CONSTRUCTION",
                            capital_borrowed_fy="2021-22")]), "CONSTRUCTION_YEAR_REQUIRED", f + "construction_year_end")

    def test_new_regime_self_occupied_needs_no_loan_purpose(self):
        out = ri.compute(case([prop(typ="SELF_OCCUPIED", interest_paid_current_year="10000.00")], regime="NEW"))
        self.assertEqual(hp(out)["net"], "0.00")
        self.assertEqual([w["code"] for w in out["warnings"]], ["INTEREST_DISALLOWED_NEW_REGIME"])


class TestScopeBlocks(unittest.TestCase):
    def code(self, c, params=None):
        out = ri.compute(c, params)
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertIsNone(out["results"])
        return out["scope_blocked"]["code"]

    def test_period(self):
        c = case([])
        c["period"]["act"] = "ITA_2025"
        self.assertEqual(self.code(c), "PERIOD_NOT_SUPPORTED")
        c = case([])
        c["period"]["tax_year"] = "2026-27"
        self.assertEqual(self.code(c), "PERIOD_NOT_SUPPORTED")

    def test_unmodelled_and_mixed_and_tax(self):
        self.assertEqual(self.code(case([], osr(has_unmodelled_receipts=True))), "UNMODELLED_OTHER_SOURCES")
        self.assertEqual(self.code(case([prop(typ="SELF_OCCUPIED", loan_purpose="MIXED")])), "MIXED_LOAN_PURPOSE")
        self.assertEqual(self.code(case([prop(rent_received_or_receivable="100.00", municipal_taxes_paid="100.01")])), "MUNICIPAL_TAX_EXCEEDS_VALUE")

    def test_third_property_deemed_let_out_with_raised_limit(self):
        # Hand derivation (limit raised to 3 only in this test): HP1 self-occupied, interest 100000.00 allowed (cap 200000.00) -> -100000.00.
        # HP2 self-occupied, no interest -> 0.00. HP3 deemed let-out: ER = max(300000.00, 0.00) = 300000.00; GAV 300000.00;
        # NAV = 300000.00 - 10000.00 = 290000.00; 30% = 87000.00; income 203000.00. Net = 203000.00 - 100000.00 = 103000.00.
        params = dict(ri._DEFAULT_PARAMS)
        params["max_properties_in_scope"] = 3
        c = case([prop(pid="HP1", typ="SELF_OCCUPIED", interest_paid_current_year="100000.00", **SOPX),
                  prop(pid="HP2", typ="SELF_OCCUPIED", **SOPX),
                  prop(pid="HP3", typ="DEEMED_LET_OUT", municipal_value="300000.00", municipal_taxes_paid="10000.00")])
        out = ri.compute(c, params)
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
        rows = hp(out)["properties"]
        self.assertEqual([r["income"] for r in rows], ["-100000.00", "0.00", "203000.00"])
        self.assertEqual(rows[2]["gross_annual_value"], "300000.00")
        self.assertEqual(hp(out)["net"], "103000.00")
        self.assertEqual(hp(out)["aggregation_amount"], "103000.00")
        self.assertEqual(self.code(c), "MORE_THAN_TWO_PROPERTIES")

    def test_three_self_occupied_blocked_with_raised_limit(self):
        params = dict(ri._DEFAULT_PARAMS)
        params["max_properties_in_scope"] = 3
        c = case([prop(pid="HP%d" % i, typ="SELF_OCCUPIED") for i in (1, 2, 3)])
        self.assertEqual(self.code(c, params), "MORE_THAN_TWO_SELF_OCCUPIED")
        c2 = case([prop(pid="HP1", typ="SELF_OCCUPIED"), prop(pid="HP2", typ="SELF_OCCUPIED"), prop(pid="HP3", typ="DEEMED_LET_OUT")])
        self.assertEqual(ri.compute(c2, params)["status"], "CALCULATED_UNAPPROVED")


class TestProperties(unittest.TestCase):
    def setUp(self):
        self.rnd = random.Random(20261206)

    def test_self_occupied_cap_never_exceeded(self):
        for _ in range(200):
            paise = self.rnd.randrange(1, 60000000)
            out = ri.compute(case([prop(typ="SELF_OCCUPIED", interest_paid_current_year=m(paise), **SOPX)]))
            got = Decimal(hp(out)["properties"][0]["interest_deduction"])
            self.assertLessEqual(got, Decimal("200000.00"))
            self.assertEqual(got, min(Decimal(m(paise)), Decimal("200000.00")))
            out_new = ri.compute(case([prop(typ="SELF_OCCUPIED", interest_paid_current_year=m(paise), **SOPX)], regime="NEW"))
            self.assertEqual(hp(out_new)["net"], "0.00")

    def test_income_never_falls_when_rent_rises(self):
        for _ in range(40):
            mv, fr = m(self.rnd.randrange(0, 4000000)), m(self.rnd.randrange(0, 4000000))
            sr = self.rnd.choice(["0.00", m(self.rnd.randrange(1, 4000000))])
            prev = None
            for rent in sorted(self.rnd.randrange(0, 6000000) for _ in range(8)):
                out = ri.compute(case([prop(rent_received_or_receivable=m(rent), municipal_value=mv, fair_rent=fr, standard_rent=sr)]))
                inc = Decimal(hp(out)["net"])
                if prev is not None:
                    self.assertGreaterEqual(inc, prev)
                prev = inc

    def test_loss_split_adds_up(self):
        for _ in range(200):
            rent, interest = self.rnd.randrange(0, 5000000), self.rnd.randrange(0, 90000000)
            c = case([prop(rent_received_or_receivable=m(rent), interest_paid_current_year=m(interest))])
            h = hp(ri.compute(c))
            loss = -Decimal(h["net"]) if Decimal(h["net"]) < 0 else Decimal("0.00")
            self.assertEqual(Decimal(h["loss_set_off_allowed_current_year"]) + Decimal(h["loss_carry_forward_candidate"]), loss)
            self.assertLessEqual(Decimal(h["loss_set_off_allowed_current_year"]), Decimal("200000.00"))
            hn = hp(ri.compute(case(c["house_properties"], regime="NEW")))
            self.assertEqual((hn["loss_set_off_allowed_current_year"], hn["loss_carry_forward_candidate"]), ("0.00", "0.00"))
            self.assertEqual(Decimal(hn["loss_lapsed_new_regime"]), loss)

    def test_gifts_all_or_nothing(self):
        for _ in range(200):
            paise = self.rnd.randrange(0, 20000000)
            comp = ri.compute(case([], osr(gifts_non_relative_total=m(paise))))["results"]["other_sources"]["components"]
            expect = m(paise) if paise > 5000000 else "0.00"
            self.assertEqual(comp["gifts_taxable"], expect)

    def test_family_pension_limits(self):
        for _ in range(200):
            paise = self.rnd.randrange(0, 30000000)
            old = ri.compute(case([], osr(family_pension=m(paise))))["results"]["other_sources"]["components"]
            new = ri.compute(case([], osr(family_pension=m(paise)), regime="NEW"))["results"]["other_sources"]["components"]
            for comp, cap in ((old, Decimal("15000.00")), (new, Decimal("25000.00"))):
                ded = Decimal(comp["family_pension_deduction"])
                self.assertLessEqual(ded, cap)
                self.assertLessEqual(ded, (Decimal(m(paise)) / 3) + Decimal("0.005"))
                self.assertEqual(Decimal(comp["family_pension_taxable"]), Decimal(m(paise)) - ded)
            self.assertGreaterEqual(Decimal(new["family_pension_deduction"]), Decimal(old["family_pension_deduction"]))

    def test_net_is_sum_of_property_incomes(self):
        for _ in range(100):
            props = [prop(pid="HP1", rent_received_or_receivable=m(self.rnd.randrange(0, 5000000)), interest_paid_current_year=m(self.rnd.randrange(0, 3000000))),
                     prop(pid="HP2", typ="SELF_OCCUPIED", interest_paid_current_year=m(self.rnd.randrange(1, 30000000)), **SOPX)]
            h = hp(ri.compute(case(props)))
            self.assertEqual(sum(Decimal(r["income"]) for r in h["properties"]), Decimal(h["net"]))

    def test_share_halves_income_when_no_taxes_or_interest(self):
        for _ in range(100):
            rent = m(20000 * self.rnd.randrange(0, 100000))  # an even number of whole rupees
            full = Decimal(hp(ri.compute(case([prop(rent_received_or_receivable=rent)])))["net"])
            half = Decimal(hp(ri.compute(case([prop(rent_received_or_receivable=rent, ownership_share_percent="50")])))["net"])
            self.assertEqual(half * 2, full)


class TestMeta(unittest.TestCase):
    def test_vector_set_meets_the_standard(self):
        ids = [v["vector_id"] for v in VECTORS]
        self.assertEqual(ids, ["V-HPOS-%03d" % i for i in range(1, len(ids) + 1)])
        self.assertGreaterEqual(len(VECTORS), 40)
        kinds = [v["kind"] for v in VECTORS]
        self.assertGreaterEqual(kinds.count("BOUNDARY"), 8)
        self.assertGreaterEqual(kinds.count("NEGATIVE") + kinds.count("SCOPE_BLOCKED"), 4)
        for v in VECTORS:
            self.assertTrue(v["derivation"], v["vector_id"])
            if v["kind"] == "BOUNDARY":
                self.assertTrue(v.get("boundary_of"), v["vector_id"])
        covered = {r for v in VECTORS for r in v["rule_ids"]}
        self.assertEqual(covered, {r["rule_id"] for r in RULES})

    def test_rules_and_sources_are_consistent(self):
        source_ids = {s["id"] for s in SOURCES}
        self.assertEqual(len(source_ids), len(SOURCES))
        for s in SOURCES:
            self.assertEqual(set(s), {"id", "citation", "url", "kind", "reading", "checked_on", "note"})
            self.assertIn(s["reading"], ("PRIMARY_TEXT_READ", "OFFICIAL_SUMMARY_READ", "SECONDARY_SOURCE", "MEMORY_ONLY"))
            self.assertIn(s["kind"], ("STATUTE", "RULE", "NOTIFICATION", "CIRCULAR", "FORM_INSTRUCTION", "OFFICIAL_PAGE", "STANDARD", "OTHER"))
        names = []
        for r in RULES:
            self.assertEqual(set(r), {"rule_id", "title", "statement", "legal_basis", "applies_if", "formula", "parameters", "edge_cases", "status"})
            self.assertIn(r["status"], ("VERIFIED_FROM_PRIMARY", "NEEDS_VERIFICATION"))
            self.assertTrue(r["legal_basis"]["ita_2025"] == "UNMAPPED" or isinstance(r["legal_basis"]["ita_2025"], list))
            for sid in r["legal_basis"]["ita_1961"]:
                self.assertIn(sid, source_ids)
            if r["status"] == "VERIFIED_FROM_PRIMARY":
                self.assertTrue(any(next(s for s in SOURCES if s["id"] == sid)["reading"] == "PRIMARY_TEXT_READ" for sid in r["legal_basis"]["ita_1961"]), r["rule_id"])
            for name, p in r["parameters"].items():
                names.append(name)
                self.assertEqual(set(p), {"value", "unit", "effective_from", "effective_to", "source"})
                self.assertIn(p["source"], source_ids)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(sorted(names), sorted(ri._DEFAULT_PARAMS))

    def test_claims_and_wording(self):
        self.assertEqual(PACK["status"], "DRAFT_UNAPPROVED")
        self.assertEqual(set(PACK["claims"]), {"independent_ca_approved", "official_utility_verified", "filing_ready", "public_release_authorized", "measured_scale_claim"})
        self.assertFalse(any(PACK["claims"].values()))
        banned = re.compile(r"(\b(is|are|was|been) (ca[- ])?approved\b|verified by (a )?ca|filing[- ]ready|production[- ]ready)", re.I)
        for name in ("README.md", "OPEN_QUESTIONS.md", "rules.json", "sources.json", "pack.json", "vectors.json"):
            with open(os.path.join(HERE, name), "r", encoding="utf-8") as fh:
                self.assertIsNone(banned.search(fh.read()), name)

    def test_code_has_no_forbidden_calls_or_floats(self):
        with open(os.path.join(HERE, "reference_impl.py"), "r", encoding="utf-8") as fh:
            src = fh.read()
        for token in ("subprocess", "os.system", "eval(", "exec(", "pickle", "ctypes", "socket", "urllib", "http.client", "requests", "float(", "import random", "environ", "time.time"):
            self.assertNotIn(token, src, token)

    def test_pack_layout_and_real_ici_wiring(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("hpos_reference_model", os.path.join(HERE, "reference_model.py"))
        rm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rm)

        for name in ("SPEC.md", "DESIGN.md", "DECISIONS.md", "GAPS.md", "scenarios.json", "make_manifest.py", "reference_model.py"):
            self.assertTrue(os.path.isfile(os.path.join(HERE, name)), name)

        vdir = os.path.join(HERE, "examples", "valid")
        idir = os.path.join(HERE, "examples", "invalid")
        self.assertGreaterEqual(len(os.listdir(vdir)), 12)
        self.assertGreaterEqual(len(os.listdir(idir)), 1)
        for fn in sorted(os.listdir(vdir)):
            with open(os.path.join(vdir, fn), "rb") as fh:
                out = rm.run_json(fh.read())
            self.assertIn(out["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"), fn)
        for fn in sorted(os.listdir(idir)):
            with open(os.path.join(idir, fn), "rb") as fh:
                out = rm.run_json(fh.read())
            self.assertEqual(out["status"], "INPUT_REJECTED", fn)

        ici_mod_path = os.path.abspath(os.path.join(HERE, "..", "_contracts", "ICI_0_1", "reference_model.py"))
        if os.path.isfile(ici_mod_path):
            ispec = importlib.util.spec_from_file_location("frozen_ici_for_hpos", ici_mod_path)
            ici_mod = importlib.util.module_from_spec(ispec)
            ispec.loader.exec_module(ici_mod)
            with open(os.path.abspath(os.path.join(HERE, "..", "_contracts", "ICI_0_1", "examples", "valid", "V01_standards_section5_skeleton.json")), "r", encoding="utf-8") as fh:
                base_ici = json.load(fh)
            for fn in sorted(os.listdir(vdir))[:5]:
                with open(os.path.join(vdir, fn), "r", encoding="utf-8") as fh:
                    case_in = json.load(fh)
                h_out = rm.compute(case_in)
                if h_out["status"] != "CALCULATED_UNAPPROVED":
                    continue
                ici_doc = copy.deepcopy(base_ici)
                ici_doc["regime"] = case_in["regime"]
                ici_doc["heads"]["house_property"]["net"] = h_out["results"]["house_property"]["net"]
                ici_doc["heads"]["other_sources"]["normal_rate"] = h_out["results"]["other_sources"]["normal_rate"]
                ici_doc["heads"]["other_sources"]["special"] = h_out["results"]["other_sources"]["special"]
                val_out = ici_mod.compute(ici_doc)
                self.assertTrue(val_out["results"]["valid"], msg=f"{fn}: {val_out['results']['errors']}")


class TestM3FixesAndAdapters(unittest.TestCase):
    """Verify M3 Step 0 confirmed fixes (F-HPOS-01..08), Fraction oracle, 200+ properties, and Section 8 adapters."""

    def test_m3_strict_regex_rejects_newline_leading_zero_unicode_huge(self):
        rm_path = os.path.join(HERE, "reference_model.py")
        import importlib.util
        spec = importlib.util.spec_from_file_location("hpos_rm_m3", rm_path)
        rm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rm)
        for field_val, code in (
            ("100.00\n", "INVALID_MONEY"),
            ("0100.00", "INVALID_MONEY"),
            ("\uff11\uff10\uff10.\uff10\uff10", "INVALID_MONEY"),
            ("9" * 10000 + ".00", "INVALID_MONEY"),
        ):
            c = case([], osr(interest_savings=field_val))
            out = rm.run(c)
            self.assertEqual(out["status"], "INPUT_REJECTED")
            self.assertEqual(out["results"]["error"]["code"], code)
        self.assertEqual(rm.run(case([prop(ownership_share_percent="050")]))["results"]["error"]["code"], "INVALID_PERCENT")
        self.assertEqual(rm.run(case([prop(ownership_share_percent="50\n")]))["results"]["error"]["code"], "INVALID_PERCENT")
        self.assertEqual(rm.run(case([prop(construction_year_end="2023-24\n")]))["results"]["error"]["code"], "INVALID_FY")
        bad_dt = case([])
        bad_dt["as_of"] = "2026-12-08\n"
        self.assertEqual(rm.run(bad_dt)["results"]["error"]["code"], "INVALID_DATE")

    def test_m3_run_json_strict_parser(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("hpos_rm_m3", os.path.join(HERE, "reference_model.py"))
        rm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rm)
        raw_base = json.dumps(case([]))
        for bad_raw, exp_code in (
            ("\ufeff" + raw_base, "BAD_JSON"),
            (raw_base.replace('"regime": "OLD"', '"regime": "NEW", "regime": "OLD"', 1), "DUPLICATE_KEY"),
            (raw_base.replace('"0.00"', "0.0", 1), "BAD_NUMBER"),
            (raw_base.replace('"0.00"', "NaN", 1), "BAD_NUMBER"),
            (" " * 600000, "BODY_TOO_LARGE"),
            ('{"a":' * 20 + "1" + "}" * 20, "BAD_JSON"),
        ):
            out = rm.run_json(bad_raw)
            self.assertEqual(out["status"], "INPUT_REJECTED", msg=exp_code)
            self.assertEqual(out["results"]["error"]["code"], exp_code)

    def test_m3_two_sop_aggregate_cap_seeded_220_and_fraction_oracle(self):
        from fractions import Fraction
        rnd = random.Random(12345)
        for _ in range(220):
            i1 = rnd.randrange(0, 35000000)
            i2 = rnd.randrange(0, 35000000)
            use_basic_1 = rnd.choice((True, False))
            use_basic_2 = rnd.choice((True, False))
            p1 = prop("HP1", "SELF_OCCUPIED", interest_paid_current_year=m(i1),
                      **({"loan_purpose": "REPAIR_RENEWAL_RECONSTRUCTION"} if use_basic_1 else SOPX))
            p2 = prop("HP2", "SELF_OCCUPIED", interest_paid_current_year=m(i2),
                      **({"loan_purpose": "REPAIR_RENEWAL_RECONSTRUCTION"} if use_basic_2 else SOPX))
            out = ri.compute(case([p1, p2], regime="OLD"))
            self.assertEqual(out["status"], "CALCULATED_UNAPPROVED")
            # Exact Fraction oracle for s.24(b) aggregate cap
            rem = Fraction(200000)
            tot_allowed = Fraction(0)
            for idx, (amt_p, basic) in enumerate(((i1, use_basic_1), (i2, use_basic_2))):
                amt = Fraction(amt_p, 100)
                cap_ind = Fraction(30000 if basic else 200000)
                cap = min(cap_ind, rem)
                kept = min(amt, cap)
                rem -= kept
                tot_allowed += kept
                self.assertEqual(Fraction(hp(out)["properties"][idx]["interest_deduction"]), kept)
            self.assertEqual(Fraction(hp(out)["net"]), -tot_allowed)
            self.assertLessEqual(tot_allowed, Fraction(200000))

    def test_m3_localcontext_and_missing_param_fail_closed(self):
        import decimal
        import importlib.util
        spec = importlib.util.spec_from_file_location("hpos_rm_m3", os.path.join(HERE, "reference_model.py"))
        rm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rm)
        saved_prec = decimal.getcontext().prec
        decimal.getcontext().prec = 42
        try:
            self.assertEqual(rm.run(case([]))["status"], "CALCULATED_UNAPPROVED")
            self.assertEqual(decimal.getcontext().prec, 42)
        finally:
            decimal.getcontext().prec = saved_prec

        base_c = case([prop("HP1", "LET_OUT", rent_received_or_receivable="240000.00")])
        for key in sorted(ri._DEFAULT_PARAMS):
            broken = dict(ri._DEFAULT_PARAMS)
            del broken[key]
            out = rm.run(base_c, params=broken)
            self.assertEqual(out["status"], "INPUT_REJECTED", msg=key)
            self.assertEqual(out["results"]["error"]["code"], "MISSING_PARAMETER")
        out_empty = rm.run_json(json.dumps(base_c), params={})
        self.assertEqual(out_empty["results"]["error"]["code"], "MISSING_PARAMETER")

    def test_m3_reading_levels_not_overclaimed_on_fragments(self):
        for s in SOURCES:
            if "fragment" in s["note"].lower():
                self.assertNotEqual(s["reading"], "PRIMARY_TEXT_READ", s["id"])

    def test_m3_adapters_and_ici_parity(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("hpos_rm_m3", os.path.join(HERE, "reference_model.py"))
        rm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rm)

        sample_ri = {
            "return_input_version": "1.0",
            "period": dict(PERIOD),
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1964-06-01"},
            "regime": "OLD",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
            "house_properties": [prop("HP1", "LET_OUT", rent_received_or_receivable="200000.00", municipal_taxes_paid="10000.00", interest_paid_current_year="50000.00")],
            "other_sources": osr(interest_savings="10000.00", family_pension="30000.00"),
            "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
            "fact_status": {"house_property": "CONFIRMED", "other_sources": "CONFIRMED"},
        }
        adapted = rm.from_return_input(sample_ri)
        res = rm.run(adapted)
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        frag = rm.to_ici_part(res)
        self.assertEqual(frag["heads"]["house_property"]["net"], "83000.00")
        self.assertEqual(frag["heads"]["other_sources"]["normal_rate"], "30000.00")

        ri_dir = os.path.abspath(os.path.join(HERE, "..", "_contracts", "RETURN_INPUT_V1", "examples", "valid"))
        ici_path = os.path.abspath(os.path.join(HERE, "..", "_contracts", "ICI_0_1", "reference_model.py"))
        if os.path.isdir(ri_dir) and os.path.isfile(ici_path):
            ispec = importlib.util.spec_from_file_location("frozen_ici_hpos_m3", ici_path)
            ici_mod = importlib.util.module_from_spec(ispec)
            ispec.loader.exec_module(ici_mod)
            for fn in ("V01_zero_confirmed.json", "V07_self_occupied_house_property.json", "V08_let_out_and_deemed_let_out_hpos.json"):
                with open(os.path.join(ri_dir, fn), "r", encoding="utf-8") as fh:
                    ri_doc = json.load(fh)
                h_in = rm.from_return_input(ri_doc, regime="OLD")
                h_out = rm.run(h_in)
                self.assertEqual(h_out["status"], "CALCULATED_UNAPPROVED", msg=fn)
                ici_doc = rm.to_ici_part(h_out, return_input=ri_doc, regime="OLD")
                self.assertTrue(ici_mod.compute(ici_doc)["results"]["valid"], msg=fn)
                # Ensure bad ICI mutation is caught by frozen ICI validator
                bad_ici = copy.deepcopy(ici_doc)
                bad_ici["ici_version"] = "0.2"
                self.assertFalse(ici_mod.compute(bad_ici)["results"]["valid"])


if __name__ == "__main__":
    unittest.main()
