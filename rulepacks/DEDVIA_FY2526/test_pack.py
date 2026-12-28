"""Tests for DEDVIA_FY2526.  Run:  python3 -I test_pack.py   (add -f to stop at the first failure).

Classes run in this order (names are sorted by unittest):
  T1_Vectors    hand-derived vectors from scenarios.json + universal invariants on every output
  T2_Hostile    wrong types, NaN / Infinity / 1e999, duplicate keys, leading zeros, negative zero,
                missing / extra fields, 10 MB input, deep nesting, injection strings, fuzzing
  T3_Meta       parameter / citation / vocabulary integrity, AST scan (no legal constant in code), examples, manifest
  T4_Properties seeded property tests: never negative, monotone, idempotent, order-independent, DUAL == SINGLE ...
This slice has no network or REST interface, so there are no authz / tenant / rate-limit tests (see GAPS.md).
"""
import ast
import copy
import hashlib
import importlib.util
import json
import os
import random
import re
import sys
import unittest
from decimal import Decimal
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = _load("dedvia_reference_model", "reference_model.py")
SRC = _load("dedvia_scenarios_src", "scenarios_src.py")
PACK = M.load_pack(os.path.join(HERE, "pack.json"))
ENG = M.Engine(PACK)
with open(os.path.join(HERE, "scenarios.json"), encoding="utf-8") as _fh:
    SCEN = json.load(_fh)["scenarios"]
with open(os.path.join(HERE, "sources.json"), encoding="utf-8") as _fh:
    SOURCES = json.load(_fh)

# patterns that must never appear in a delivered file (drive links, absolute paths); built from pieces so this file passes its own grep
FORBIDDEN_TEXT = re.compile("|".join(["goo" "gle" + r"\." + "com", "/ho" "me/", "C:" + r"\\" + "Users"]))
ENVELOPE_KEYS = ["pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked"]
MONEY_RE = re.compile(r"^-?[0-9]+\.[0-9]{2}$")
D = Decimal
_CACHE = {}


def make_engine(params=None):
    pack = copy.deepcopy(PACK)
    readings = {}
    if params:
        for key, value in params.get("policy", {}).items():
            pack["parameters"]["product_policy"][key]["value"] = value
        readings = dict(params.get("readings", {}))
    return M.Engine(pack, readings)


def scenario_output(sc):
    if sc["id"] not in _CACHE:
        _CACHE[sc["id"]] = make_engine(sc.get("params")).run(copy.deepcopy(sc["input"]))
    return _CACHE[sc["id"]]


def pair(code, regime):
    return (code, regime or "")


# ------------------------------------------------------------------ universal invariants
def check_invariants(tc, env):
    tc.assertEqual(list(env.keys()), ENVELOPE_KEYS)
    tc.assertEqual(env["pack_id"], "DEDVIA_FY2526")
    tc.assertEqual(env["pack_version"], PACK["pack_version"])
    json.dumps(env)
    if env["status"] == "SCOPE_BLOCKED":
        tc.assertIsNone(env["results"])
        tc.assertEqual(env["warnings"], [])
        tc.assertTrue(env["scope_blocked"])
        return
    tc.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
    tc.assertEqual(env["scope_blocked"], [])
    res = env["results"]
    for flag, value in res["claim_flags"].items():
        tc.assertIs(value, False, flag)
    for regime, r in res["by_regime"].items():
        for key in ("gross_total_income", "special_rate_income_excluded", "deduction_base", "claimed_total",
                    "sum_after_section_caps", "overall_limit_reduction", "chapter_via_allowed",
                    "supportable_sum_after_section_caps", "supportable_overall_limit_reduction",
                    "supportable_chapter_via"):
            tc.assertRegex(r[key], MONEY_RE, key)
            tc.assertGreaterEqual(D(r[key]), 0, key)
        gti, special, base = D(r["gross_total_income"]), D(r["special_rate_income_excluded"]), D(r["deduction_base"])
        tc.assertEqual(base, max(D(0), gti - special))
        total = D(0)
        for line in r["lines"]:
            claimed, allowed, sup = D(line["claimed"]), D(line["allowed"]), D(line["supportable"])
            for key in ("claimed", "allowed", "supportable"):
                tc.assertRegex(line[key], MONEY_RE)
            tc.assertLessEqual(allowed, claimed, line["id"])
            tc.assertLessEqual(sup, claimed, line["id"])
            tc.assertGreaterEqual(allowed, 0)
            total += allowed
            steps = line["cap_steps"]
            if claimed == 0:
                tc.assertEqual(line["line_status"], "NOT_CLAIMED")
            elif allowed == 0:
                tc.assertEqual(line["line_status"], "NOT_ALLOWED")
            elif allowed < claimed:
                tc.assertEqual(line["line_status"], "CAPPED")
            else:
                tc.assertEqual(line["line_status"], "ALLOWED")
            if steps:
                tc.assertEqual(D(steps[0]["before"]), claimed, line["id"])
                for index, step in enumerate(steps):
                    tc.assertIn(step["code"], PACK["vocab"]["reason_codes"])
                    tc.assertGreater(D(step["before"]), D(step["after"]))
                    if index:
                        tc.assertEqual(step["before"], steps[index - 1]["after"])
                tc.assertEqual(D(steps[-1]["after"]), allowed, line["id"])
                tc.assertEqual(line["cap_reason"], steps[-1]["code"])
                tc.assertEqual(line["cap_applied"], steps[-1]["limit"])
            else:
                tc.assertEqual(allowed, claimed)
                tc.assertIsNone(line["cap_reason"])
                tc.assertIsNone(line["cap_applied"])
            tc.assertTrue(line["proof_hint"])
            tc.assertTrue(line["citation_ids"])
        chapter = D(r["chapter_via_allowed"])
        tc.assertEqual(D(r["sum_after_section_caps"]), total)
        tc.assertEqual(chapter, min(total, base))
        tc.assertEqual(D(r["overall_limit_reduction"]), total - chapter)
        tc.assertLessEqual(chapter, total)
        tc.assertLessEqual(D(r["supportable_chapter_via"]), chapter)
        tc.assertEqual(D(r["supportable_chapter_via"]),
                       min(D(r["supportable_sum_after_section_caps"]), base))
        ids = [line["id"] for line in r["lines"]]
        tc.assertEqual(ids[:len(SRC.LINE_ORDER)], SRC.LINE_ORDER)
        if regime == "NEW":
            for line in r["lines"]:
                if line["id"] != "80CCD_2":
                    tc.assertEqual(line["allowed"], "0.00", line["id"])
    for w in env["warnings"]:
        tc.assertIn(w["code"], PACK["vocab"]["warning_codes"])
        tc.assertEqual(w["severity"], PACK["vocab"]["warning_codes"][w["code"]]["severity"])
        tc.assertIn(w["regime"], (None, "OLD", "NEW"))
    for regime, work in env["workings"]["by_regime"].items():
        listed = sorted(a["reading_id"] for a in work["alternatives"])
        warned = sorted(w["reading_id"] for w in env["warnings"] if w.get("reading_id") and w["regime"] == regime)
        tc.assertEqual(listed, warned)
        for alt in work["alternatives"]:
            tc.assertNotEqual(alt["default_total"], alt["alternative_total"])
        if work["alternatives"]:
            tc.assertIsNotNone(work["alternative_total"])
        else:
            tc.assertIsNone(work["alternative_total"])
    if res["document_type"] == "SINGLE":
        only = list(res["by_regime"])
        tc.assertEqual(len(only), 1)
        tc.assertEqual(res["chapter_via_allowed"], res["by_regime"][only[0]]["chapter_via_allowed"])
        tc.assertEqual(env["workings"]["alternative_total"], env["workings"]["by_regime"][only[0]]["alternative_total"])
    else:
        tc.assertEqual(sorted(res["by_regime"]), ["NEW", "OLD"])
        tc.assertNotIn("chapter_via_allowed", res)


