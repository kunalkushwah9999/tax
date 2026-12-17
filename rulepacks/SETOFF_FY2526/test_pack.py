#!/usr/bin/env python3
"""SETOFF_FY2526 test suite. Python 3 stdlib only.

Run:  python3 -I rulepacks/SETOFF_FY2526/test_pack.py [--quiet] [--fail-fast]
Loads reference_model.py and pack.json from this file's own folder by explicit path (works under -I).
Expected values in scenarios.json and examples/ were derived by hand before the model was written.
"""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ast
import copy
import hashlib
import importlib.util
import json
import random
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True  # keep the pack folder free of __pycache__
HERE = Path(__file__).resolve().parent
QUIET = "--quiet" in sys.argv
FAIL_FAST = "--fail-fast" in sys.argv


def _load_module():
    spec = importlib.util.spec_from_file_location("setoff_reference_model", HERE / "reference_model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _load_module()


def _no_float(text):
    raise AssertionError("float in JSON: " + text)


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_float=_no_float, parse_constant=_no_float)


SC = jload(HERE / "scenarios.json")
SH = SC["pool_shorthand"]
REV = {v: k for k, v in SH.items()}
PACK = jload(HERE / "pack.json")
TESTS = []
# expected carry-forward metadata, written independently of pack.json
YEARS = {"HP_LOSS": 8, "BUSINESS_LOSS": 8, "SPECULATIVE_LOSS": 4, "STCL": 8, "LTCL": 8}
TIMELY = {"HP_LOSS": False, "BUSINESS_LOSS": True, "SPECULATIVE_LOSS": True, "STCL": True, "LTCL": True}
CF_ORDER = ["HP_LOSS", "BUSINESS_LOSS", "SPECULATIVE_LOSS", "STCL", "LTCL"]
CAP = Decimal("200000.00")
STATUSES = {"CALCULATED_UNAPPROVED", "SCOPE_BLOCKED", "INPUT_REJECTED", "INTERNAL_ERROR"}
KNOWN_CODES = {"NOT_AN_OBJECT", "INVALID_JSON", "INVALID_ENCODING", "INPUT_TOO_LARGE", "INPUT_TOO_DEEP", "DUPLICATE_KEY",
               "MISSING_FIELD", "UNKNOWN_FIELD", "INVALID_TYPE", "INVALID_MONEY", "NEGATIVE_ZERO",
               "NEGATIVE_NOT_ALLOWED", "AMOUNT_OUT_OF_RANGE", "UNSUPPORTED_VERSION", "ACT_MISMATCH", "PERIOD_MISMATCH",
               "INVALID_KIND", "INVALID_REGIME", "INVALID_ENUM", "PASS_THROUGH_REPEATED"}
PATHS = list(SH.values())


def test(name):
    def deco(fn):
        TESTS.append((name, fn))
        return fn
    return deco


# ------------------------------------------------------------------ builders
def heads_doc(short):
    heads = {"salary": {"net": "0.00"}, "house_property": {"net": "0.00"},
             "business_profession": {"net": "0.00", "speculative_net": "0.00"},
             "capital_gains": {"STCG_111A": "0.00", "LTCG_112A": "0.00", "LTCG_112_NO_INDEX": "0.00",
                               "LTCG_112_INDEXED_OPTION": "0.00", "VDA_115BBH": "0.00"},
             "other_sources": {"normal": "0.00", "special": {"WINNINGS_115BB": "0.00"}}}
    for k, v in short.items():
        parts = SH[k].split(".")
        node = heads
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = v
    return heads


def make_doc(inp):
    doc = {"ici_version": "0.1.0", "act": "IT_ACT_1961", "period": "FY2025-26", "kind": inp["kind"],
           "taxpayer": {"residential_status": "RESIDENT", "age_category": "BELOW_60"}}
    if inp["kind"] == "SINGLE":
        doc["regime"] = inp["regime"]
        doc["heads"] = heads_doc(inp["heads"])
    else:
        doc["by_regime"] = {r: {"heads": heads_doc(inp["parts"][r]["heads"])} for r in ("NEW", "OLD")}
    if "brought_forward" in inp:
        doc["brought_forward"] = inp["brought_forward"]
    return doc


def make_request(sc):
    req = {"ici": make_doc(sc["input"])}
    if sc.get("cg_loss") is not None:
        req["cg_loss_remaining"] = sc["cg_loss"]
    if sc.get("options") is not None:
        req["options"] = sc["options"]
    return req


def flat(heads):
    out = {}
    for a, sub in heads.items():
        for b, v in sub.items():
            if isinstance(v, dict):
                for c, w in v.items():
                    out["%s.%s.%s" % (a, b, c)] = w
            else:
                out["%s.%s" % (a, b)] = v
    return out


def holder_of(doc, regime):
    return doc if doc["kind"] == "SINGLE" else doc["by_regime"][regime]


def base_request():
    return make_request({"input": {"kind": "SINGLE", "regime": "OLD", "heads": {"SAL": "900000.00", "HP": "-250000.00"}}})


def setp(obj, dotted, value):
    parts = dotted.split(".")
    for p in parts[:-1]:
        obj = obj[p]
    obj[parts[-1]] = value


def delp(obj, dotted):
    parts = dotted.split(".")
    for p in parts[:-1]:
        obj = obj[p]
    del obj[parts[-1]]


def check_shape(env):
    assert sorted(env) == ["pack_id", "pack_version", "results", "scope_blocked", "status", "warnings", "workings"], sorted(env)
    assert env["pack_id"] == "SETOFF_FY2526" and env["status"] in STATUSES
    json.loads(json.dumps(env), parse_float=_no_float)  # serialisable, and no float anywhere


def rejected(env, code, path=None):
    check_shape(env)
    assert env["status"] == "INPUT_REJECTED", (env["status"], env["results"])
    err = env["results"]["error"]
    assert err["code"] == code, (err["code"], code, err["path"])
    if path is not None:
        assert err["path"] == path, (err["path"], path)
    assert err["message_key"] == "setoff.err." + code
    assert env["warnings"] == [] and env["scope_blocked"] == []


