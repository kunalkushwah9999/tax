#!/usr/bin/env python3
"""DEV-03 S1 ICI peer-check verifier. Python 3 stdlib only.

Usage (from the repo root or anywhere):
  python3 -I contrib/DEV-03/ICI_PEER_CHECK/check_peer_vectors.py            full check
  python3 -I contrib/DEV-03/ICI_PEER_CHECK/check_peer_vectors.py --mutate   full check + mutation self-check
Exit code 0 means every check passed. Content status: DRAFT_UNAPPROVED (nothing here is approved).
Legal constants are read from params.json (with citations); none are written in this file.
"""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path

Z = Decimal("0.00")
Q = Decimal("0.01")
MONEY_RE = re.compile(r"^-?(0|[1-9][0-9]*)\.[0-9]{2}$")
NUM_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]+)?$")
READING_LEVELS = {"PRIMARY_TEXT_READ", "EXCERPT", "SECONDARY_SOURCE", "MEMORY_ONLY", "NEEDS_VERIFICATION"}
ACTS = ("IT_ACT_1961", "IT_ACT_2025")
SLICE_DOCS = ("ICI_PEER_CHECK.md", "ICI_PEER_CHECK_M1_REPORT.md", "ICI_PEER_CHECK_M1_HANDOFF.md")


class CheckError(Exception):
    pass


def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise CheckError("duplicate JSON key: %r" % k)
        out[k] = v
    return out


def _reject_number(text):
    raise CheckError("JSON float/NaN/Infinity not allowed (use two-decimal strings): %s" % text)


def loads(text):
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_float=_reject_number,
                          parse_constant=_reject_number)
    except ValueError as exc:
        raise CheckError("invalid JSON: %s" % exc)


def money(value, where):
    if not isinstance(value, str) or not MONEY_RE.match(value) or value == "-0.00":
        raise CheckError("%s: not a two-decimal money string: %r" % (where, value))
    return Decimal(value)


def param_value(v, name):
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and NUM_RE.match(v):
        return Decimal(v)
    if isinstance(v, dict):
        return {k: param_value(x, name + "." + k) for k, x in v.items()}
    raise CheckError("param %s: unsupported value %r" % (name, v))


def validate_params(raw):
    if raw.get("status") != "DRAFT_UNAPPROVED":
        raise CheckError("params status must stay DRAFT_UNAPPROVED")
    out = {}
    for name, spec in raw["legal"].items():
        cites = spec.get("citations", {})
        for act in ACTS:
            c = cites.get(act)
            if not c or not c.get("ref") or c.get("reading_level") not in READING_LEVELS:
                raise CheckError("param %s: missing or invalid %s citation" % (name, act))
        out[name] = param_value(spec["value"], name)
    for name, spec in raw["policy"].items():
        if spec.get("kind") != "PRODUCT_POLICY":
            raise CheckError("policy %s must be marked PRODUCT_POLICY" % name)
    return out


def load_params(root):
    return validate_params(loads((root / "params.json").read_text(encoding="utf-8")))


# ---------------------------------------------------------------- calculators (independent of any pack)
def ceil2(x):
    return x.quantize(Q, rounding=ROUND_CEILING)


def half2(x):
    return x.quantize(Q, rounding=ROUND_HALF_UP)


def pos(x):
    return x if x > 0 else Z


def c_business_producers(i, p):
    pres = ceil2(i["turnover_digital"] * p["PRES_44AD_RATE_DIGITAL"])
    books, sal = i["books_net"], i["salary"]
    a = pres + books
    return {
        "A_MERGED_BY_SETOFF": {"bp_net": a, "gti": sal + pos(a), "cf_business": pos(-a), "silently_lost": Z},
        "B_LAST_WRITER_PRES": {"bp_net": pres, "gti": sal + pos(pres), "cf_business": Z, "silently_lost": abs(books)},
        "C_LAST_WRITER_BOOKS": {"bp_net": books, "gti": sal + pos(books), "cf_business": pos(-books),
                                "silently_lost": abs(pres)},
    }