# ================================================================== T1: vectors
class T1_Vectors(unittest.TestCase):
    def line_check(self, got, want, where):
        for key in ("claimed", "allowed", "line_status", "cap_reason", "cap_applied", "supportable", "proof_status"):
            if key in want:
                self.assertEqual(got[key], want[key], "%s %s" % (where, key))
        if "steps" in want:
            self.assertEqual([[s["code"], s["limit"], s["before"], s["after"]] for s in got["cap_steps"]],
                             want["steps"], where + " steps")
        if "workings" in want:
            for key, value in want["workings"].items():
                self.assertEqual(got["workings"].get(key), value, "%s workings.%s" % (where, key))
        if "missing_details" in want:
            self.assertEqual(got["missing_details"], want["missing_details"], where + " missing_details")
        if "hint_startswith" in want:
            self.assertTrue(got["proof_hint"].startswith(want["hint_startswith"]), got["proof_hint"])
        for fragment in want.get("hint_contains", []):
            self.assertIn(fragment, got["proof_hint"])
        for fragment, count in want.get("hint_count", {}).items():
            self.assertEqual(got["proof_hint"].count(fragment), count)
        for cid in want.get("citation_includes", []):
            self.assertIn(cid, got["citation_ids"])

    def check(self, sc):
        inp = copy.deepcopy(sc["input"])
        frozen = json.dumps(inp, sort_keys=True)
        env = make_engine(sc.get("params")).run(inp)
        self.assertEqual(json.dumps(inp, sort_keys=True), frozen, "input was mutated")
        exp = sc["expect"]
        check_invariants(self, env)
        self.assertEqual(env["status"], exp["status"], json.dumps(env["scope_blocked"]))
        if exp["status"] == "SCOPE_BLOCKED":
            self.assertEqual(sorted((b["code"], b["path"]) for b in env["scope_blocked"]),
                             sorted(tuple(x) for x in exp["blocked"]))
            for item in env["scope_blocked"]:
                self.assertTrue(item["message"])
            return
        res = env["results"]
        self.assertEqual(res["document_type"], exp.get("dtype", "SINGLE"))
        self.assertEqual(sorted(res["by_regime"]), sorted(exp["regimes"]))
        for regime, want in exp["regimes"].items():
            got = res["by_regime"][regime]
            for key, value in want["fields"].items():
                self.assertEqual(got[key], value, "%s %s" % (regime, key))
            by_id = dict((line["id"], line) for line in got["lines"])
            for lid, line_want in want["lines"].items():
                self.assertIn(lid, by_id)
                self.line_check(by_id[lid], line_want, "%s %s" % (regime, lid))
        self.assertEqual(sorted(pair(w["code"], w["regime"]) for w in env["warnings"]),
                         sorted(pair(c, r) for c, r in exp["warnings"]))
        for regime, items in exp.get("work", {}).items():
            for key, value in items.items():
                self.assertEqual(env["workings"]["by_regime"][regime][key], value, "work %s %s" % (regime, key))
        for regime, total in exp.get("alt", {}).items():
            self.assertEqual(env["workings"]["by_regime"][regime]["alternative_total"], total, "alt " + regime)
            if total is None:
                self.assertEqual(env["workings"]["by_regime"][regime]["alternatives"], [])
        for regime, readings in exp.get("alt_readings", {}).items():
            self.assertEqual(sorted(a["reading_id"] for a in env["workings"]["by_regime"][regime]["alternatives"]),
                             readings)
        if "lines_order" in exp:
            got_ids = [line["id"] for line in res["by_regime"][sorted(exp["regimes"])[0]]["lines"]]
            self.assertEqual(got_ids, exp["lines_order"])


def _make_vector_test(sc):
    def test(self):
        self.check(sc)
    test.__doc__ = "%s %s" % (sc["id"], sc["title"])
    return test


for _sc in SCEN:
    setattr(T1_Vectors, "test_" + _sc["id"].replace("-", "_"), _make_vector_test(_sc))


class T1_VectorMeta(unittest.TestCase):
    def test_vector_counts_per_group(self):
        groups = {}
        for sc in SCEN:
            groups[sc["group"]] = groups.get(sc["group"], 0) + 1
        self.assertGreaterEqual(len(SCEN), 12)
        for group in ("C80", "CCE", "CCD", "REG", "D80", "DIS", "E80", "G80", "GG", "TT", "OVR", "SUP", "IN"):
            self.assertGreaterEqual(groups.get(group, 0), 4, group)
        self.assertEqual(groups.get("RDG"), 20)
        for rd in ("01", "02", "03", "04", "05"):
            count = sum(1 for sc in SCEN if sc["id"].startswith("DV-RDG-%s-" % rd))
            self.assertGreaterEqual(count, 4, rd)

    def test_scenarios_json_matches_source(self):
        self.assertEqual(SCEN, json.loads(json.dumps(SRC.build())))

    def test_ages_covered(self):
        ages = set()
        for sc in SCEN:
            ages.add(sc["input"].get("taxpayer", {}).get("age_category"))
        self.assertTrue({"BELOW_60", "SENIOR", "SUPER_SENIOR"} <= ages)

    def test_both_regimes_covered(self):
        regimes = set()
        for sc in SCEN:
            regimes.add(sc["input"].get("regime", "DUAL"))
        self.assertTrue({"OLD", "NEW", "DUAL"} <= regimes)

    def test_each_adr011_reading_changes_a_total_in_a_vector(self):
        seen = set()
        for sc in SCEN:
            for rids in sc["expect"].get("alt_readings", {}).values():
                seen.update(rids)
        self.assertEqual(seen, set(PACK["parameters"]["reading"]))


# ================================================================== T2: hostile input
def set_path(doc, path, value):
    node = doc
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def del_path(doc, path):
    node = doc
    for key in path[:-1]:
        node = node[key]
    del node[path[-1]]