# ------------------------------------------------------------------ scenario tests
def check_scenario(sc):
    env = M.run(make_request(sc))
    check_shape(env)
    exp = sc["expect"]
    assert env["status"] == exp["status"], (env["status"], env["results"])
    if exp["status"] == "SCOPE_BLOCKED":
        assert [b["code"] for b in env["scope_blocked"]] == exp["scope_blocked"]
        assert env["results"]["document"] is None and env["warnings"] == []
        return
    doc = env["results"]["document"]
    at = env["workings"]["alternative_total"] or {}
    assert env["results"]["claims"] == {"approved": False, "filing_ready": False, "ca_reviewed": False,
                                       "production_ready": False}
    assert sorted(env["results"]["totals"]) == sorted(exp["parts"])
    for regime, pe in exp["parts"].items():
        holder = holder_of(doc, regime)
        want = {p: "0.00" for p in flat(heads_doc({}))}
        for k, v in pe["heads"].items():
            want[SH[k]] = v
        assert flat(holder["heads"]) == want, regime
        t = env["results"]["totals"][regime]
        assert (t["gross_total_income"], t["normal_rate_income"], t["special_rate_income"]) == (pe["gti"], pe["normal"], pe["special"])
        if "no_setoff" in pe:
            assert t["no_setoff_income"] == pe["no_setoff"]
        applied = holder["set_off"]["applied"]
        got = [[a["loss"], REV[a["to"]], a["amount"], "INTRA" if a["rule"] == "INTRA_HEAD" else "INTER"] for a in applied]
        assert got == pe["applied"], (regime, got)
        assert [a["seq"] for a in applied] == list(range(1, len(applied) + 1))
        for a in applied:
            assert a["from"] == ("house_property.net" if a["loss"] == "HP_LOSS" else "business_profession.net")
        cf_entries = holder["set_off"]["carry_forward_out"]
        assert {e["kind"]: e["amount"] for e in cf_entries} == pe["cf"], regime
        for e in cf_entries:
            assert e["max_years"] == YEARS[e["kind"]] and e["requires_timely_return"] is TIMELY[e["kind"]]
            assert e["origin_period"] == "FY2025-26"
            assert e["source"] == ("CG_PASS_THROUGH" if e["kind"] in ("STCL", "LTCL") else "SETOFF")
        assert [e["kind"] for e in cf_entries] == sorted([e["kind"] for e in cf_entries], key=CF_ORDER.index)
        codes = sorted(w["code"] for w in env["warnings"] if w["regime"] == regime)
        assert codes == sorted(pe["warnings"]), (regime, codes)
        key = regime + ":ORDER_DEPENDENT"
        if "alt" in pe:
            alt = at[key]
            assert (alt["gross_total_income"], alt["normal_rate_income"], alt["special_rate_income"]) == (
                pe["alt"]["gti"], pe["alt"]["normal"], pe["alt"]["special"])
            wanted = {p: "0.00" for p in PATHS}
            for k, v in pe["alt"]["heads"].items():
                wanted[SH[k]] = v
            assert alt["heads"] == wanted
        else:
            assert key not in at
        hkey = regime + ":HP_LOSS_CF_NEW_REGIME_READING"
        if "alt_cf_hp" in pe:
            assert at[hkey]["carry_forward"]["HP_LOSS"] == pe["alt_cf_hp"]
            assert at[hkey]["gross_total_income"] == pe["gti"]
        else:
            assert hkey not in at
    assert len(env["warnings"]) == sum(len(pe["warnings"]) for pe in exp["parts"].values())
    has_alt = any("alt" in pe for pe in exp["parts"].values())
    assert (env["workings"]["alternative_document"] is not None) == has_alt


def _register_scenarios():
    for sc in SC["scenarios"]:
        TESTS.append((sc["id"], (lambda s=sc: check_scenario(s))))


_register_scenarios()


@test("SCENARIO-COUNT")
def _():
    assert len(SC["scenarios"]) >= 12 and len({s["id"] for s in SC["scenarios"]}) == len(SC["scenarios"])
    assert sum("ORDER_DEPENDENT" in w for s in SC["scenarios"] for p in s["expect"].get("parts", {}).values()
               for w in p["warnings"]) >= 4
    assert sum("HP_LOSS_CF_NEW_REGIME_READING" in w for s in SC["scenarios"] for p in s["expect"].get("parts", {}).values()
               for w in p["warnings"]) >= 4


# ------------------------------------------------------------------ examples / contract
@test("EXAMPLE-V08-V09-SHAPE")
def _():
    req = jload(HERE / "examples" / "V08_like_single_old_request.json")
    want = jload(HERE / "examples" / "V09_like_single_old_result_document.json")
    env = M.run(req)
    check_shape(env)
    assert env["status"] == "CALCULATED_UNAPPROVED"
    assert env["results"]["document"] == want
    assert M.run({"ici": want})["results"]["document"] == want  # idempotent on the V09-like document


@test("EXAMPLE-I13-LIKE-INVALID")
def _():
    rejected(M.run(jload(HERE / "examples" / "I13_like_invalid_missing_old_regime.json")), "MISSING_FIELD", "ici.by_regime.OLD")


@test("EXAMPLE-RUN-JSON-ROUNDTRIP")
def _():
    text = (HERE / "examples" / "V08_like_single_old_request.json").read_text(encoding="utf-8")
    assert M.run_json(text) == M.run(json.loads(text))
    assert M.run_json(text.encode("utf-8")) == M.run(json.loads(text))


@test("EXAMPLES-VALID-AND-INVALID-DIR")
def _():
    val = sorted((HERE / "examples" / "valid").glob("*.input.json"))
    inv = sorted((HERE / "examples" / "invalid").glob("*.input.json"))
    assert len(val) >= 10 and len(inv) >= 10
    for vp in val:
        env = M.run_json(vp.read_bytes())
        assert env["status"] == "CALCULATED_UNAPPROVED", (vp.name, env)
        assert env["results"]["document"]["ici_version"] == "0.1", vp.name
    for ip in inv:
        env = M.run_json(ip.read_bytes())
        assert env["status"] in ("INPUT_REJECTED", "SCOPE_BLOCKED"), (ip.name, env)


@test("ENVELOPE-AND-CLAIMS")
def _():
    env = M.run(base_request())
    check_shape(env)
    assert env["pack_version"] == PACK["pack_version"] and env["pack_id"] == PACK["pack_id"]
    assert env["results"]["claims"] == {"approved": False, "filing_ready": False, "ca_reviewed": False,
                                       "production_ready": False}
    assert PACK["status"] == "DRAFT_UNAPPROVED" and all(v is False for v in PACK["claims"].values())
    assert "APPROVED" not in env["status"].replace("UNAPPROVED", "")


@test("WORKINGS-REFS-RESOLVE")
def _():
    for sc in SC["scenarios"]:
        env = M.run(make_request(sc))
        if env["status"] != "CALCULATED_UNAPPROVED":
            continue
        ids = {s["id"] for s in env["workings"]["steps"]}
        doc = env["results"]["document"]
        for regime in env["results"]["totals"]:
            so = holder_of(doc, regime)["set_off"]
            for e in so["applied"] + so["carry_forward_out"]:
                assert e["workings_ref"] in ids, (sc["id"], e["workings_ref"])
        for w in env["warnings"]:
            assert w["workings_ref"] in ids and w["message_key"] == "setoff.warn." + w["code"]
            if w["alternative_ref"]:
                assert w["alternative_ref"] in env["workings"]["alternative_total"]


@test("ALTERNATIVE-DOCUMENT-IS-A-VALID-IDEMPOTENT-DOCUMENT")
def _():
    sc = next(s for s in SC["scenarios"] if s["id"] == "S24")
    env = M.run(make_request(sc))
    alt = env["workings"]["alternative_document"]
    assert alt["by_regime"]["NEW"] == env["results"]["document"]["by_regime"]["NEW"]
    assert flat(alt["by_regime"]["OLD"]["heads"])["salary.net"] == "250000.00"
    again = M.run({"ici": alt})
    assert again["status"] == "CALCULATED_UNAPPROVED" and again["results"]["document"] == alt


@test("OPTIONS-FLIP-TWICE-RESTORES")
def _():
    sc = next(s for s in SC["scenarios"] if s["id"] == "S09")
    a = M.run(make_request(sc))
    b = M.run(dict(make_request(sc), options={"order_reading": "SPECIAL_RATE_FIRST"}))
    assert b["results"]["document"] == a["workings"]["alternative_document"]
    assert b["workings"]["alternative_document"] == a["results"]["document"]
    assert M.run(dict(make_request(sc), options={"order_reading": "NORMAL_RATE_FIRST"})) == a


@test("PASS-THROUGH-REPEATED-IS-REJECTED")
def _():
    sc = next(s for s in SC["scenarios"] if s["id"] == "S16")
    first = M.run(make_request(sc))
    again = M.run({"ici": first["results"]["document"], "cg_loss_remaining": sc["cg_loss"]})
    rejected(again, "PASS_THROUGH_REPEATED", "cg_loss_remaining")
    quiet = M.run({"ici": first["results"]["document"]})
    assert quiet["results"]["document"] == first["results"]["document"]