def c_spec_semantics(i, p):
    def consume(net, spec):
        x = min(pos(-net), pos(spec))
        net2, spec2 = net + x, spec - x
        return {"head_income": pos(net2) + pos(spec2), "cf_business": pos(-net2)}
    ns, s = i["true_non_spec_net"], i["true_spec_net"]
    return {"A_NET_EXCLUSIVE": consume(ns, s), "B_NET_INCLUSIVE_MISREAD": consume(ns + s, s)}


def c_capital_loss(i, p):
    st, lt = i["STCL"], i["LTCL"]
    return {"A_FIELD_IN_DOCUMENT": {"cf_STCL": st, "cf_LTCL": lt, "lost": Z},
            "B_DOCUMENT_ONLY_0_1_0": {"cf_STCL": Z, "cf_LTCL": Z, "lost": st + lt}}


def c_s80(i, p):
    req = p["CF_REQUIRES_TIMELY_RETURN"]
    bl, hl = i["business_loss_unabsorbed"], i["hp_loss_unabsorbed"]

    def cf(timely):
        return {"cf_business": bl if (timely or not req["BUSINESS_LOSS"]) else Z,
                "cf_hp": hl if (timely or not req["HP_LOSS"]) else Z}
    return {"A_RETURN_BY_DUE_DATE": cf(True), "B_BELATED_139_4": cf(False)}


def c_regime(i, p):
    sd = p["STD_DEDUCTION_SALARY"]
    g, d = i["gross_salary"], i["old_regime_deductions_allowed"]
    old = pos(g - sd["OLD"] - d)
    new = pos(g - sd["NEW"])
    return {"A_BOTH_REGIMES_AVAILABLE": {"taxable_old": old, "taxable_new": new, "income_difference": new - old},
            "B_OLD_NOT_AVAILABLE_BELATED": {"taxable_new": new}}


def c_normal_stcg(i, p):
    s, sal = i["stcg_normal_rate"], i["salary"]
    return {"A_NEW_BUCKET_STCG_NORMAL": {"normal_rate_income": sal + s, "special_rate_income": Z},
            "B_MISFILED_AS_STCG_111A": {"normal_rate_income": sal, "special_rate_income": s},
            "C_DROPPED": {"normal_rate_income": sal, "special_rate_income": Z, "understated": s}}


def c_vda(i, p):
    v, o = i["vda_business_profit"], i["other_business_net"]
    n = v + o
    return {"A_VDA_ISOLATED": {"vda_income": v, "business_net": pos(o), "cf_business": pos(-o), "gti": v + pos(o)},
            "B_NETTED_IN_BP_HEAD": {"vda_income": Z, "business_net": pos(n), "cf_business": pos(-n), "gti": pos(n)}}


def c_online_games(i, p):
    w, b = i["online_games_net_winnings"], i["business_net"]
    loss = pos(-b)
    x = min(loss, w)
    return {"A_SEPARATE_NO_SETOFF_BUCKET": {"gti": w + pos(b), "cf_business": loss},
            "B_LUMPED_IN_OTHER_SOURCES_NORMAL": {"gti": w - x + pos(b), "cf_business": loss - x}}


def c_pres_turnover(i, p):
    d, o, ais = i["turnover_digital"], i["turnover_other"], i["gst_turnover_in_ais"]
    deemed = ceil2(d * p["PRES_44AD_RATE_DIGITAL"]) + ceil2(o * p["PRES_44AD_RATE_OTHER"])
    t = d + o
    return {"A_TURNOVER_CARRIED": {"deemed_profit": deemed, "turnover_total": t, "ais_gap": pos(ais - t)},
            "B_NET_ONLY": {"deemed_profit": deemed}}


def c_order(i, p):
    loss, os_, st = i["business_loss"], i["other_sources_normal"], i["stcg_111a"]

    def run(pools):
        rem, out = loss, {}
        for name, v in pools:
            x = min(rem, v)
            out[name] = v - x
            rem -= x
        return out, rem
    a, ra = run([["os", os_], ["st", st]])
    b, rb = run([["st", st], ["os", os_]])
    return {"A_NORMAL_RATE_FIRST": {"gti": a["os"] + a["st"], "normal_rate_income": a["os"],
                                    "special_rate_income": a["st"], "cf_business": ra},
            "B_SPECIAL_RATE_FIRST": {"gti": b["os"] + b["st"], "normal_rate_income": b["os"],
                                     "special_rate_income": b["st"], "cf_business": rb}}