def all_paths(node, prefix=()):
    out = []
    if isinstance(node, dict):
        for key, value in node.items():
            out.append(prefix + (key,))
            out.extend(all_paths(value, prefix + (key,)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            out.append(prefix + (index,))
            out.extend(all_paths(value, prefix + (index,)))
    return out


def full_doc():
    claims = SRC.merge(
        SRC.c80c(("PPF", "100000.00"), ("ELSS", "20000.00")),
        SRC.amt("80CCC", "10000.00"),
        SRC.amt("80CCD_1", "20000.00", basis="EMPLOYEE"),
        SRC.amt("80CCD_1B", "30000.00"),
        SRC.amt("80CCD_2", "40000.00"),
        SRC.d80(sf=SRC.bucket(premium="10000.00", prev="2000.00"),
                parents=SRC.pbucket(premium="15000.00", flag=True)),
        SRC.dd("SEVERE"),
        SRC.ddb("50000.00", "1000.00", senior=True),
        SRC.e80("30000.00", 2),
        {"80GGC": {"contributions": [SRC.pol("5000.00")]}},
        SRC.tt("80TTB", "40000.00"),
        SRC.u80("NORMAL"),
        SRC.gg80("90000.00"),
        SRC.g80(SRC.don("NO_LIMIT_100", "1000.00"), SRC.don("LIMIT_50", "5000.00")),
        SRC.eeb("50000.00", "2021-07-01"),
        SRC.amt("80EEA", "0.00"),
    )
    return SRC.single(age="SENIOR", claims=claims, salary="1500000.00", other="30000.00",
                      context={"salary_basic_da": "700000.00", "employer_type": "OTHER"})


class T2_Hostile(unittest.TestCase):
    def codes(self, env):
        return set(item["code"] for item in env["scope_blocked"])

    def expect_block(self, payload, code, label=""):
        env = ENG.run(payload)
        check_invariants(self, env)
        self.assertEqual(env["status"], "SCOPE_BLOCKED", label)
        self.assertIn(code, self.codes(env), "%s -> %s" % (label, env["scope_blocked"]))
        self.assertNotIn("INTERNAL_ERROR", self.codes(env), label)
        return env

    def test_not_an_object(self):
        for payload in ("[]", "null", "123", '"x"', "true", [], None, 5, 1.5, "not json at all"):  # not money: invalid type fixture
            env = ENG.run(payload)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")
            self.assertTrue(self.codes(env) & {"INPUT_NOT_OBJECT", "INPUT_BAD_JSON"}, repr(payload))

    def test_bad_json_text(self):
        for text in ("", "   ", "{", '{"a":}', "{'a':1}", '{"a":1}garbage', "\ufeff{}", "\ud800", '{"a":1,}'):
            self.expect_block(text, "INPUT_BAD_JSON", repr(text))
        self.expect_block(b"\xff\xfe{}", "INPUT_BAD_JSON", "bad utf-8")
        self.expect_block(bytearray(b"{"), "INPUT_BAD_JSON", "bytearray")

    def test_duplicate_keys(self):
        for text in ('{"a":1,"a":2}', '{"chapter_via":{"claims":{},"claims":{}}}',
                     '{"x":{"y":{"z":1,"z":1}}}'):
            self.expect_block(text, "INPUT_DUPLICATE_KEY", text)

    def test_non_finite_and_floats(self):
        for text in ('{"a":NaN}', '{"a":Infinity}', '{"a":-Infinity}', '[NaN]'):
            self.expect_block(text, "INPUT_NONFINITE_NUMBER", text)
        for text in ('{"a":1e999}', '{"a":1.5}', '{"a":-0.0}', '{"a":0E0}', '{"a":1E-5}', '{"a":150000.00}'):
            self.expect_block(text, "INPUT_FLOAT_NOT_ALLOWED", text)

    def test_huge_integer_literal(self):
        self.expect_block('{"a":' + "9" * 5000 + "}", "INPUT_BAD_JSON", "5000 digits")

    def test_ten_megabyte_input(self):
        big = '{"a":"' + "x" * 10000000 + '"}'
        self.expect_block(big, "INPUT_TOO_LARGE", "str 10 MB")
        self.expect_block(big.encode("utf-8"), "INPUT_TOO_LARGE", "bytes 10 MB")
        self.expect_block('{"a":"' + "\u20ac" * 400000 + '"}', "INPUT_TOO_LARGE", "multi-byte counted in bytes")

    def test_deep_nesting(self):
        self.expect_block("[" * 200000 + "]" * 200000, "INPUT_TOO_DEEP", "arrays")
        self.expect_block('{"a":' * 100000 + "1" + "}" * 100000, "INPUT_TOO_DEEP", "objects")

    def test_many_unknown_keys_are_truncated(self):
        doc = full_doc()
        doc["chapter_via"]["claims"] = dict(("k%d" % i, "0.00") for i in range(50000))
        env = self.expect_block(doc, "INPUT_UNKNOWN_FIELD", "50000 unknown keys")
        self.assertLessEqual(len(env["scope_blocked"]), PACK["parameters"]["product_policy"]["PP_MAX_REPORTED_ERRORS"]["value"])

    def test_money_formats(self):
        bad = {
            "1500": "INPUT_MONEY_FORMAT", "1500.0": "INPUT_MONEY_FORMAT", "1500.000": "INPUT_MONEY_FORMAT",
            "01500.00": "INPUT_MONEY_FORMAT", "00.00": "INPUT_MONEY_FORMAT", "1e5": "INPUT_MONEY_FORMAT",
            "1.5e3": "INPUT_MONEY_FORMAT", "+1.00": "INPUT_MONEY_FORMAT", " 1.00": "INPUT_MONEY_FORMAT",
            "1.00 ": "INPUT_MONEY_FORMAT", "1.00\n": "INPUT_MONEY_FORMAT", "1,000.00": "INPUT_MONEY_FORMAT",
            "-": "INPUT_MONEY_FORMAT", "": "INPUT_MONEY_FORMAT", "NaN": "INPUT_MONEY_FORMAT",
            "Infinity": "INPUT_MONEY_FORMAT", ".50": "INPUT_MONEY_FORMAT", "1.": "INPUT_MONEY_FORMAT",
            "\u0661\u0662\u0663.\u0660\u0660": "INPUT_MONEY_FORMAT", "1.0\u0660": "INPUT_MONEY_FORMAT",
            "--1.00": "INPUT_MONEY_FORMAT", "1.00.00": "INPUT_MONEY_FORMAT", "0x10.00": "INPUT_MONEY_FORMAT",
            "-0.00": "INPUT_MONEY_NEGATIVE_ZERO", "-1.00": "INPUT_MONEY_NEGATIVE",
            "12345678901234567.00": "INPUT_MONEY_TOO_LARGE",
        }
        for value, code in bad.items():
            for path in (("salary", "net"), ("chapter_via", "claims", "80CCC", "amount")):
                doc = full_doc()
                set_path(doc, path, value)
                self.expect_block(doc, code, "%r at %s" % (value, path))
        doc = full_doc()
        set_path(doc, ("house_property", "net"), "-0.00")
        self.expect_block(doc, "INPUT_MONEY_NEGATIVE_ZERO", "negative zero in a signed field")
        for value in (1500, 1500.5, True, None, [], {}, b"1.00"):  # not money: invalid type fixture
            doc = full_doc()
            set_path(doc, ("salary", "net"), value)
            self.expect_block(doc, "INPUT_MONEY_NOT_STRING", repr(value))
        edge = full_doc()
        set_path(edge, ("salary", "net"), "9999999999999999.99")
        self.assertEqual(ENG.run(edge)["status"], "CALCULATED_UNAPPROVED")

    def test_types_enums_ranges(self):
        cases = [
            (("chapter_via", "claims", "80DD", "certificate_held"), "yes", "INPUT_TYPE"),
            (("chapter_via", "claims", "80DD", "certificate_held"), 1, "INPUT_TYPE"),
            (("chapter_via", "claims", "80DD", "disability"), 7, "INPUT_TYPE"),
            (("chapter_via", "claims", "80DD", "disability"), "MILD", "INPUT_ENUM"),
            (("taxpayer", "age_category"), "OLD_AGE", "INPUT_ENUM"),
            (("chapter_via", "claims", "80E", "deduction_year_index"), 1.0, "INPUT_FLOAT_NOT_ALLOWED"),  # not money: invalid type fixture
            (("chapter_via", "claims", "80E", "deduction_year_index"), True, "INPUT_TYPE"),
            (("chapter_via", "claims", "80E", "deduction_year_index"), "3", "INPUT_TYPE"),
            (("chapter_via", "claims", "80E", "deduction_year_index"), 0, "INPUT_INT_RANGE"),
            (("chapter_via", "claims", "80E", "deduction_year_index"), 101, "INPUT_INT_RANGE"),
            (("chapter_via", "claims", "80GG", "months_rented"), 0, "INPUT_INT_RANGE"),
            (("chapter_via", "claims", "80GG", "months_rented"), 13, "INPUT_INT_RANGE"),
            (("chapter_via", "claims", "80C", "items"), "PPF", "INPUT_TYPE"),
            (("chapter_via", "claims", "80C", "items"), [1], "INPUT_NOT_OBJECT"),
            (("chapter_via", "claims", "80C", "items", 0, "type"), "GOLD", "INPUT_ENUM"),
            (("chapter_via", "claims", "80C", "proof"), "maybe", "INPUT_ENUM"),
            (("chapter_via", "claims", "80C"), [], "INPUT_NOT_OBJECT"),
            (("chapter_via", "claims"), [], "INPUT_NOT_OBJECT"),
            (("chapter_via",), "x", "INPUT_NOT_OBJECT"),
            (("taxpayer",), None, "INPUT_NOT_OBJECT"),
            (("regime",), "MIDDLE", "INPUT_ENUM"),
            (("chapter_via", "claims", "80G", "donations", 0, "donee_pan"), "A" * 65, "INPUT_STRING_INVALID"),
            (("chapter_via", "claims", "80G", "donations", 0, "ifsc"), "AB\x00CD", "INPUT_STRING_INVALID"),
            (("chapter_via", "claims", "80G", "donations", 0, "transaction_ref"), 12345, "INPUT_STRING_INVALID"),
            (("chapter_via", "context", "employer_type"), "GOVT", "INPUT_ENUM"),
            (("assessment_year",), "2026-27 ", "PERIOD_MISMATCH"),
            (("ici_version",), "0.1", "ICI_VERSION_UNSUPPORTED"),
            (("document_type",), "TRIPLE", "INPUT_ENUM"),
        ]
        for path, value, code in cases:
            doc = full_doc()
            set_path(doc, path, value)
            payload = json.dumps(doc) if isinstance(value, float) else doc
            self.expect_block(payload, code, "%s=%r" % (path, value))

    def test_list_too_long(self):
        doc = full_doc()
        doc["chapter_via"]["claims"]["80C"]["items"] = [{"type": "PPF", "amount": "1.00"}] * 201
        self.expect_block(doc, "INPUT_LIST_TOO_LONG", "201 items")
        doc["chapter_via"]["claims"]["80C"]["items"] = [{"type": "PPF", "amount": "1.00"}] * 200
        self.assertEqual(ENG.run(doc)["status"], "CALCULATED_UNAPPROVED")

    def test_missing_required_and_unknown_fields(self):
        base = full_doc()
        for path in all_paths(base):
            doc = copy.deepcopy(base)
            del_path(doc, path)
            env = ENG.run(doc)
            check_invariants(self, env)
            self.assertNotIn("INTERNAL_ERROR", self.codes(env), str(path))
            if env["status"] == "SCOPE_BLOCKED":
                self.assertTrue(self.codes(env) <= {"INPUT_MISSING_FIELD", "INPUT_NOT_OBJECT", "INPUT_TYPE",
                                                    "INPUT_MONEY_NOT_STRING"}, "%s %s" % (path, env["scope_blocked"]))
        doc = full_doc()
        doc["chapter_via"]["claims"]["80C"]["surprise"] = "x"
        self.expect_block(doc, "INPUT_UNKNOWN_FIELD", "extra field in claims")
        doc = full_doc()
        doc["capital_gains"]["BITCOIN_X"] = "0.00"
        self.expect_block(doc, "ICI_UNKNOWN_CAPITAL_GAIN_BUCKET", "unknown bucket")
        doc = full_doc()
        doc["unrelated_future_field"] = {"anything": [1, 2, 3]}
        self.assertEqual(ENG.run(doc)["status"], "CALCULATED_UNAPPROVED")
        for key in ("__proto__", "constructor", "$ref", "\u0000", "a" * 5000):
            doc = full_doc()
            doc["chapter_via"]["claims"][key] = {"amount": "1.00"}
            self.expect_block(doc, "INPUT_UNKNOWN_FIELD", repr(key[:10]))

    def test_leading_zeros_in_json_numbers(self):
        for text in ('{"a":007}', '{"a":-01}', '{"a":1_000}', '{"a":0x10}', '{"a":.5}'):
            self.expect_block(text, "INPUT_BAD_JSON", text)

    def test_junk_in_every_position_never_crashes(self):
        base = full_doc()
        junk = [None, True, 0, -1, 1.5, "", "x", "-0.00", [], {}, "9" * 70, 10 ** 30, float("nan"), float("inf")]  # not money: invalid type fixture
        count = 0
        for path in all_paths(base):
            for value in junk:
                doc = copy.deepcopy(base)
                set_path(doc, path, value)
                env = ENG.run(doc)
                self.assertNotIn("INTERNAL_ERROR", self.codes(env), "%s <- %r" % (path, value))
                self.assertIn(env["status"], ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"))
                if env["status"] == "CALCULATED_UNAPPROVED":
                    check_invariants(self, env)
                count += 1
        self.assertGreater(count, 1000)

    def test_seeded_fuzz_of_valid_documents(self):
        rng = random.Random(20261212)
        junk = [None, True, "", "x", "1.00", "-5.00", 7, 2.5, [], {}, ["a"], {"b": 1}, "9" * 30, "NaN"]  # not money: invalid type fixture
        for _ in range(300):
            doc = full_doc()
            for _hit in range(rng.randint(1, 4)):
                path = rng.choice(all_paths(doc))
                try:
                    set_path(doc, path, rng.choice(junk))
                except (KeyError, IndexError, TypeError):
                    continue
            env = ENG.run(json.dumps(doc, default=str, allow_nan=True))
            self.assertNotIn("INTERNAL_ERROR", self.codes(env))
            check_invariants(self, env)

    def test_donation_strings_are_never_echoed(self):
        doc = full_doc()
        marks = {"ZZZZZ9999Z": ("80G", "donations", 0, "donee_pan"),
                 "TXNMARKER123": ("80G", "donations", 0, "transaction_ref"),
                 "MARKERPARTYXYZ": ("80GGC", "contributions", 0, "party_name"),
                 "<script>alert(1)</script>": ("80G", "donations", 1, "donee_pan"),
                 "'; DROP TABLE users; --": ("80GGC", "contributions", 0, "transaction_ref")}
        for text, path in marks.items():
            set_path(doc["chapter_via"]["claims"], path, text)
        env = ENG.run(doc)
        self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
        blob = json.dumps(env)
        for text in marks:
            self.assertNotIn(text, blob)
            self.assertNotIn(json.dumps(text)[1:-1], blob)

    def test_run_is_pure(self):
        doc = full_doc()
        frozen = json.dumps(doc, sort_keys=True)
        first = ENG.run(doc)
        second = ENG.run(json.dumps(doc))
        third = M.run(doc)
        self.assertEqual(json.dumps(doc, sort_keys=True), frozen)
        self.assertEqual(M.canonical(first), M.canonical(second))
        self.assertEqual(M.canonical(first), M.canonical(third))

    def test_unexpected_exception_gives_no_figures(self):
        class Broken(M.Engine):
            def _run(self, doc):
                raise ZeroDivisionError("boom")
        env = Broken(PACK).run(full_doc())
        check_invariants(self, env)
        self.assertEqual(env["status"], "SCOPE_BLOCKED")
        self.assertEqual([b["code"] for b in env["scope_blocked"]], ["INTERNAL_ERROR"])
        self.assertIsNone(env["results"])
        self.assertNotIn("boom", json.dumps(env))

    def test_workings_list_the_excluded_special_rate_buckets(self):
        doc = SRC.single(claims={}, salary="1.00", cg={"VDA_115BBH": "5.00"})
        default = ENG.run(doc)["workings"]["by_regime"]["OLD"]["special_rate_buckets_excluded"]
        self.assertEqual(default, sorted(["STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION",
                                          "WINNINGS_115BB", "VDA_115BBH"]))
        alt = make_engine({"readings": {"RD-01": "VDA_IN_BASE"}}).run(doc)["workings"]["by_regime"]["OLD"]
        self.assertNotIn("VDA_115BBH", alt["special_rate_buckets_excluded"])

    def test_command_line_entry_point(self):
        import contextlib
        import io
        path = os.path.join(HERE, "examples", "valid", "E05_overall_limit_binding.input.json")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = M.main(["reference_model.py", path])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["status"], "CALCULATED_UNAPPROVED")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(M.main(["reference_model.py"]), 1)
        self.assertIn("usage", out.getvalue())

    def test_schema_dsl_rejects_an_unknown_node(self):
        with self.assertRaises(ValueError):
            ENG._v(("nonsense",), 1, "$", [])

    def test_flags_never_true(self):
        env = ENG.run(full_doc())
        self.assertTrue(env["results"]["claim_flags"])
        self.assertFalse(any(env["results"]["claim_flags"].values()))
        self.assertFalse(any(PACK["claim_flags"].values()))
        self.assertEqual(PACK["status"], "DRAFT_UNAPPROVED")


# ================================================================== T3: meta / integrity
def source_constants():
    with open(os.path.join(HERE, "reference_model.py"), encoding="utf-8") as fh:
        text = fh.read()
    return text, ast.parse(text)


class T3_Meta(unittest.TestCase):
    def test_no_legal_constant_in_code(self):
        _text, tree = source_constants()
        bad = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                if node.value not in (0, 1) or isinstance(node.value, float):
                    bad.append((node.lineno, node.value))
        self.assertEqual(bad, [], "numeric literals other than 0 and 1 are legal-constant suspects")

    def test_no_float_no_clock_no_random(self):
        _text, tree = source_constants()
        names = set()
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                names.add(node.id)
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            if isinstance(node, ast.ImportFrom):
                imports.add(node.module)
        self.assertNotIn("float", names)
        self.assertEqual(imports, {"decimal", "json", "os", "re", "sys"})

    def test_pack_json_has_no_floats_and_flags_false(self):
        def no_float(text):
            raise AssertionError("float in pack.json: " + text)
        with open(os.path.join(HERE, "pack.json"), encoding="utf-8") as fh:
            data = json.load(fh, parse_float=no_float)
        self.assertEqual(data["pack_id"], "DEDVIA_FY2526")
        self.assertEqual(data["status"], "DRAFT_UNAPPROVED")
        self.assertEqual(sorted(data["claim_flags"]), ["approved", "ca_reviewed", "filing_ready",
                                                       "independent_ca_approved", "performance_measured",
                                                       "production_ready"])
        self.assertFalse(any(data["claim_flags"].values()))
        self.assertEqual(data["envelope_keys"], ENVELOPE_KEYS)

    def test_every_legal_parameter_has_citations_and_reading_level(self):
        levels = set(SOURCES["reading_levels"])
        for pid, entry in PACK["parameters"]["legal"].items():
            self.assertIn(entry["kind"], ("money", "rate", "int"), pid)
            self.assertTrue(entry["citations"], pid)
            self.assertIn(entry["reading_level"], levels, pid)
            if entry["kind"] == "money":
                self.assertRegex(entry["value"], MONEY_RE)
            if entry["kind"] == "rate":
                self.assertRegex(entry["value"], r"^[0-9]+\.[0-9]{2}$")
            for cid in entry["citations"]:
                self.assertIn(cid, SOURCES["citations"], "%s -> %s" % (pid, cid))

    def test_every_citation_has_both_acts_and_a_reading_level(self):
        levels = set(SOURCES["reading_levels"])
        for cid, cit in SOURCES["citations"].items():
            for act in ("act_1961", "act_2025"):
                self.assertTrue(cit[act]["ref"], "%s %s" % (cid, act))
                self.assertIn(cit[act]["reading_level"], levels, "%s %s" % (cid, act))
            for sid in cit["sources"]:
                self.assertIn(sid, SOURCES["sources"], cid)
        self.assertEqual(SOURCES["citations"]["CIT_80C"]["act_2025"]["ref"].split()[0], "s.123")
        self.assertTrue(SOURCES["citations"]["CIT_80D"]["act_2025"]["ref"].startswith("s.126"))
        for entry in SOURCES["sources"].values():
            self.assertIn(entry["reading_level"], levels)
            self.assertNotIn("drive.google", json.dumps(entry))

    def test_all_referenced_citations_exist(self):
        def collect(node):
            out = []
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "citations" and isinstance(value, list):
                        out.extend(value)
                    else:
                        out.extend(collect(value))
            elif isinstance(node, list):
                for value in node:
                    out.extend(collect(value))
            return out
        for cid in collect(PACK):
            self.assertIn(cid, SOURCES["citations"], cid)

    def test_reading_parameters_are_well_formed(self):
        for rid, rd in PACK["parameters"]["reading"].items():
            self.assertIn(rd["default"], rd["values"], rid)
            self.assertIn(rd["alternative"], rd["values"], rid)
            self.assertNotEqual(rd["default"], rd["alternative"], rid)
            self.assertIn(rd["warning_code"], PACK["vocab"]["warning_codes"])
            self.assertEqual(rd["reading_level"], "NEEDS_VERIFICATION")
            self.assertTrue(rd["question"])

    def test_regime_tables_and_sections_are_consistent(self):
        claim_keys = set(ENG._claims_schema())
        known = set(s["claim_key"] for s in PACK["sections"]) | set(PACK["unsupported_sections"])
        self.assertEqual(known, claim_keys)
        for regime, table in PACK["regimes"].items():
            self.assertTrue(set(table["allowed_sections"]) <= known, regime)
            self.assertEqual(set(table["rate_80CCD2"]), {"CENTRAL_STATE_GOVT", "OTHER"})
            for pid in table["rate_80CCD2"].values():
                self.assertIn(pid, PACK["parameters"]["legal"])
        self.assertEqual(set(PACK["regimes"]["NEW"]["allowed_sections"]) - set(PACK["unsupported_sections"]), {"80CCD_2"})
        self.assertEqual([s["id"] for s in PACK["sections"]], SRC.LINE_ORDER)
        for section in PACK["sections"]:
            self.assertTrue(section["proof_hint"])
            self.assertTrue(section["citations"])

    def test_rounding_policy_is_a_known_mode(self):
        self.assertIn(PACK["parameters"]["product_policy"]["PP_ROUNDING_MODE"]["value"],
                      ("ROUND_DOWN", "ROUND_HALF_UP", "ROUND_UP", "ROUND_HALF_EVEN"))
        for mode in ("ROUND_DOWN", "ROUND_HALF_UP", "ROUND_UP", "ROUND_HALF_EVEN"):
            env = make_engine({"policy": {"PP_ROUNDING_MODE": mode}}).run(full_doc())
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED", mode)

    def test_every_legal_parameter_and_reading_is_used_by_the_code(self):
        text, tree = source_constants()
        literals = set()
        patterns = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if "%s" in node.value and node.value.startswith(("L_", "PP_")):
                    patterns.append(re.compile("^" + re.escape(node.value).replace("%s", "[A-Z0-9_]+") + "$"))
                else:
                    literals.add(node.value)
        via_tables = set()
        for table in PACK["regimes"].values():
            via_tables.update(table["rate_80CCD2"].values())
        via_tables.update(entry["rate_param"] for entry in PACK["donation_classes"].values())
        for pid in PACK["parameters"]["legal"]:
            self.assertTrue(pid in literals or pid in via_tables or any(p.match(pid) for p in patterns),
                            "unused parameter " + pid)
        for pid in PACK["parameters"]["product_policy"]:
            self.assertIn(pid, literals, "unused policy " + pid)
        for rid in PACK["parameters"]["reading"]:
            self.assertIn(rid, literals, "unused reading " + rid)

    def test_vocabulary_is_complete_and_exercised(self):
        reasons, warns = set(), set()
        for sc in SCEN:
            env = scenario_output(sc)
            for w in env["warnings"]:
                warns.add(w["code"])
            if env["results"]:
                for r in env["results"]["by_regime"].values():
                    for line in r["lines"]:
                        for step in line["cap_steps"]:
                            reasons.add(step["code"])
        self.assertEqual(reasons, set(PACK["vocab"]["reason_codes"]))
        self.assertEqual(warns, set(PACK["vocab"]["warning_codes"]))

    def test_scope_codes_are_all_reachable(self):
        seen = set()
        for sc in SCEN:
            env = scenario_output(sc)
            seen.update(b["code"] for b in env["scope_blocked"])
        for payload in ("", "[]", '{"a":1,"a":1}', '{"a":NaN}', '{"a":1.5}', "[" * 200000 + "]" * 200000,
                        '{"a":"' + "x" * 2000000 + '"}'):
            seen.update(b["code"] for b in ENG.run(payload)["scope_blocked"])
        doc = full_doc()
        doc["chapter_via"]["claims"]["80C"]["items"] = [{"type": "PPF", "amount": "1.00"}] * 201
        seen.update(b["code"] for b in ENG.run(doc)["scope_blocked"])
        for path, value in ((("salary", "net"), 1), (("salary", "net"), "1"), (("salary", "net"), "-0.00"),
                            (("salary", "net"), "-1.00"), (("salary", "net"), "1" * 20 + ".00"),
                            (("chapter_via", "claims", "80E", "deduction_year_index"), 0),
                            (("chapter_via", "claims", "80EEB", "loan_sanction_date"), "2021-04-31"),
                            (("chapter_via", "claims", "80G", "donations", 0, "ifsc"), 5),
                            (("chapter_via", "claims", "80DD", "disability"), "X"),
                            (("chapter_via", "claims", "80DD", "certificate_held"), 3)):
            doc = full_doc()
            set_path(doc, path, value)
            seen.update(b["code"] for b in ENG.run(doc)["scope_blocked"])
        bad_pack = copy.deepcopy(PACK)
        del bad_pack["parameters"]["legal"]["L_80EEB_CAP"]
        seen.update(b["code"] for b in M.Engine(bad_pack).run(full_doc())["scope_blocked"])
        class Broken(M.Engine):
            def _run(self, doc):
                raise RuntimeError("x")
        seen.update(b["code"] for b in Broken(PACK).run(full_doc())["scope_blocked"])
        expected = set(PACK["vocab"]["scope_codes"])
        self.assertEqual(expected - seen, set(), "scope codes never produced")
        self.assertTrue(seen <= set(PACK["vocab"]["scope_codes"]))

    def test_citations_exist_for_every_emitted_line(self):
        env = scenario_output(next(sc for sc in SCEN if sc["id"] == "DV-KS-01"))
        for line in env["results"]["by_regime"]["OLD"]["lines"]:
            for cid in line["citation_ids"]:
                self.assertIn(cid, SOURCES["citations"])

    def test_spec_names_every_parameter_and_code(self):
        with open(os.path.join(HERE, "SPEC.md"), encoding="utf-8") as fh:
            spec = fh.read()
        names = list(PACK["parameters"]["legal"]) + list(PACK["parameters"]["reading"]) + \
            list(PACK["parameters"]["product_policy"]) + list(PACK["vocab"]["reason_codes"]) + \
            list(PACK["vocab"]["warning_codes"]) + list(PACK["vocab"]["scope_codes"])
        for name in names:
            self.assertIn(name, spec, name)
        for word in ("DRAFT_UNAPPROVED", "NOT_MEASURED", "ADR-012", "I16"):
            self.assertIn(word, spec)

    def test_open_questions_carry_both_numbers_and_four_vectors(self):
        def indian(text):
            whole, frac = text.split(".")
            if len(whole) > 3:
                head, tail = whole[:-3], whole[-3:]
                groups = []
                while len(head) > 2:
                    groups.insert(0, head[-2:])
                    head = head[:-2]
                if head:
                    groups.insert(0, head)
                whole = ",".join(groups + [tail])
            return "%s.%s" % (whole, frac)
        with open(os.path.join(HERE, "OPEN_QUESTIONS.md"), encoding="utf-8") as fh:
            doc = fh.read()
        self.assertEqual(indian("100000.00"), "1,00,000.00")
        self.assertEqual(indian("1000000.00"), "10,00,000.00")
        self.assertEqual(indian("94000.00"), "94,000.00")
        for rid in PACK["parameters"]["reading"]:
            number = rid.split("-")[1]
            start = doc.index("## " + rid)
            end = doc.find("\n## ", start + 4)
            end = end if end != -1 else len(doc)
            section = doc[start:end]
            for index in range(1, 5):
                self.assertIn("DV-RDG-%s-0%d" % (number, index), section)
            sc = next(s for s in SCEN if s["id"] == "DV-RDG-%s-01" % number)
            env = scenario_output(sc)
            default = env["results"]["by_regime"]["OLD"]["chapter_via_allowed"]
            alternative = env["workings"]["by_regime"]["OLD"]["alternative_total"]
            self.assertIsNotNone(alternative)
            self.assertIn("Rs " + indian(default), section, rid)
            self.assertIn("Rs " + indian(alternative), section, rid)
            self.assertIn("Question for the CA", section)

    def test_required_files_exist_and_design_is_short(self):
        required = ["DESIGN.md", "SPEC.md", "GAPS.md", "DECISIONS.md", "OPEN_QUESTIONS.md", "pack.json", "sources.json",
                    "scenarios.json", "scenarios_src.py", "reference_model.py", "test_pack.py", "check_mutations.py",
                    "make_examples.py", "make_manifest.py"]
        for name in required:
            self.assertTrue(os.path.exists(os.path.join(HERE, name)), name)
        with open(os.path.join(HERE, "DESIGN.md"), encoding="utf-8") as fh:
            words = len(fh.read().split())
        self.assertLessEqual(words, 1100, "DESIGN.md must stay within about two pages")
        for name in ("SPEC.md", "GAPS.md", "DECISIONS.md", "OPEN_QUESTIONS.md", "DESIGN.md"):
            with open(os.path.join(HERE, name), encoding="utf-8") as fh:
                text = fh.read()
            self.assertIsNone(FORBIDDEN_TEXT.search(text), name)

    def test_examples_match_current_output(self):
        folder = os.path.join(HERE, "examples")
        count = 0
        for sub in ("valid", "invalid"):
            for name in sorted(os.listdir(os.path.join(folder, sub))):
                if name.endswith(".input.json"):
                    base = name[:-len(".input.json")]
                    with open(os.path.join(folder, sub, name), "rb") as fh:
                        data = fh.read()
                    with open(os.path.join(folder, sub, base + ".output.json"), encoding="utf-8") as fh:
                        want = json.load(fh)
                    self.assertEqual(ENG.run(data), want, name)
                    count += 1
        self.assertGreaterEqual(count, 6)

    def test_manifest_matches_files(self):
        if os.environ.get("DEDVIA_SKIP_MANIFEST") == "1":
            self.skipTest("manifest check disabled by the mutation harness")
        path = os.path.join(HERE, "MANIFEST.sha256")
        self.assertTrue(os.path.exists(path), "MANIFEST.sha256 missing")
        listed = {}
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    digest, size, rel = line.rstrip("\n").split(" ", 2)
                    listed[rel] = (digest, int(size))
        for rel, (digest, size) in listed.items():
            full = os.path.join(ROOT, rel)
            with open(full, "rb") as fh:
                data = fh.read()
            self.assertEqual(len(data), size, rel)
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, rel)
        pack_prefix = "rulepacks/DEDVIA_FY2526/"
        for dirpath, dirnames, filenames in os.walk(HERE):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                rel = os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, "/")
                if rel == pack_prefix + "MANIFEST.sha256":
                    continue
                self.assertIn(rel, listed, "not in manifest: " + rel)
        for rel in listed:
            self.assertFalse(rel.startswith("/") or ".." in rel.split("/") or "__pycache__" in rel
                             or rel.startswith("taxdesk/") or ".git/" in rel, rel)