@test("CF-LAPSE-VARIANT-KEEPS-CONSERVATION")
def _():
    P = dict(M.load_params())
    P["hp_cf"] = {"OLD": True, "NEW": False}
    sc = next(s for s in SC["scenarios"] if s["id"] == "S29")
    env = M.run(make_request(sc), P)
    assert env["status"] == "CALCULATED_UNAPPROVED"
    assert holder_of(env["results"]["document"], "NEW")["set_off"]["carry_forward_out"] == []
    step = next(s for s in env["workings"]["steps"] if s["step"] == "CARRY_FORWARD")
    assert step["hp_loss_lapsed"] == "300000.00"
    assert env["workings"]["alternative_total"]["NEW:HP_LOSS_CF_NEW_REGIME_READING"]["carry_forward"]["HP_LOSS"] == "300000.00"


@test("PARAMETER-DRIVES-BEHAVIOUR-HP-ALLOWED-NEW")
def _():
    P = dict(M.load_params())
    P["hp_allowed"] = {"OLD": True, "NEW": True}
    sc = next(s for s in SC["scenarios"] if s["id"] == "S02")
    env = M.run(make_request(sc), P)
    holder = env["results"]["document"]
    assert holder["heads"]["salary"]["net"] == "700000.00"
    assert [e["amount"] for e in holder["set_off"]["carry_forward_out"]] == ["50000.00"]


@test("INTERNAL-GUARD-CATCHES-A-BROKEN-ABSORPTION")
def _():
    real = M._absorb

    def broken(regime, pools_in, reading, allowed, P):
        out = real(regime, pools_in, reading, allowed, P)
        out["pools"][M.SAL] = out["pools"][M.SAL] + Decimal("0.01")  # invents one paisa
        return out
    M._absorb = broken
    try:
        env = M.run(base_request())
    finally:
        M._absorb = real
    check_shape(env)
    assert env["status"] == "INTERNAL_ERROR" and env["results"]["error"]["code"] == "INTERNAL_ERROR"


@test("INTERNAL-GUARD-CATCHES-A-NEGATIVE-HEAD")
def _():
    real = M._absorb

    def broken(regime, pools_in, reading, allowed, P):
        out = real(regime, pools_in, reading, allowed, P)
        out["pools"][M.SAL] = out["pools"][M.SAL] - Decimal("1.00")  # conserves the sum, but leaves a negative head
        out["pools"]["other_sources.normal"] = out["pools"]["other_sources.normal"] + Decimal("1.00")
        return out
    M._absorb = broken
    try:
        env = M.run(make_request({"input": {"kind": "SINGLE", "regime": "OLD", "heads": {}}}))
    finally:
        M._absorb = real
    check_shape(env)
    assert env["status"] == "INTERNAL_ERROR"


# ------------------------------------------------------------------ hostile inputs
def _req_with(path, value):
    r = base_request()
    setp(r, path, value)
    return r


def _text_of(req):
    return json.dumps(req)


HOSTILE = []


def hostile(label, fn, code, path=None):
    HOSTILE.append((label, fn, code, path))


SAL_PATH = "ici.heads.salary.net"
HP_PATH = "ici.heads.house_property.net"
hostile("H01-list-top-level", lambda: M.run([]), "NOT_AN_OBJECT", "")
hostile("H02-json-empty-array", lambda: M.run_json("[]"), "NOT_AN_OBJECT", "")
hostile("H03-json-scalar", lambda: M.run_json("5"), "NOT_AN_OBJECT", "")
hostile("H04-json-null", lambda: M.run_json("null"), "NOT_AN_OBJECT", "")
hostile("H05-broken-json", lambda: M.run_json("{"), "INVALID_JSON")
hostile("H06-empty-string", lambda: M.run_json(""), "INVALID_JSON")
hostile("H07-empty-bytes", lambda: M.run_json(b""), "INVALID_JSON")
hostile("H08-non-utf8-bytes", lambda: M.run_json(b"\xff\xfe{}"), "INVALID_ENCODING")
hostile("H09-bom-prefixed-text", lambda: M.run_json("\ufeff" + _text_of(base_request())), "INVALID_JSON")
hostile("H10-lone-surrogate-text", lambda: M.run_json('{"a": 1}\ud800'), "INVALID_ENCODING")
hostile("H11-duplicate-key-top", lambda: M.run_json('{"ici": {}, "ici": {}}'), "DUPLICATE_KEY")
hostile("H12-duplicate-key-nested",
        lambda: M.run_json(_text_of(base_request()).replace('"salary": {"net": "900000.00"}',
                                                            '"salary": {"net": "900000.00", "net": "1.00"}')),
        "DUPLICATE_KEY")
hostile("H13-ten-megabytes-bytes", lambda: M.run_json(b" " * 10485760 + b"{}"), "INPUT_TOO_LARGE")
hostile("H14-ten-megabytes-text", lambda: M.run_json(" " * 10485760 + "{}"), "INPUT_TOO_LARGE")
hostile("H15-extreme-nesting", lambda: M.run_json("[" * 100000 + "]" * 100000), "INPUT_TOO_DEEP")
hostile("H16-moderate-nesting", lambda: M.run_json(json.dumps(_nest(20))), "INPUT_TOO_DEEP")
hostile("H17-json-float-money",
        lambda: M.run_json(_text_of(base_request()).replace('"900000.00"', "900000.5")), "INVALID_MONEY", SAL_PATH)
hostile("H18-json-nan-money",
        lambda: M.run_json(_text_of(base_request()).replace('"900000.00"', "NaN")), "INVALID_MONEY", SAL_PATH)
hostile("H19-json-infinity-money",
        lambda: M.run_json(_text_of(base_request()).replace('"900000.00"', "Infinity")), "INVALID_MONEY", SAL_PATH)
hostile("H20-json-neg-infinity-money",
        lambda: M.run_json(_text_of(base_request()).replace('"900000.00"', "-Infinity")), "INVALID_MONEY", SAL_PATH)
hostile("H21-json-1e999-money",
        lambda: M.run_json(_text_of(base_request()).replace('"900000.00"', "1e999")), "INVALID_MONEY", SAL_PATH)