def c_hp_cap(i, p):
    loss, sal = pos(-i["hp_net"]), i["salary"]
    cap = p["HP_INTER_HEAD_CAP"]
    x = min(loss, cap, sal)
    return {"A_ANY_PROVENANCE": {"setoff": x, "cf_hp": loss - x, "salary_after": sal - x}}


def c_regime_invariant(i, p):
    d = abs(i["old_bp"] - i["new_bp"])
    return {"A_RULE_PRESENT": {"false_difference_shown": Z}, "B_NO_RULE": {"false_difference_shown": d}}


def c_pres_rounding(i, p):
    exact = i["turnover_digital"] * p["PRES_44AD_RATE_DIGITAL"]
    return {"A_CEILING": {"deemed": ceil2(exact)}, "B_HALF_UP": {"deemed": half2(exact)}}


def c_os_loss(i, p):
    o, sal = i["os_net"], i["salary"]
    return {"A_SIGNED_OS": {"gti": pos(sal + o)}, "B_FORCED_ZERO": {"gti": sal + pos(o)}}


def c_specified(i, p):
    loss, os_ = pos(-i["specified_business_net"]), i["other_sources_normal"]
    x = min(loss, os_)
    return {"A_MARKER_PRESENT": {"gti": os_, "cf_specified_business": loss},
            "B_NO_MARKER": {"gti": os_ - x, "cf_specified_business": Z, "cf_business": loss - x}}


CALCS = {
    "BUSINESS_PRODUCERS": c_business_producers, "SPEC_SEMANTICS": c_spec_semantics,
    "CAPLOSS_PASSTHROUGH": c_capital_loss, "S80_CARRY_FORWARD": c_s80, "REGIME_AVAILABILITY": c_regime,
    "NORMAL_STCG": c_normal_stcg, "VDA_ISOLATION": c_vda, "ONLINE_GAMES": c_online_games,
    "PRES_TURNOVER": c_pres_turnover, "ORDER_COMPOSITION": c_order, "HP_CAP_SPLIT": c_hp_cap,
    "REGIME_INVARIANT": c_regime_invariant, "PRES_ROUNDING": c_pres_rounding, "OS_LOSS": c_os_loss,
    "SPECIFIED_BUSINESS": c_specified,
}


def check_vector_list(data, params):
    seen, n_calc, n_struct, n_fields = set(), 0, 0, 0
    for vec in data["vectors"]:
        vid = vec.get("id")
        if vid in seen:
            raise CheckError("duplicate vector id %s" % vid)
        seen.add(vid)
        for key in ("finding", "calc", "severity", "inputs", "readings", "expected_behaviour"):
            if key not in vec:
                raise CheckError("%s: missing %s" % (vid, key))
        if vec["severity"] not in ("HIGH", "MEDIUM", "LOW") or not vec["expected_behaviour"].strip():
            raise CheckError("%s: bad severity or empty expected_behaviour" % vid)
        if vec["calc"] == "NONE":
            if vec["readings"]:
                raise CheckError("%s: a structural vector must not carry readings" % vid)
            n_struct += 1
            continue
        calc = CALCS.get(vec["calc"])
        if calc is None:
            raise CheckError("%s: unknown calc %s" % (vid, vec["calc"]))
        inputs = {k: money(v, vid + ".inputs." + k) for k, v in vec["inputs"].items()}
        got, exp = calc(inputs, params), vec["readings"]
        if set(got) != set(exp):
            raise CheckError("%s: reading names differ: %s vs %s" % (vid, sorted(got), sorted(exp)))
        for rname, fields in exp.items():
            if set(fields) != set(got[rname]):
                raise CheckError("%s/%s: field names differ" % (vid, rname))
            for f, s in fields.items():
                want, have = money(s, "%s/%s/%s" % (vid, rname, f)), got[rname][f]
                if have != have.quantize(Q):
                    raise CheckError("%s/%s/%s: recomputed value not rounded to paise: %s" % (vid, rname, f, have))
                if have != want:
                    raise CheckError("%s/%s/%s: vector says %s, recomputed %s" % (vid, rname, f, want, have))
                n_fields += 1
        n_calc += 1
    return len(seen), n_calc, n_struct, n_fields