# ================================================================== T4: property tests
INTERESTING = ["0.00", "0.01", "1999.99", "2000.00", "2000.01", "4999.99", "5000.00", "5000.01", "9999.99", "10000.00",
               "10000.01", "24999.99", "25000.00", "25000.01", "39999.99", "40000.00", "40000.01", "49999.99",
               "50000.00", "50000.01", "74999.99", "75000.00", "99999.99", "100000.00", "125000.00", "149999.99",
               "150000.00", "150000.01", "200000.00"]


def rmoney(rng, high=400000):
    if rng.random() < 0.55:  # not money: fuzz probability
        return rng.choice(INTERESTING)
    return "%d.%02d" % (rng.randint(0, high), rng.choice([0, 0, 1, 25, 50, 99]))


def rbody(rng):
    def maybe(p, hi):
        return rmoney(rng, hi) if rng.random() < p else "0.00"
    cg = dict((k, maybe(0.25, 600000)) for k in M.CG_BUCKETS)  # not money: fuzz probability
    return {"salary": rmoney(rng, 3000000) if rng.random() < 0.9 else "0.00", "hp": maybe(0.3, 300000),  # not money: fuzz probability
            "bp": maybe(0.2, 800000), "bps": maybe(0.1, 100000), "cg": cg, "other": maybe(0.4, 200000),  # not money: fuzz probability
            "win": maybe(0.1, 300000)}  # not money: fuzz probability