hostile("H22-json-int-money", lambda: M.run(_req_with(SAL_PATH, 100)), "INVALID_MONEY", SAL_PATH)
hostile("H23-bool-money", lambda: M.run(_req_with(SAL_PATH, True)), "INVALID_MONEY", SAL_PATH)
hostile("H24-null-money", lambda: M.run(_req_with(SAL_PATH, None)), "INVALID_MONEY", SAL_PATH)
hostile("H25-python-float-money", lambda: M.run(_req_with(SAL_PATH, 1.5)), "INVALID_MONEY", SAL_PATH)  # not money
hostile("H26-one-decimal", lambda: M.run(_req_with(SAL_PATH, "100.0")), "INVALID_MONEY", SAL_PATH)
hostile("H27-three-decimals", lambda: M.run(_req_with(SAL_PATH, "100.001")), "INVALID_MONEY", SAL_PATH)
hostile("H28-no-decimals", lambda: M.run(_req_with(SAL_PATH, "100")), "INVALID_MONEY", SAL_PATH)
hostile("H29-leading-zeros", lambda: M.run(_req_with(SAL_PATH, "0100.00")), "INVALID_MONEY", SAL_PATH)
hostile("H30-plus-sign", lambda: M.run(_req_with(SAL_PATH, "+100.00")), "INVALID_MONEY", SAL_PATH)
hostile("H31-leading-space", lambda: M.run(_req_with(SAL_PATH, " 100.00")), "INVALID_MONEY", SAL_PATH)
hostile("H32-trailing-newline", lambda: M.run(_req_with(SAL_PATH, "100.00\n")), "INVALID_MONEY", SAL_PATH)
hostile("H33-fullwidth-digits", lambda: M.run(_req_with(SAL_PATH, "\uff11\uff10\uff10.00")), "INVALID_MONEY", SAL_PATH)
hostile("H34-arabic-indic-digits", lambda: M.run(_req_with(SAL_PATH, "\u0661\u0660\u0660.00")), "INVALID_MONEY", SAL_PATH)
hostile("H35-thousands-comma", lambda: M.run(_req_with(SAL_PATH, "1,000.00")), "INVALID_MONEY", SAL_PATH)
hostile("H36-exponent-string", lambda: M.run(_req_with(SAL_PATH, "1e3")), "INVALID_MONEY", SAL_PATH)
hostile("H37-empty-money", lambda: M.run(_req_with(SAL_PATH, "")), "INVALID_MONEY", SAL_PATH)
hostile("H38-negative-zero-signed", lambda: M.run(_req_with(HP_PATH, "-0.00")), "NEGATIVE_ZERO", HP_PATH)
hostile("H39-negative-zero-unsigned", lambda: M.run(_req_with(SAL_PATH, "-0.00")), "NEGATIVE_ZERO", SAL_PATH)
hostile("H40-negative-unsigned", lambda: M.run(_req_with(SAL_PATH, "-1.00")), "NEGATIVE_NOT_ALLOWED", SAL_PATH)
hostile("H41-above-policy-max", lambda: M.run(_req_with(SAL_PATH, "1000000000000.00")), "AMOUNT_OUT_OF_RANGE", SAL_PATH)
hostile("H42-below-negative-policy-max", lambda: M.run(_req_with(HP_PATH, "-1000000000000.00")), "AMOUNT_OUT_OF_RANGE", HP_PATH)
hostile("H43-hundred-thousand-digits", lambda: M.run(_req_with(SAL_PATH, "1" * 100000 + ".00")), "AMOUNT_OUT_OF_RANGE", SAL_PATH)
hostile("H44-missing-head", lambda: M.run(_drop("ici.heads.salary")), "MISSING_FIELD", "ici.heads.salary")
hostile("H45-missing-leaf", lambda: M.run(_drop("ici.heads.capital_gains.VDA_115BBH")), "MISSING_FIELD",
        "ici.heads.capital_gains.VDA_115BBH")
hostile("H46-missing-nested-special", lambda: M.run(_drop("ici.heads.other_sources.special")), "MISSING_FIELD",
        "ici.heads.other_sources.special")
hostile("H47-extra-leaf", lambda: M.run(_req_with("ici.heads.salary.gross", "1.00")), "UNKNOWN_FIELD", "ici.heads.salary.gross")
hostile("H48-extra-doc-field", lambda: M.run(_req_with("ici.surprise", "x")), "UNKNOWN_FIELD", "ici.surprise")
hostile("H49-extra-request-field", lambda: M.run(_req_with("surprise", "x")), "UNKNOWN_FIELD", "surprise")
hostile("H50-missing-ici", lambda: M.run({}), "MISSING_FIELD", "ici")
hostile("H51-wrong-version", lambda: M.run(_req_with("ici.ici_version", "0.2.0")), "UNSUPPORTED_VERSION", "ici.ici_version")
hostile("H52-wrong-act", lambda: M.run(_req_with("ici.act", "IT_ACT_2025")), "ACT_MISMATCH", "ici.act")
hostile("H53-wrong-period-ty", lambda: M.run(_req_with("ici.period", "TY2026-27")), "PERIOD_MISMATCH", "ici.period")
hostile("H54-wrong-period-prior-year", lambda: M.run(_req_with("ici.period", "FY2024-25")), "PERIOD_MISMATCH", "ici.period")
hostile("H55-invalid-kind", lambda: M.run(_req_with("ici.kind", "TRIPLE")), "INVALID_KIND", "ici.kind")
hostile("H56-invalid-regime", lambda: M.run(_req_with("ici.regime", "BOTH")), "INVALID_REGIME", "ici.regime")
hostile("H57-missing-regime", lambda: M.run(_drop("ici.regime")), "MISSING_FIELD", "ici.regime")
hostile("H58-dual-missing-old", lambda: M.run(_dual_without("OLD")), "MISSING_FIELD", "ici.by_regime.OLD")
hostile("H59-dual-with-top-heads", lambda: M.run(_dual_with("heads", {})), "UNKNOWN_FIELD", "ici.heads")
hostile("H60-single-with-by-regime", lambda: M.run(_req_with("ici.by_regime", {})), "UNKNOWN_FIELD", "ici.by_regime")
hostile("H61-bad-age-category", lambda: M.run(_req_with("ici.taxpayer.age_category", "TEENAGER")), "INVALID_ENUM",
        "ici.taxpayer.age_category")
hostile("H62-heads-is-list", lambda: M.run(_req_with("ici.heads", [])), "INVALID_TYPE", "ici.heads")
hostile("H63-ici-is-string", lambda: M.run({"ici": "x"}), "INVALID_TYPE", "ici")
hostile("H64-kind-is-int", lambda: M.run(_req_with("ici.kind", 1)), "INVALID_TYPE", "ici.kind")
hostile("H65-non-string-key", lambda: M.run({"ici": {1: 2}}), "INVALID_TYPE", "ici")
hostile("H66-cg-negative", lambda: M.run(dict(base_request(), cg_loss_remaining={"STCL": "-1.00", "LTCL": "0.00"})),
        "NEGATIVE_NOT_ALLOWED", "cg_loss_remaining.STCL")
hostile("H67-cg-unknown-key", lambda: M.run(dict(base_request(), cg_loss_remaining={"STCL": "0.00", "LTCL": "0.00", "VDA": "1.00"})),
        "UNKNOWN_FIELD", "cg_loss_remaining.VDA")
hostile("H68-cg-missing-key", lambda: M.run(dict(base_request(), cg_loss_remaining={"STCL": "0.00"})), "MISSING_FIELD",
        "cg_loss_remaining.LTCL")
hostile("H69-cg-float", lambda: M.run(dict(base_request(), cg_loss_remaining={"STCL": 1.5, "LTCL": "0.00"})), "INVALID_MONEY",  # not money
        "cg_loss_remaining.STCL")
hostile("H70-bad-order-option", lambda: M.run(dict(base_request(), options={"order_reading": "RANDOM"})), "INVALID_ENUM",
        "options.order_reading")
hostile("H71-unknown-option", lambda: M.run(dict(base_request(), options={"speed": "fast"})), "UNKNOWN_FIELD", "options.speed")
hostile("H72-set-off-is-list", lambda: M.run(_req_with("ici.set_off", [])), "INVALID_TYPE", "ici.set_off")
hostile("H73-set-off-missing-applied", lambda: M.run(_req_with("ici.set_off", {"carry_forward_out": []})), "MISSING_FIELD",
        "ici.set_off.applied")
hostile("H74-set-off-item-not-dict", lambda: M.run(_req_with("ici.set_off", {"applied": [1], "carry_forward_out": []})),
        "INVALID_TYPE", "ici.set_off.applied[0]")