FORBIDDEN = ["100% " + "accurate", "ca-" + "approved", "cleartax " + "killer", "drive.goo" + "gle.com",
             '"approved": ' + "true", '"filing_ready": ' + "true", '"ca_reviewed": ' + "true",
             '"production_ready": ' + "true"]
CAPACITY_WORDS = re.compile(r"\b(" + "supp" + "orts|hand" + r"les)\b", re.IGNORECASE)
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
AADHAAR_RE = re.compile(r"\b[2-9][0-9]{3}[ -][0-9]{4}[ -][0-9]{4}\b")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![0-9.])(\+91[ -]?)?[6-9][0-9]{9}(?![0-9]|\.[0-9])")


def lint_text(text, label):
    low = text.lower()
    for phrase in FORBIDDEN:
        if phrase in low:
            raise CheckError("%s: forbidden wording %r" % (label, phrase))
    for rx, what in ((CAPACITY_WORDS, "unmeasured capacity verb"), (PAN_RE, "PAN-like string"),
                     (AADHAAR_RE, "Aadhaar-like number"), (EMAIL_RE, "e-mail address"),
                     (PHONE_RE, "phone-like number")):
        m = rx.search(text)
        if m:
            raise CheckError("%s: %s %r" % (label, what, m.group(0)))


def slice_files(root):
    files = [f for f in sorted(root.rglob("*")) if f.is_file() and f.name != "MANIFEST.sha256"
             and "__pycache__" not in f.parts]
    files += [root.parent / n for n in SLICE_DOCS if (root.parent / n).is_file()]
    return files


def lint(root):
    n = 0
    for f in slice_files(root):
        lint_text(f.read_text(encoding="utf-8"), f.name)
        n += 1
    return n


def self_tests(root, params):
    count = [0]
    text = (root / "vectors.json").read_text(encoding="utf-8")

    def expect_fail(fn, label):
        try:
            fn()
        except CheckError:
            count[0] += 1
            return
        raise CheckError("self-test not caught: " + label)

    def tweak(path_fn):
        data = loads(text)
        path_fn(data)
        return lambda: check_vector_list(data, params)

    expect_fail(tweak(lambda d: d["vectors"][0]["readings"]["A_MERGED_BY_SETOFF"].__setitem__("gti", "900000.01")),
                "one-paisa change")
    expect_fail(lambda: money("500000.0", "t"), "one-decimal money")
    expect_fail(lambda: money("-0.00", "t"), "negative zero")
    expect_fail(lambda: money("0500000.00", "t"), "leading zero")
    expect_fail(tweak(lambda d: d["vectors"][1]["readings"].pop("B_NET_INCLUSIVE_MISREAD")), "missing reading")
    expect_fail(lambda: loads('{"a": 1.5}'), "JSON float")
    expect_fail(lambda: loads('{"a": NaN}'), "JSON NaN")
    expect_fail(lambda: loads('{"a": "1.00", "a": "2.00"}'), "duplicate key")
    bad_params = loads((root / "params.json").read_text(encoding="utf-8"))
    del bad_params["legal"]["HP_INTER_HEAD_CAP"]["citations"]["IT_ACT_2025"]
    expect_fail(lambda: validate_params(bad_params), "missing 2025 citation")
    expect_fail(lambda: lint_text("this is 100% " + "accurate", "t"), "forbidden phrase")
    expect_fail(lambda: lint_text("id " + "ABCDE" + "1234" + "F", "t"), "PAN-like string")
    expect_fail(lambda: lint_text("the engine " + "hand" + "les 30 users", "t"), "capacity verb")
    return count[0]