def rclaims(rng, proof=None):
    def pr():
        return proof or rng.choice(["HAVE", "HAVE", "MISSING", "UNKNOWN"])

    def p(prob):
        return rng.random() < prob
    claims = {}
    if p(0.6):  # not money: fuzz probability
        kinds = sorted(PACK["item_types"])
        claims.update(SRC.c80c(*[(rng.choice(kinds), rmoney(rng)) for _ in range(rng.randint(1, 4))], proof=pr()))
    if p(0.25):  # not money: fuzz probability
        claims.update(SRC.amt("80CCC", rmoney(rng), pr()))
    if p(0.4):  # not money: fuzz probability
        claims.update(SRC.amt("80CCD_1", rmoney(rng), pr(), basis=rng.choice(["EMPLOYEE", "SELF_EMPLOYED"])))
    if p(0.4):  # not money: fuzz probability
        claims.update(SRC.amt("80CCD_1B", rmoney(rng), pr()))
    if p(0.4):  # not money: fuzz probability
        claims.update(SRC.amt("80CCD_2", rmoney(rng), pr()))
    if p(0.55):  # not money: fuzz probability
        sf = SRC.bucket(premium=rmoney(rng), cash=rmoney(rng) if p(0.2) else "0.00",  # not money: fuzz probability
                        prev=rmoney(rng) if p(0.5) else "0.00", med=rmoney(rng) if p(0.3) else "0.00",  # not money: fuzz probability
                        flag=p(0.3), proof=pr()) if p(0.8) else None  # not money: fuzz probability
        pa = SRC.pbucket(premium=rmoney(rng), cash=rmoney(rng) if p(0.2) else "0.00",  # not money: fuzz probability
                         prev=rmoney(rng) if p(0.5) else "0.00", med=rmoney(rng) if p(0.3) else "0.00",  # not money: fuzz probability
                         flag=p(0.4), proof=pr()) if p(0.7) else None  # not money: fuzz probability
        if sf is not None or pa is not None:
            claims.update(SRC.d80(sf, pa))
    if p(0.2):  # not money: fuzz probability
        claims.update(SRC.dd(rng.choice(["NORMAL", "SEVERE"]), p(0.8), p(0.2), p(0.8), pr()))  # not money: fuzz probability
    if p(0.2):  # not money: fuzz probability
        claims.update(SRC.ddb(rmoney(rng), rmoney(rng) if p(0.4) else "0.00", p(0.5), p(0.9), p(0.9), pr()))  # not money: fuzz probability
    if p(0.25):  # not money: fuzz probability
        claims.update(SRC.e80(rmoney(rng), rng.randint(1, 10), p(0.9), p(0.9), pr()))  # not money: fuzz probability
    if p(0.35):  # not money: fuzz probability
        rows = []
        for _ in range(rng.randint(1, 3)):
            rows.append(SRC.don(rng.choice(sorted(PACK["donation_classes"])), rmoney(rng),
                                rng.choice(["CASH", "NON_CASH", "NON_CASH"]), proof=pr(),
                                txn=rng.choice(["TXN1", None]), ifsc=rng.choice([SRC.IFSC, None, "BAD"])))
        claims.update(SRC.g80(*rows))
    if p(0.15):  # not money: fuzz probability
        claims.update({"80GGC": {"contributions": [SRC.pol(rmoney(rng), rng.choice(["CASH", "NON_CASH"]), proof=pr())
                                                   for _ in range(rng.randint(1, 2))]}})
    if p(0.25):  # not money: fuzz probability
        claims.update(SRC.tt("80TTA", rmoney(rng), pr()))
    if p(0.25):  # not money: fuzz probability
        claims.update(SRC.tt("80TTB", rmoney(rng), pr()))
    if p(0.15):  # not money: fuzz probability
        claims.update(SRC.u80(rng.choice(["NORMAL", "SEVERE"]), p(0.85), pr()))  # not money: fuzz probability
    if p(0.25):  # not money: fuzz probability
        claims.update(SRC.gg80(rmoney(rng), rng.randint(1, 12), p(0.1), p(0.1), p(0.1), p(0.9), pr()))  # not money: fuzz probability
    if p(0.2):  # not money: fuzz probability
        claims.update(SRC.eeb(rmoney(rng),
                              rng.choice(["2019-03-31", "2019-04-01", "2021-06-15", "2023-03-31", "2023-04-01"]),
                              p(0.85), p(0.85), pr()))  # not money: fuzz probability
    if p(0.05):  # not money: fuzz probability
        claims.update(SRC.amt(rng.choice(["80EE", "80EEA", "80GGA", "80QQB", "80RRB"]), rmoney(rng), pr()))
    return claims