hostile("H75-set-off-too-many-items",
        lambda: M.run(_req_with("ici.set_off", {"applied": [{}] * 1001, "carry_forward_out": []})), "INPUT_TOO_LARGE",
        "ici.set_off.applied")
hostile("H76-bf-not-list", lambda: M.run(_req_with("ici.brought_forward", {})), "INVALID_TYPE", "ici.brought_forward")
hostile("H77-bf-missing-origin",
        lambda: M.run(_req_with("ici.brought_forward", [{"kind": "BUSINESS_LOSS", "amount": "1.00"}])), "MISSING_FIELD",
        "ici.brought_forward[0].origin")
hostile("H78-bf-negative",
        lambda: M.run(_req_with("ici.brought_forward", [{"kind": "BUSINESS_LOSS", "amount": "-1.00", "origin": "FY2023-24"}])),
        "NEGATIVE_NOT_ALLOWED", "ici.brought_forward[0].amount")
hostile("H90-dual-with-top-level-regime", lambda: M.run(_dual_with("regime", "OLD")), "UNKNOWN_FIELD", "ici.regime")
hostile("H91-dual-with-top-level-set-off", lambda: M.run(_dual_with("set_off", {"applied": [], "carry_forward_out": []})),
        "UNKNOWN_FIELD", "ici.set_off")
hostile("H92-single-missing-heads", lambda: M.run(_drop("ici.heads")), "MISSING_FIELD", "ici.heads")
hostile("H93-options-null", lambda: M.run(dict(base_request(), options=None)), "INVALID_TYPE", "options")
hostile("H94-taxpayer-null", lambda: M.run(_req_with("ici.taxpayer", None)), "INVALID_TYPE", "ici.taxpayer")
hostile("H95-set-off-null", lambda: M.run(_req_with("ici.set_off", None)), "INVALID_TYPE", "ici.set_off")
hostile("H84-float-in-passthrough-taxpayer", lambda: M.run(_req_with("ici.taxpayer.residential_status", 1.5)), "INVALID_TYPE",  # not money
        "ici.taxpayer.residential_status")
hostile("H85-float-in-set-off-entry",
        lambda: M.run(_req_with("ici.set_off", {"applied": [{"x": 1.5}], "carry_forward_out": []})), "INVALID_TYPE",  # not money
        "ici.set_off.applied[0].x")
hostile("H86-very-deep-python-list", lambda: M.run(_req_with("ici.taxpayer", {"deep": _deep_list(5000)})), "INPUT_TOO_DEEP", "")
hostile("H87-cyclic-python-dict", lambda: M.run(_req_with("ici.taxpayer", _cycle())), "INPUT_TOO_DEEP", "")
hostile("H88-depth-limit-plus-one", lambda: M.run(_req_with("ici.taxpayer", _tp_nest(10))), "INPUT_TOO_DEEP", "")
hostile("H79-bf-too-many-items",
        lambda: M.run(_req_with("ici.brought_forward", [{"kind": "A", "amount": "0.00", "origin": "B"}] * 1001)),
        "INPUT_TOO_LARGE", "ici.brought_forward")


def _deep_list(n):
    x = []
    for _ in range(n):
        x = [x]
    return x


def _cycle():
    d = {}
    d["a"] = d
    return d


def _tp_nest(levels):
    tp = 1
    for _ in range(levels):
        tp = {"n": tp}
    return tp


def _nest(n):
    obj = {}
    for _ in range(n):
        obj = {"a": obj}
    return obj


def _drop(path):
    r = base_request()
    delp(r, path)
    return r


def _dual_with(key, value):
    r = make_request({"input": {"kind": "DUAL", "parts": {"NEW": {"heads": {}}, "OLD": {"heads": {}}}}})
    r["ici"][key] = value
    return r


def _dual_without(regime):
    r = make_request({"input": {"kind": "DUAL", "parts": {"NEW": {"heads": {}}, "OLD": {"heads": {}}}}})
    del r["ici"]["by_regime"][regime]
    return r


def _register_hostile():
    for label, fn, code, path in HOSTILE:
        TESTS.append((label, (lambda f=fn, c=code, p=path: rejected(f(), c, p))))


_register_hostile()


@test("H89-depth-limit-exactly-at-the-limit-is-accepted")
def _():
    env = M.run(_req_with("ici.taxpayer", _tp_nest(9)))
    check_shape(env)
    assert env["status"] == "CALCULATED_UNAPPROVED", env["results"]


@test("H80-zero-width-and-control-characters-in-keys-are-unknown-fields")
def _():
    r = base_request()
    r["ici"]["heads"]["salary\u200b"] = {"net": "1.00"}
    rejected(M.run(r), "UNKNOWN_FIELD", "ici.heads.salary\u200b")


@test("H81-error-is-independent-of-key-order")
def _():
    r1 = base_request()
    r1["ici"]["heads"]["zzz"] = 1
    r1["ici"]["aaa"] = 2
    r2 = {"ici": dict(reversed(list(r1["ici"].items())))}
    a, b = M.run(r1), M.run(r2)
    assert a == b and a["results"]["error"]["path"] == "ici.aaa"


@test("H82-never-crashes-on-random-mutations")
def _():
    rnd = random.Random(20261212)
    junk = [None, True, False, 0, 1, -1, 1.5, "x", "", [], {}, "-0.00", "1e3", "9" * 50 + ".00", "0.00", "1.00", "\u0000"]  # not money
    base = base_request()
    leaves = []

    def collect(obj, path):
        if isinstance(obj, dict):
            for k, v in obj.items():
                collect(v, path + [k])
        else:
            leaves.append(path)
    collect(base, [])
    counts = {}
    for _ in range(600):
        r = copy.deepcopy(base)
        for _ in range(rnd.randint(1, 3)):
            path = rnd.choice(leaves)
            node = r
            ok = True
            for p in path[:-1]:
                if isinstance(node, dict) and p in node:
                    node = node[p]
                else:
                    ok = False
                    break
            if not ok or not isinstance(node, dict) or path[-1] not in node:
                continue
            if rnd.random() < 0.4:  # not money
                del node[path[-1]]
            else:
                node[path[-1]] = rnd.choice(junk)
        env = M.run(r)
        check_shape(env)
        assert env["status"] != "INTERNAL_ERROR", env["results"]
        if env["status"] == "INPUT_REJECTED":
            assert env["results"]["error"]["code"] in KNOWN_CODES, env["results"]
        counts[env["status"]] = counts.get(env["status"], 0) + 1
    assert counts.get("INPUT_REJECTED", 0) > 100, counts


@test("H83-never-crashes-on-random-bytes")
def _():
    rnd = random.Random(7)
    alphabet = b'{}[]",:0123456789.-eE \n\\truefalsnl'
    for _ in range(400):
        raw = bytes(rnd.choice(alphabet) if rnd.random() < 0.9 else rnd.randint(0, 255)  # not money
                    for _ in range(rnd.randint(0, 200)))
        env = M.run_json(raw)
        check_shape(env)
        assert env["status"] == "INPUT_REJECTED" and env["results"]["error"]["code"] in KNOWN_CODES, raw