def check_manifest(root):
    man = root / "MANIFEST.sha256"
    if not man.exists():
        return "absent"
    repo = root.parents[2]
    listed = set()
    for line in man.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("  ")
        if len(parts) != 3:
            raise CheckError("bad manifest line: %r" % line)
        digest, size, rel = parts
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise CheckError("unsafe manifest path %s" % rel)
        data = (repo / rel).read_bytes() if (repo / rel).is_file() else None
        if data is None or hashlib.sha256(data).hexdigest() != digest or len(data) != int(size):
            raise CheckError("manifest mismatch or missing file: %s" % rel)
        listed.add(rel)
    for f in slice_files(root):
        if f.relative_to(repo).as_posix() not in listed:
            raise CheckError("file not in manifest: %s" % f.relative_to(repo).as_posix())
    return "%d files verified" % len(listed)


def run_all(root):
    params = load_params(root)
    vec = check_vector_list(loads((root / "vectors.json").read_text(encoding="utf-8")), params)
    return vec, lint(root), self_tests(root, params), check_manifest(root)


def mutate(root):
    src = Path(__file__).read_text(encoding="utf-8")
    head, sep, tail = src.partition("# == MUTATION TABLE ==")
    killed, survivors = 0, []
    with tempfile.TemporaryDirectory() as td:
        for idx, (old, new) in enumerate(MUTANTS, 1):
            if head.count(old) != 1:
                raise CheckError("mutant %d anchor not unique: %r" % (idx, old))
            mpath = Path(td) / ("mutant_%02d.py" % idx)
            mpath.write_text(head.replace(old, new) + sep + tail, encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(mpath), "--root", str(root)],
                               capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                killed += 1
            else:
                survivors.append(idx)
    return killed, len(MUTANTS), survivors


def main(argv):
    root = Path(__file__).resolve().parent
    if "--root" in argv:
        root = Path(argv[argv.index("--root") + 1]).resolve()
    try:
        (nvec, ncalc, nstruct, nfields), nlint, nself, man = run_all(root)
        print("PEER-CHECK OK: vectors=%d (recomputed=%d, structural=%d), reading-fields=%d, self-tests=%d/12, "
              "lint-files=%d, manifest=%s" % (nvec, ncalc, nstruct, nfields, nself, nlint, man))
        if "--mutate" in argv:
            killed, planted, surv = mutate(root)
            print("MUTATION: killed %d/%d, survivors: %s" % (killed, planted, surv or "none"))
            if surv:
                return 1
    except CheckError as exc:
        print("PEER-CHECK FAIL: %s" % exc)
        return 1
    except Exception as exc:  # never crash silently
        print("PEER-CHECK ERROR: %s: %s" % (type(exc).__name__, exc))
        return 2
    return 0


# == MUTATION TABLE ==
MUTANTS = [
    ("rounding=ROUND_CEILING)", "rounding=ROUND_HALF_UP)"),
    ("consume(ns + s, s)", "consume(ns, s)"),
    ('bl if (timely or not req["BUSINESS_LOSS"]) else Z', "bl"),
    ('pos(g - sd["OLD"] - d)', 'pos(g - sd["NEW"] - d)'),
    ('"gti": v + pos(o)}', '"gti": v + o}'),
    ('"gti": w - x + pos(b)', '"gti": w + pos(b)'),
    ('ceil2(o * p["PRES_44AD_RATE_OTHER"])', 'ceil2(o * p["PRES_44AD_RATE_DIGITAL"])'),
    ('b, rb = run([["st", st], ["os", os_]])', 'b, rb = run([["os", os_], ["st", st]])'),
    ("x = min(loss, cap, sal)", "x = min(loss, sal)"),
    ('"A_SIGNED_OS": {"gti": pos(sal + o)}', '"A_SIGNED_OS": {"gti": sal}'),
    (r'\.[0-9]{2}$")', r'\.[0-9]{1,2}$")'),
    ("if k in out:", "if False:"),
    ("    for phrase in FORBIDDEN:\n", "    for phrase in []:\n"),
    ("a = pres + books", "a = pres - books"),
    (' or value == "-0.00"', ""),
]

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