def rdoc(rng, proof=None, regime=None, dtype=None):
    claims = rclaims(rng, proof)
    context = {"salary_basic_da": rmoney(rng, 2000000), "employer_type": rng.choice(["OTHER", "CENTRAL_STATE_GOVT"])}
    age = rng.choice(["BELOW_60", "BELOW_60", "SENIOR", "SUPER_SENIOR"])
    dtype = dtype or rng.choice(["SINGLE", "SINGLE", "DUAL"])
    if dtype == "DUAL":
        return SRC.dual(rbody(rng), rbody(rng), age=age, claims=claims, context=context)
    return SRC.single(regime=regime or rng.choice(["OLD", "OLD", "NEW"]), age=age, claims=claims, context=context,
                      **rbody(rng))


def corpus(count, seed, **kw):
    rng = random.Random(seed)
    return [rdoc(rng, **kw) for _ in range(count)]


class T4_Properties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = corpus(150, 20261212)
        cls.outs = [ENG.run(copy.deepcopy(d)) for d in cls.docs]

    def test_corpus_is_mostly_calculable(self):
        ok = sum(1 for env in self.outs if env["status"] == "CALCULATED_UNAPPROVED")
        self.assertGreater(ok, 90)
        blocked = set(b["code"] for env in self.outs for b in env["scope_blocked"])
        self.assertTrue(blocked <= {"SECTION_NOT_SUPPORTED_M1"}, blocked)

    def test_invariants_never_negative_and_consistent(self):
        for env in self.outs:
            check_invariants(self, env)

    def test_idempotent_and_text_equivalent(self):
        for doc, env in zip(self.docs[:60], self.outs[:60]):
            self.assertEqual(M.canonical(ENG.run(copy.deepcopy(doc))), M.canonical(env))
            self.assertEqual(M.canonical(ENG.run(json.dumps(doc))), M.canonical(env))

    def test_order_independent_lists(self):
        rng = random.Random(77)
        shuffled = 0
        for doc, env in zip(self.docs, self.outs):
            if env["status"] != "CALCULATED_UNAPPROVED":
                continue
            twin = copy.deepcopy(doc)
            claims = twin["chapter_via"]["claims"]
            touched = False
            if "80C" in claims:
                rng.shuffle(claims["80C"]["items"])
                touched = touched or len(claims["80C"]["items"]) > 1
            if "80G" in claims:
                rng.shuffle(claims["80G"]["donations"])
                touched = touched or len(claims["80G"]["donations"]) > 1
            if "80GGC" in claims:
                rng.shuffle(claims["80GGC"]["contributions"])
            items = list(claims.items())
            rng.shuffle(items)
            twin["chapter_via"]["claims"] = dict(items)
            self.assertEqual(M.canonical(ENG.run(twin)), M.canonical(env))
            shuffled += 1 if touched else 0
        self.assertGreater(shuffled, 10)

    def test_dual_equals_single_per_regime(self):
        rng = random.Random(4242)
        for _ in range(40):
            claims = rclaims(rng)
            context = {"salary_basic_da": rmoney(rng, 2000000), "employer_type": rng.choice(["OTHER", "CENTRAL_STATE_GOVT"])}
            age = rng.choice(["BELOW_60", "SENIOR", "SUPER_SENIOR"])
            new_body, old_body = rbody(rng), rbody(rng)
            both = ENG.run(SRC.dual(new_body, old_body, age=age, claims=claims, context=context))
            singles = dict((regime, ENG.run(SRC.single(regime=regime, age=age, claims=claims, context=context, **body)))
                           for regime, body in (("NEW", new_body), ("OLD", old_body)))
            blocked_any = any(one["status"] == "SCOPE_BLOCKED" for one in singles.values())
            self.assertEqual(both["status"] == "SCOPE_BLOCKED", blocked_any)
            if blocked_any:
                continue
            for regime, one in singles.items():
                self.assertEqual(both["results"]["by_regime"][regime], one["results"]["by_regime"][regime])
                self.assertEqual(both["workings"]["by_regime"][regime], one["workings"]["by_regime"][regime])
                self.assertEqual([w for w in both["warnings"] if w["regime"] == regime],
                                 [w for w in one["warnings"] if w["regime"] == regime])

    def test_supportable_equals_allowed_when_all_proofs_present(self):
        for doc in corpus(60, 555, proof="HAVE"):
            env = ENG.run(doc)
            if env["status"] != "CALCULATED_UNAPPROVED":
                continue
            for r in env["results"]["by_regime"].values():
                self.assertEqual(r["supportable_chapter_via"], r["chapter_via_allowed"])
                self.assertEqual(r["supportable_sum_after_section_caps"], r["sum_after_section_caps"])
                for line in r["lines"]:
                    self.assertEqual(line["supportable"], line["allowed"], line["id"])

    def test_supportable_is_zero_when_no_proof_is_on_hand(self):
        for proof in ("MISSING", "UNKNOWN"):
            for doc in corpus(40, 556, proof=proof):
                env = ENG.run(doc)
                if env["status"] != "CALCULATED_UNAPPROVED":
                    continue
                for r in env["results"]["by_regime"].values():
                    self.assertEqual(r["supportable_chapter_via"], "0.00")
                    for line in r["lines"]:
                        self.assertEqual(line["supportable"], "0.00")

    def test_monotone_in_every_claim_amount(self):
        rng = random.Random(9090)
        checked = 0
        for doc, env in zip(self.docs, self.outs):
            if env["status"] != "CALCULATED_UNAPPROVED" or doc["document_type"] != "SINGLE":
                continue
            claims = doc["chapter_via"]["claims"]
            targets = []
            for key, value in claims.items():
                if key == "80C":
                    targets += [("80C", "items", i, "amount") for i in range(len(value["items"]))]
                elif key in ("80CCC", "80CCD_1", "80CCD_1B", "80CCD_2", "80EE", "80EEA", "80GGA", "80QQB", "80RRB"):
                    targets.append((key, "amount"))
                elif key == "80D":
                    for bucket, body in value.items():
                        if body:
                            targets += [("80D", bucket, f) for f in ("premium", "preventive_checkup", "medical_expenditure")]
                elif key == "80DDB":
                    targets.append((key, "expenditure"))
                elif key in ("80E", "80EEB"):
                    targets.append((key, "interest_paid"))
                elif key == "80G":
                    targets += [("80G", "donations", i, "amount") for i, d in enumerate(value["donations"]) if d["mode"] == "NON_CASH"]
                elif key == "80GG":
                    targets.append((key, "rent_paid"))
                elif key in ("80TTA", "80TTB"):
                    targets.append((key, "interest_income"))
            if not targets:
                continue
            for _ in range(3):
                twin = copy.deepcopy(doc)
                path = ("chapter_via", "claims") + rng.choice(targets)
                node = twin
                for key in path[:-1]:
                    node = node[key]
                delta = D(rng.choice(["0.01", "1.00", "250.00", "5000.00", "100000.00"]))
                node[path[-1]] = format(D(node[path[-1]]) + delta, "f")
                bumped = ENG.run(twin)
                if bumped["status"] != "CALCULATED_UNAPPROVED":
                    continue
                for regime, r in env["results"]["by_regime"].items():
                    self.assertGreaterEqual(D(bumped["results"]["by_regime"][regime]["chapter_via_allowed"]),
                                            D(r["chapter_via_allowed"]), "%s %s" % (path, delta))
                checked += 1
        self.assertGreater(checked, 100)

    def test_monotone_in_income_without_80gg(self):
        rng = random.Random(31337)
        checked = 0
        for doc, env in zip(self.docs, self.outs):
            if env["status"] != "CALCULATED_UNAPPROVED" or doc["document_type"] != "SINGLE":
                continue
            if "80GG" in doc["chapter_via"]["claims"]:
                continue
            twin = copy.deepcopy(doc)
            twin["salary"]["net"] = format(D(twin["salary"]["net"]) + D(rng.choice(["1.00", "5000.00", "300000.00"])), "f")
            bumped = ENG.run(twin)
            for regime, r in env["results"]["by_regime"].items():
                self.assertGreaterEqual(D(bumped["results"]["by_regime"][regime]["chapter_via_allowed"]),
                                        D(r["chapter_via_allowed"]))
            checked += 1
        self.assertGreater(checked, 40)

    def test_amount_lines_are_idempotent_when_allowed_is_fed_back(self):
        rng = random.Random(2468)
        for _ in range(60):
            claims = {}
            claims.update(SRC.c80c(("PPF", rmoney(rng))))
            claims.update(SRC.amt("80CCC", rmoney(rng)))
            claims.update(SRC.amt("80CCD_1", rmoney(rng), basis="EMPLOYEE"))
            claims.update(SRC.amt("80CCD_1B", rmoney(rng)))
            claims.update(SRC.amt("80CCD_2", rmoney(rng)))
            claims.update(SRC.e80(rmoney(rng), 1))
            claims.update(SRC.eeb(rmoney(rng), "2021-05-01"))
            claims.update(SRC.tt("80TTA", rmoney(rng)))
            ctx = {"salary_basic_da": rmoney(rng, 1500000), "employer_type": "OTHER"}
            first = ENG.run(SRC.single(claims=claims, context=ctx, salary=rmoney(rng, 3000000)))
            lines = dict((l["id"], l["allowed"]) for l in first["results"]["by_regime"]["OLD"]["lines"])
            fed = {}
            fed.update(SRC.c80c(("OTHER_80C", lines["80C"])))
            fed.update(SRC.amt("80CCC", lines["80CCC"]))
            fed.update(SRC.amt("80CCD_1", lines["80CCD_1"], basis="EMPLOYEE"))
            fed.update(SRC.amt("80CCD_1B", lines["80CCD_1B"]))
            fed.update(SRC.amt("80CCD_2", lines["80CCD_2"]))
            fed.update(SRC.e80(lines["80E"], 1))
            fed.update(SRC.eeb(lines["80EEB"], "2021-05-01"))
            fed.update(SRC.tt("80TTA", lines["80TTA"]))
            second = ENG.run(SRC.single(claims=fed, context=ctx, salary=first["results"]["by_regime"]["OLD"]["gross_total_income"]))
            again = dict((l["id"], l["allowed"]) for l in second["results"]["by_regime"]["OLD"]["lines"])
            for key in ("80C", "80CCC", "80CCD_1", "80CCD_1B", "80CCD_2", "80E", "80EEB", "80TTA"):
                self.assertEqual(lines[key], again[key], key)
            self.assertEqual(first["results"]["by_regime"]["OLD"]["chapter_via_allowed"],
                             second["results"]["by_regime"]["OLD"]["chapter_via_allowed"])

    def test_new_regime_only_80ccd2(self):
        for doc in corpus(60, 808, regime="NEW", dtype="SINGLE"):
            env = ENG.run(doc)
            if env["status"] != "CALCULATED_UNAPPROVED":
                continue
            for line in env["results"]["by_regime"]["NEW"]["lines"]:
                if line["id"] != "80CCD_2":
                    self.assertEqual(line["allowed"], "0.00", line["id"])

    def test_negative_heads_are_always_blocked(self):
        rng = random.Random(6)
        for _ in range(30):
            doc = rdoc(rng, dtype="SINGLE")
            head = rng.choice([("house_property", "net"), ("business_profession", "net"),
                               ("business_profession", "speculative_net")])
            set_path(doc, head, "-%d.%02d" % (rng.randint(0, 5000), rng.randint(1, 99)))
            env = ENG.run(doc)
            self.assertEqual(env["status"], "SCOPE_BLOCKED")
            self.assertIn("SET_OFF_REQUIRED", set(b["code"] for b in env["scope_blocked"]))

    def test_base_never_exceeds_gti_and_special_income_never_deductible(self):
        for env in self.outs:
            if env["status"] != "CALCULATED_UNAPPROVED":
                continue
            for r in env["results"]["by_regime"].values():
                self.assertLessEqual(D(r["deduction_base"]), D(r["gross_total_income"]))
                self.assertLessEqual(D(r["chapter_via_allowed"]), D(r["deduction_base"]))

    def test_alternative_readings_never_raise_an_error(self):
        for doc in self.docs[:40]:
            for rid, rd in PACK["parameters"]["reading"].items():
                for value in rd["values"]:
                    env = make_engine({"readings": {rid: value}}).run(copy.deepcopy(doc))
                    self.assertNotIn("INTERNAL_ERROR", set(b["code"] for b in env["scope_blocked"]))
                    check_invariants(self, env)