# ------------------------------------------------------------------ seeded property tests
def paise(n):
    return "%s%d.%02d" % ("-" if n < 0 else "", abs(n) // 100, abs(n) % 100)


def gen_short(rnd):
    short = {}
    for key in SH:
        if rnd.random() < 0.45:  # not money
            continue
        mag = rnd.choice([rnd.randint(1, 99), rnd.randint(100, 500000), rnd.randint(500000, 6000000),
                          rnd.randint(6000000, 90000000)])
        if key in ("HP", "BUS", "SPEC") and rnd.random() < 0.55:  # not money
            mag = -mag
        short[key] = paise(mag)
    if rnd.random() < 0.2:  # not money
        short["HP"] = paise(rnd.choice([-20000000, -20000001, -19999999, -30000000]))
    return short


def gen_request(rnd, kind=None):
    kind = kind or rnd.choice(["SINGLE", "DUAL"])
    if kind == "SINGLE":
        inp = {"kind": "SINGLE", "regime": rnd.choice(["NEW", "OLD"]), "heads": gen_short(rnd)}
    else:
        inp = {"kind": "DUAL", "parts": {"NEW": {"heads": gen_short(rnd)}, "OLD": {"heads": gen_short(rnd)}}}
    sc = {"input": inp}
    if rnd.random() < 0.3:  # not money
        sc["cg_loss"] = {"STCL": paise(rnd.randint(0, 900000)), "LTCL": paise(rnd.randint(0, 900000))}
    return make_request(sc), inp


N = 300


def each_request(seed, fn, kind=None):
    rnd = random.Random(seed)
    for i in range(N):
        req, inp = gen_request(rnd, kind)
        env = M.run(req)
        assert env["status"] == "CALCULATED_UNAPPROVED", (i, env["results"])
        fn(req, inp, env, rnd)


def parts_of(env):
    doc = env["results"]["document"]
    return {r: holder_of(doc, r) for r in env["results"]["totals"]}


def dsum(values):
    return sum((Decimal(v) for v in values), Decimal("0.00"))


@test("P-NONNEG-heads-never-negative")
def _():
    def check(req, inp, env, rnd):
        for r, h in parts_of(env).items():
            assert all(not v.startswith("-") for v in flat(h["heads"]).values())
    each_request(1, check)


@test("P-CONSERVE-no-money-lost-or-invented")
def _():
    def check(req, inp, env, rnd):
        doc = req["ici"]
        for r, h in parts_of(env).items():
            before = dsum(flat(holder_of(doc, r)["heads"]).values())
            after = dsum(flat(h["heads"]).values())
            cf = dsum(e["amount"] for e in h["set_off"]["carry_forward_out"] if e["source"] == "SETOFF")
            assert after == before + cf, (r, before, after, cf)
    each_request(2, check)


@test("P-CAP-hp-setoff-bounded-by-regime-rule")
def _():
    def check(req, inp, env, rnd):
        for r, h in parts_of(env).items():
            used = dsum(a["amount"] for a in h["set_off"]["applied"] if a["loss"] == "HP_LOSS")
            assert used <= (CAP if r == "OLD" else Decimal("0.00")), (r, used)
    each_request(3, check)


@test("P-FORBIDDEN-targets-and-sources")
def _():
    def check(req, inp, env, rnd):
        for r, h in parts_of(env).items():
            for a in h["set_off"]["applied"]:
                assert a["loss"] in ("HP_LOSS", "BUSINESS_LOSS")
                assert a["to"] not in ("capital_gains.VDA_115BBH", "other_sources.special.WINNINGS_115BB")
                assert a["to"] != a["from"]
                if a["loss"] == "BUSINESS_LOSS":
                    assert a["to"] != "salary.net"
    each_request(4, check)


@test("P-IDEM-second-run-changes-nothing")
def _():
    def check(req, inp, env, rnd):
        again = M.run({"ici": env["results"]["document"]})
        assert again["status"] == "CALCULATED_UNAPPROVED"
        assert again["results"]["document"] == env["results"]["document"]
    each_request(5, check)


def shuffle_keys(obj, rnd):
    if isinstance(obj, dict):
        items = list(obj.items())
        rnd.shuffle(items)
        return {k: shuffle_keys(v, rnd) for k, v in items}
    if isinstance(obj, list):
        return [shuffle_keys(x, rnd) for x in obj]
    return obj


@test("P-KEYORDER-result-independent-of-dict-order")
def _():
    def check(req, inp, env, rnd):
        other = M.run(shuffle_keys(req, rnd))
        assert json.dumps(other, sort_keys=True) == json.dumps(env, sort_keys=True)
    each_request(6, check)


@test("P-DUAL-equals-two-single-runs")
def _():
    def check(req, inp, env, rnd):
        for r in ("NEW", "OLD"):
            single = {"input": {"kind": "SINGLE", "regime": r, "heads": inp["parts"][r]["heads"]}}
            if "cg_loss_remaining" in req:
                single["cg_loss"] = req["cg_loss_remaining"]
            one = M.run(make_request(single))
            assert flat(holder_of(one["results"]["document"], r)["heads"]) == flat(holder_of(env["results"]["document"], r)["heads"])
            assert holder_of(one["results"]["document"], r)["set_off"] == holder_of(env["results"]["document"], r)["set_off"]
            assert one["results"]["totals"][r] == env["results"]["totals"][r]
            assert [w for w in one["warnings"]] == [w for w in env["warnings"] if w["regime"] == r]
    each_request(7, check, "DUAL")


@test("P-ALT-GTI-both-readings-give-the-same-total")
def _():
    def check(req, inp, env, rnd):
        flipped = M.run(dict(req, options={"order_reading": "SPECIAL_RATE_FIRST"}))
        for r in env["results"]["totals"]:
            assert flipped["results"]["totals"][r]["gross_total_income"] == env["results"]["totals"][r]["gross_total_income"]
        for key, alt in (env["workings"]["alternative_total"] or {}).items():
            if key.endswith("ORDER_DEPENDENT"):
                assert alt["gross_total_income"] == env["results"]["totals"][key.split(":")[0]]["gross_total_income"]
    each_request(8, check)


@test("P-ALT-DOC-flipping-the-option-reproduces-the-alternative-document")
def _():
    seen = [0]

    def check(req, inp, env, rnd):
        alt = env["workings"]["alternative_document"]
        if alt is None:
            return
        seen[0] += 1
        flipped = M.run(dict(req, options={"order_reading": "SPECIAL_RATE_FIRST"}))
        for r in env["results"]["totals"]:
            if r + ":ORDER_DEPENDENT" in env["workings"]["alternative_total"]:
                assert holder_of(flipped["results"]["document"], r) == holder_of(alt, r)
    each_request(9, check)
    assert seen[0] > 20, seen


@test("P-MONOTONE-more-income-never-lowers-total-and-bigger-loss-never-raises-it")
def _():
    keys = list(SH)
    rnd = random.Random(10)
    for _ in range(N):
        inp = {"kind": "SINGLE", "regime": rnd.choice(["NEW", "OLD"]), "heads": gen_short(rnd)}
        base = M.run(make_request({"input": inp}))
        k = rnd.choice(keys)
        old = Decimal(inp["heads"].get(k, "0.00"))
        new = dict(inp["heads"])
        new[k] = paise(int((old + Decimal(rnd.randint(1, 800000)) / 100) * 100))
        up = M.run(make_request({"input": dict(inp, heads=new)}))
        r = inp["regime"]
        assert Decimal(up["results"]["totals"][r]["gross_total_income"]) >= Decimal(base["results"]["totals"][r]["gross_total_income"]), (inp, k)


@test("P-REGIME-ISOLATION-changing-one-regime-never-moves-the-other")
def _():
    rnd = random.Random(11)
    for _ in range(N):
        req, inp = gen_request(rnd, "DUAL")
        a = M.run(req)
        inp2 = copy.deepcopy(inp)
        inp2["parts"]["OLD"]["heads"] = gen_short(rnd)
        sc2 = {"input": inp2}
        if "cg_loss_remaining" in req:
            sc2["cg_loss"] = req["cg_loss_remaining"]
        b = M.run(make_request(sc2))
        assert holder_of(a["results"]["document"], "NEW") == holder_of(b["results"]["document"], "NEW")
        assert a["results"]["totals"]["NEW"] == b["results"]["totals"]["NEW"]


@test("P-ORACLE-set-off-total-and-GTI-match-an-independent-max-flow-formula")
def _():
    # Independent of the pack's greedy/ordering code: for two loss sources the maximum amount that can be absorbed is
    # min over subsets S of sources of [ supply of sources outside S + capacity of pools adjacent to S ] (max-flow min-cut).
    zero = Decimal("0.00")

    def check(req, inp, env, rnd):
        r = inp["regime"]
        v = {k: Decimal(inp["heads"].get(k, "0.00")) for k in SH}
        sal, hp, bus, spec = v["SAL"], v["HP"], v["BUS"], v["SPEC"]
        cg = v["S111A"] + v["L112A"] + v["L112NI"] + v["L112IO"]
        osn = v["OSN"]
        if spec < 0:
            spec = zero
        if bus < 0 and spec > 0:
            x = min(-bus, spec)
            bus, spec = bus + x, spec - x
        l_bus = -bus if bus < 0 else zero
        l_hp = -hp if hp < 0 else zero
        a_hp = min(l_hp, CAP) if r == "OLD" else zero
        c_hp, c_bus, c_spec = max(hp, zero), max(bus, zero), max(spec, zero)
        near_bus = c_hp + osn + cg
        near_hp = sal + c_bus + c_spec + osn + cg
        near_both = c_hp + sal + c_bus + c_spec + osn + cg
        flow = min(l_bus + a_hp, a_hp + near_bus, l_bus + near_hp, near_both)
        income_after_intra = sal + c_hp + c_bus + c_spec + cg + osn + v["VDA"] + v["WIN"]
        doc = holder_of(env["results"]["document"], r)
        got = dsum(a["amount"] for a in doc["set_off"]["applied"] if a["rule"] == "INTER_HEAD")
        assert got == flow, (inp, got, flow)
        assert Decimal(env["results"]["totals"][r]["gross_total_income"]) == income_after_intra - flow, inp
        flipped = M.run(dict(req, options={"order_reading": "SPECIAL_RATE_FIRST"}))
        got2 = dsum(a["amount"] for a in holder_of(flipped["results"]["document"], r)["set_off"]["applied"]
                    if a["rule"] == "INTER_HEAD")
        assert got2 == flow, (inp, got2, flow)
    each_request(13, check, "SINGLE")


@test("INPUT-IS-NEVER-MUTATED")
def _():
    rnd = random.Random(14)
    for _ in range(100):
        req, inp = gen_request(rnd)
        before = copy.deepcopy(req)
        M.run(req)
        assert req == before
    text = json.dumps(base_request())
    assert M.run_json(text) == M.run_json(text)


@test("P-SPEC-LOSS-never-applied-and-always-carried")
def _():
    def check(req, inp, env, rnd):
        for r, h in parts_of(env).items():
            before = Decimal(flat(holder_of(req["ici"], r)["heads"])["business_profession.speculative_net"])
            carried = [e for e in h["set_off"]["carry_forward_out"] if e["kind"] == "SPECULATIVE_LOSS"]
            if before < 0:
                assert len(carried) == 1 and Decimal(carried[0]["amount"]) == -before
            else:
                assert carried == []
    each_request(12, check)


# ------------------------------------------------------------------ parameters, static lint, manifest, speed
@test("PARAMS-every-legal-parameter-cited-under-both-acts")
def _():
    levels = {"PRIMARY_TEXT_READ", "EXCERPT", "SECONDARY_SOURCE", "MEMORY_ONLY", "NEEDS_VERIFICATION"}
    specs = list(PACK["legal_parameters"].items()) + list(PACK["reading_parameters"].items())
    assert len(specs) >= 9
    for name, spec in specs:
        for act in ("IT_ACT_1961", "IT_ACT_2025"):
            c = spec["citations"][act]
            assert c["ref"] and c["reading_level"] in levels, (name, act)
        assert spec["citations"]["IT_ACT_2025"]["reading_level"] == "NEEDS_VERIFICATION", name
    assert set(PACK["legal_parameters"]).isdisjoint(PACK["policy_parameters"])
    assert all(p["kind"] == "PRODUCT_POLICY" for p in PACK["policy_parameters"].values())


@test("PARAMS-load-and-claims-false")
def _():
    P = M.load_params()
    assert P["claims"] == {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False}
    assert P["default_reading"] != P["alt_reading"] and P["hp_cap"] == CAP
    assert P["hp_allowed"] == {"OLD": True, "NEW": False}


@test("LINT-no-legal-constant-and-no-float-in-model-code")
def _():
    tree = ast.parse((HERE / "reference_model.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            v = node.value
            assert not isinstance(v, float), "float literal at line %s" % node.lineno
            if isinstance(v, int) and not isinstance(v, bool):
                assert abs(v) < 1000, "large integer literal at line %s" % node.lineno
            if isinstance(v, str) and re.fullmatch(r"-?[0-9]+\.[0-9]{2}", v):
                assert v == "0.00", "money-like literal %r at line %s" % (v, node.lineno)
        if isinstance(node, ast.Name):
            assert node.id != "float", "float() used at line %s" % node.lineno


@test("LINT-honest-wording-and-no-personal-data-in-pack-files")
def _():
    bad = ["100% " + "accurate", "ca-" + "approved", "cleartax " + "killer", "drive.goo" + "gle.com"]
    capacity = re.compile(r"\b(" + "supp" + "orts|hand" + r"les)\b", re.IGNORECASE)
    pan = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    for f in sorted(HERE.rglob("*")):
        if not f.is_file() or f.name == "MANIFEST.sha256" or "__pycache__" in f.parts:
            continue
        text = f.read_text(encoding="utf-8")
        low = text.lower()
        for phrase in bad:
            assert phrase not in low, (f.name, phrase)
        for rx in (capacity, pan, email):
            assert not rx.search(text), (f.name, rx.pattern)
        for flag in ("approved", "filing_ready", "ca_reviewed", "production_ready"):
            assert '"%s": true' % flag not in low, (f.name, flag)


@test("INTERFACE-pack-json-entrypoint-exists")
def _():
    iface = PACK["interface"]
    assert (HERE / iface["entrypoint"]).is_file()
    assert callable(getattr(M, iface["function"])) and callable(getattr(M, iface["function_json"]))
    assert (HERE / "contract_probe.py").is_file()
    compile((HERE / "contract_probe.py").read_text(encoding="utf-8"), "contract_probe.py", "exec")


@test("MANIFEST-matches-files-when-present")
def _():
    man = HERE / "MANIFEST.sha256"
    if not man.exists():
        return  # mutation copies and work-in-progress trees have no manifest
    repo = HERE.parents[1]
    listed = set()
    digest = None
    for line in man.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split("  ", 1)
        assert not rel.startswith("/") and ".." not in Path(rel).parts, rel
        data = (HERE / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, rel
        listed.add(rel)
    for f in HERE.rglob("*"):
        if f.is_file() and f.name != "MANIFEST.sha256" and "__pycache__" not in f.parts and f.suffix != ".pyc":
            assert f.relative_to(HERE).as_posix() in listed, f


@test("SPEED-measured-compute-time-sandbox-only")
def _():
    sc = next(s for s in SC["scenarios"] if s["id"] == "S31")
    dual = {"kind": "DUAL", "parts": {"NEW": {"heads": sc["input"]["heads"]}, "OLD": {"heads": SC["scenarios"][7]["input"]["heads"]}}}
    req = make_request({"input": dual})
    times = []
    for _ in range(300):
        t0 = time.perf_counter()
        M.run(req)
        times.append(time.perf_counter() - t0)
    times.sort()
    p95 = times[int(len(times) * 0.95) - 1] * 1000  # not money
    if not QUIET:
        print("MEASURED: p95 %.3f ms per DUAL run (300 runs, compute only, one thread, this sandbox, Python %s). "
              "NOT measured on the Oracle VM; not a throughput claim." % (p95, sys.version.split()[0]))
    assert p95 < 300  # the product target is p95 <= 300 ms; this only guards against a pathological slowdown


@test("C11-negative-cg-head-refused")
def _():
    for path in ("STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "VDA_115BBH"):
        bad = make_doc({"kind": "SINGLE", "regime": "OLD", "heads": {"SAL": "500000.00"}})
        bad["heads"]["capital_gains"][path] = "-1.00"
        rejected(M.run({"ici": bad}), "NEGATIVE_NOT_ALLOWED", "ici.heads.capital_gains." + path)


def _ici01_template(sal="500000.00", hp="0.00", bus="0.00", spec="0.00", os_norm="0.00", cg_list=None, os_list=None):
    return {
        "ici_version": "0.1",
        "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1990-01-31", "age_category": "BELOW_60"},
        "regime": "OLD",
        "heads": {
            "salary": {"net": sal},
            "house_property": {"net": hp},
            "business_profession": {"net": bus, "speculative_net": spec},
            "capital_gains": {"normal_rate": "0.00", "special": cg_list or []},
            "other_sources": {"normal_rate": os_norm, "special": os_list or []},
        },
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": {"chapter_via_allowed": "0.00", "by_section": {}},
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
    }


@test("C12-ici01-multi-bucket-cg-applied-sum")
def _():
    doc = _ici01_template(
        sal="500000.00", bus="-150000.00",
        cg_list=[{"bucket": "STCG_111A", "amount": "100000.00"}, {"bucket": "LTCG_112A", "amount": "200000.00"}],
    )
    env = M.run({"ici": doc})
    assert env["status"] == "CALCULATED_UNAPPROVED", env
    out = env["results"]["document"]
    assert out["set_off"]["applied"] == {"BUSINESS_LOSS_AGAINST_CAPITAL_GAINS": "150000.00"}, out["set_off"]
    cg_out = {x["bucket"]: x["amount"] for x in out["heads"]["capital_gains"]["special"]}
    assert cg_out == {"STCG_111A": "0.00", "LTCG_112A": "150000.00"}, cg_out


@test("C13-ici01-duplicate-bucket-rejected")
def _():
    d_cg = _ici01_template(cg_list=[{"bucket": "STCG_111A", "amount": "10000.00"}, {"bucket": "STCG_111A", "amount": "20000.00"}])
    rejected(M.run({"ici": d_cg}), "DUPLICATE_BUCKET", "ici.heads.capital_gains.special[1].bucket")
    d_os = _ici01_template(os_list=[{"bucket": "WINNINGS_115BB", "amount": "1000.00"}, {"bucket": "WINNINGS_115BB", "amount": "2000.00"}])
    rejected(M.run({"ici": d_os}), "DUPLICATE_BUCKET", "ici.heads.other_sources.special[1].bucket")


@test("C14-ici01-alternative-document-valid-format")
def _():
    doc = _ici01_template(
        sal="200000.00", hp="300000.00", bus="-500000.00", os_norm="300000.00",
        cg_list=[{"bucket": "STCG_111A", "amount": "500000.00"}],
    )
    env = M.run({"ici": doc})
    assert env["status"] == "CALCULATED_UNAPPROVED"
    alt = env["workings"]["alternative_document"]
    assert alt is not None and alt["ici_version"] == "0.1"
    assert "normal_rate" in alt["heads"]["other_sources"]
    assert alt["heads"]["capital_gains"]["special"] == [{"bucket": "STCG_111A", "amount": "0.00"}]
    ici_ref = HERE.parent / "_contracts" / "ICI_0_1" / "reference_model.py"
    if ici_ref.is_file():
        spec = importlib.util.spec_from_file_location("ici01_chk", ici_ref)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        findings = mod.validate(alt)
        assert not [f for f in findings if f["severity"] == "ERROR"], findings


@test("C15-ici01-passthrough-floats-and-negatives-rejected")
def _():
    d1 = _ici01_template()
    d1["credits"]["tds"] = 100.5  # not money
    rejected(M.run({"ici": d1}), "INVALID_TYPE", "ici.credits.tds")
    d2 = _ici01_template()
    d2["deductions"]["by_section"]["80C"] = 1234.5  # not money
    rejected(M.run({"ici": d2}), "INVALID_TYPE", "ici.deductions.by_section.80C")
    d3 = _ici01_template()
    d3["exempt_income_for_rate"]["agricultural"] = 5000.5  # not money
    rejected(M.run({"ici": d3}), "INVALID_TYPE", "ici.exempt_income_for_rate.agricultural")
    d4 = _ici01_template()
    d4["set_off"]["applied"] = {"X": "-10.00"}
    rejected(M.run({"ici": d4}), "NEGATIVE_NOT_ALLOWED", "ici.set_off.applied.X")


import unittest


class SetoffUnittestSuite(unittest.TestCase):
    def test_real_ici_0_1_examples_contract_probe(self):
        ici_ex = HERE.parent / "_contracts" / "ICI_0_1" / "examples"
        if not ici_ex.is_dir():
            self.skipTest("ICI_0_1 examples not present in isolated mutation dir")
        v08 = jload(ici_ex / "valid" / "V08_single_old_house_loss_set_off_pending.json")
        v09 = jload(ici_ex / "valid" / "V09_single_old_set_off_applied.json")
        i13 = jload(ici_ex / "invalid" / "I13_set_off_ambiguous.json")

        env = M.run({"ici": v08})
        self.assertEqual(env["status"], "CALCULATED_UNAPPROVED", env)
        self.assertEqual(env["results"]["document"], v09)

        env_bad = M.run({"ici": i13})
        self.assertEqual(env_bad["status"], "INPUT_REJECTED")
        self.assertEqual(env_bad["results"]["error"]["code"], "SET_OFF_AMBIGUOUS")


def _bind_registered_unittests():
    for idx, (tname, tfn) in enumerate(TESTS, start=1):
        safe = re.sub(r"[^0-9A-Za-z_]+", "_", tname).strip("_")
        mname = f"test_{idx:03d}_{safe}"
        def _runner(self, _fn=tfn):
            _fn()
        _runner.__name__ = mname
        setattr(SetoffUnittestSuite, mname, _runner)


_bind_registered_unittests()


# ------------------------------------------------------------------ runner
def main():
    failures, passed = [], 0
    for name, fn in TESTS:
        try:
            fn()
            passed += 1
        except Exception as exc:  # noqa: BLE001
            failures.append((name, "%s: %s" % (type(exc).__name__, str(exc)[:300])))
            if FAIL_FAST:
                break
    for name, why in failures[:25]:
        print("FAIL %s -> %s" % (name, why))
    print("TESTS: passed %d/%d%s" % (passed, len(TESTS), "" if not failures else "  (%d FAILED)" % len(failures)))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