# ================================================================== T5: M2 fixes, 80EEB oracle, and adapters
class T5_M2FixesAndAdapters(unittest.TestCase):
    def test_fraction_oracle_80eeb_and_220_seeded_trials(self):
        rng = random.Random(12345)
        cap_q = Fraction(PACK["parameters"]["legal"]["L_80EEB_CAP"]["value"])
        start_i = int(PACK["parameters"]["legal"]["L_80EEB_SANCTION_START_YYYYMMDD"]["value"])
        end_i = int(PACK["parameters"]["legal"]["L_80EEB_SANCTION_END_YYYYMMDD"]["value"])
        dates = ["2019-03-31", "2019-04-01", "2020-02-29", "2021-07-15", "2023-03-31", "2023-04-01"]
        for _ in range(220):
            regime = rng.choice(["OLD", "NEW"])
            sal_paise = rng.choice([0, 5000000, 12000000, 150000000])
            int_paise = rng.randint(0, 25000000)
            s_date = rng.choice(dates)
            lender = rng.choice([True, False, True, True])
            ev = rng.choice([True, False, True, True])
            proof = rng.choice(["HAVE", "MISSING", "UNKNOWN"])
            sal_str = "%d.%02d" % divmod(sal_paise, 100)
            int_str = "%d.%02d" % divmod(int_paise, 100)
            doc = SRC.single(regime=regime, claims=SRC.eeb(int_str, s_date, lender, ev, proof), salary=sal_str)
            env = ENG.run(doc)
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
            check_invariants(self, env)
            s_int = int(s_date.replace("-", ""))
            if regime == "NEW" or not ev or not lender or not (start_i <= s_int <= end_i):
                line_oracle = Fraction(0)
            else:
                line_oracle = min(Fraction(int_str), cap_q)
            base_q = Fraction(sal_str)
            total_oracle = min(line_oracle, base_q)
            reg_res = env["results"]["by_regime"][regime]
            eeb_line = next(x for x in reg_res["lines"] if x["id"] == "80EEB")
            self.assertEqual(Fraction(eeb_line["allowed"]), line_oracle)
            self.assertEqual(Fraction(reg_res["chapter_via_allowed"]), total_oracle)
            exp_sup = total_oracle if proof == "HAVE" else Fraction(0)
            self.assertEqual(Fraction(reg_res["supportable_chapter_via"]), exp_sup)

    def test_80eeb_date_boundaries_and_hostile_date_inputs(self):
        for dt, allowed in (("2019-03-31", "0.00"), ("2019-04-01", "80000.00"),
                            ("2020-02-29", "80000.00"), ("2023-03-31", "80000.00"),
                            ("2023-04-01", "0.00")):
            env = ENG.run(SRC.single(claims=SRC.eeb("80000.00", dt), salary="1000000.00"))
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED", dt)
            self.assertEqual(env["results"]["chapter_via_allowed"], allowed, dt)
        bad_dates = ["", "2022-02-29", "2020-02-30", "1900-02-29", "2021-00-10", "2021-13-01",
                     "2021-04-31", "2021-05-00", "2021-5-1", "2021/05/01", "2021-05-01\n",
                     " 2021-05-01", "2021-05-01 ", "\u0662\u0660\u0662\u0661-05-01"]
        for bad in bad_dates:
            env = ENG.run(SRC.single(claims=SRC.eeb("50000.00", bad), salary="1000000.00"))
            self.assertEqual(env["status"], "SCOPE_BLOCKED", repr(bad))
            self.assertIn("INPUT_DATE_FORMAT", {b["code"] for b in env["scope_blocked"]}, repr(bad))
        for bad_type in (20210501, None, True, [], {}):
            env = ENG.run(SRC.single(claims=SRC.eeb("50000.00", bad_type), salary="1000000.00"))
            self.assertEqual(env["status"], "SCOPE_BLOCKED", repr(bad_type))
            self.assertIn("INPUT_TYPE", {b["code"] for b in env["scope_blocked"]}, repr(bad_type))

    def test_f_ded_04_preventive_kept_after_bucket_cap(self):
        cases = [
            ("BELOW_60", SRC.bucket(premium="23000.00", prev="5000.00"), None, "2000.00", None),
            ("BELOW_60", SRC.bucket(premium="25000.00", prev="5000.00"), None, "0.00", None),
            ("BELOW_60", SRC.bucket(premium="20000.00", prev="5000.00"), None, "5000.00", None),
            ("SENIOR", SRC.bucket(premium="47000.00", prev="5000.00"), None, "3000.00", None),
            ("BELOW_60", SRC.bucket(premium="24000.00", prev="2000.00"),
             SRC.pbucket(premium="23000.00", prev="3000.00", flag=False), "1000.00", "2000.00"),
        ]
        for age, sf, pa, exp_sf, exp_pa in cases:
            env = ENG.run(SRC.single(age=age, claims=SRC.d80(sf=sf, parents=pa), salary="1000000.00"))
            self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
            lines = dict((l["id"], l) for l in env["results"]["by_regime"]["OLD"]["lines"])
            self.assertEqual(lines["80D_SELF_FAMILY"]["workings"]["preventive_kept"], exp_sf)
            if exp_pa is not None:
                self.assertEqual(lines["80D_PARENTS"]["workings"]["preventive_kept"], exp_pa)

    def test_f_ded_05_missing_parameters_readings_and_policies_fail_closed(self):
        base = full_doc()
        alt_claims = SRC.merge(
            SRC.amt("80CCD_1", "20000.00", basis="SELF_EMPLOYED"),
            SRC.amt("80CCD_2", "40000.00"),
            SRC.d80(sf=SRC.bucket(premium="10000.00", flag=False),
                    parents=SRC.pbucket(premium="15000.00", flag=False)),
            SRC.dd("NORMAL"),
            SRC.ddb("50000.00", "1000.00", senior=False),
            SRC.eeb("20000.00", "2021-02-15"),
            SRC.tt("80TTA", "15000.00"),
            SRC.u80("SEVERE"),
        )
        alt_doc = SRC.dual({"salary": "1500000.00"}, {"salary": "1500000.00"},
                           age="BELOW_60", claims=alt_claims,
                           context={"salary_basic_da": "700000.00", "employer_type": "CENTRAL_STATE_GOVT"})
        ret_sample = {
            "return_input_version": "1.0",
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1966-04-01"},
            "regime": "OLD",
            "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": "500000.00"}],
        }

        def assert_missing_param(bad_pack, pid):
            for candidate in (base, json.dumps(base), alt_doc):
                env = M.Engine(bad_pack).run(copy.deepcopy(candidate) if isinstance(candidate, dict) else candidate)
                check_invariants(self, env)
                if env["status"] == "SCOPE_BLOCKED" and env["scope_blocked"] == [
                    {"code": "MISSING_PARAMETER", "path": "$params." + pid,
                     "message": PACK["vocab"]["scope_codes"]["MISSING_PARAMETER"]}
                ]:
                    return
            with self.assertRaises(M._MissingParameterError, msg=pid):
                M.from_return_input(ret_sample, bad_pack)

        for pid in list(PACK["parameters"]["legal"]):
            bad = copy.deepcopy(PACK)
            del bad["parameters"]["legal"][pid]
            assert_missing_param(bad, pid)
        for rid in list(PACK["parameters"]["reading"]):
            bad = copy.deepcopy(PACK)
            del bad["parameters"]["reading"][rid]
            assert_missing_param(bad, rid)
        for lid in list(PACK["legal_lists"]):
            bad = copy.deepcopy(PACK)
            del bad["legal_lists"][lid]
            assert_missing_param(bad, lid)
        for ppid in list(PACK["parameters"]["product_policy"]):
            bad = copy.deepcopy(PACK)
            del bad["parameters"]["product_policy"][ppid]
            assert_missing_param(bad, ppid)

    def test_dob_age_category_boundaries_cbdt_28_2016(self):
        eng = M.Engine(PACK)
        cases = (
            ("1946-04-01", "SUPER_SENIOR"),
            ("1946-04-02", "SENIOR"),
            ("1966-04-01", "SENIOR"),
            ("1966-04-02", "BELOW_60"),
            ("1964-02-29", "SENIOR"),
            ("2000-10-15", "BELOW_60"),
        )
        for dob, expected in cases:
            self.assertEqual(M._age_category_from_dob(dob, eng.date_re, eng.P), expected, dob)
        for bad_dob in ("1966-02-29", "1990-13-01", "not-a-date", "1990-05-01\n"):
            with self.assertRaises(ValueError):
                M._age_category_from_dob(bad_dob, eng.date_re, eng.P)

    def test_adapters_from_return_input_and_ici_roundtrip(self):
        ret_v1 = {
            "return_input_version": "1.0",
            "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
            "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1966-04-01"},
            "regime": "OLD",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
            "salary_by_employer": [{"id": "EMP_1", "gross_salary_before_standard_deduction": "1200000.00"}],
            "interest": {"eligible_savings": "12000.00", "eligible_bank_fd": "40000.00", "nonqualifying_deposit": "0.00"},
            "house_properties": [],
            "other_sources": {"interest_savings": "12000.00", "interest_deposits": "40000.00", "interest_refund": "0.00",
                              "dividends": "0.00", "family_pension": "0.00", "gifts_non_relative_total": "0.00", "winnings": "0.00"},
            "deductions": {
                "80C": "150000.00",
                "80D": "35000.00",
                "80CCD_1B": "50000.00",
                "chapter_via": {
                    "claims": {
                        "80C": {"items": [{"type": "PPF", "amount": "150000.00"}], "proof": "HAVE"},
                        "80CCD_1B": {"amount": "50000.00", "proof": "HAVE"},
                        "80EEB": {"interest_paid": "90000.00", "loan_sanction_date": "2021-08-01",
                                  "lender_eligible": True, "electric_vehicle": True, "proof": "HAVE"},
                    },
                    "context": {"salary_basic_da": "600000.00", "employer_type": "PRIVATE"},
                },
            },
            "exempt_income_for_rate": {"agricultural": "0.00"},
            "credits": {"tds": "50000.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
            "fact_status": {"salary": "CONFIRMED", "interest": "CONFIRMED", "house_property": "CONFIRMED",
                            "other_sources": "CONFIRMED", "deductions": "CONFIRMED", "credits": "CONFIRMED"},
        }
        adapted = M.from_return_input(ret_v1, PACK)
        self.assertEqual(adapted["taxpayer"]["age_category"], "SENIOR")
        self.assertEqual(adapted["chapter_via"]["context"]["employer_type"], "OTHER")
        env = ENG.run(adapted)
        self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(env["results"]["chapter_via_allowed"], "325000.00")
        ici_part = M.to_ici_part(env)
        self.assertEqual(ici_part["deductions"]["by_section"]["80D"], "35000.00")
        self.assertEqual(ici_part["deductions"]["by_section"]["80EEB"], "90000.00")
        full_ici = M.to_ici_part(env, template_ici=ret_v1, pack=PACK)
        self.assertEqual(full_ici["ici_version"], "0.1")
        self.assertEqual(full_ici["taxpayer"]["age_category"], "SENIOR")
        self.assertEqual(full_ici["deductions"]["chapter_via_allowed"], "325000.00")
        doc_dual = SRC.dual({"salary": "1500000.00"}, {"salary": "1500000.00"},
                            claims=SRC.d80(sf=SRC.bucket(premium="20000.00"),
                                           parents=SRC.pbucket(premium="30000.00", flag=True)))
        env_dual = ENG.run(doc_dual)
        part_dual = M.to_ici_part(env_dual)
        self.assertEqual(part_dual["by_regime"]["OLD"]["deductions"]["by_section"], {"80D": "50000.00"})
        self.assertEqual(part_dual["by_regime"]["NEW"]["deductions"]["by_section"], {})
        blocked_env = ENG.run(SRC.single(hp="-1.00", **SRC.single(**{}) if False else {"salary": "100.00"}))
        with self.assertRaises(ValueError):
            M.to_ici_part(blocked_env)
        with self.assertRaises(ValueError):
            M.from_return_input("not a dict", PACK)
        with self.assertRaises(ValueError):
            M.from_return_input({"foo": "bar"}, PACK)


if __name__ == "__main__":
    unittest.main(verbosity=1)
