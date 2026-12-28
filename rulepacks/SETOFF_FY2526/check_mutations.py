#!/usr/bin/env python3
"""Mutation check for SETOFF_FY2526: plants deliberate bugs, runs test_pack.py on each mutant, lists survivors.

Run:  python3 -I rulepacks/SETOFF_FY2526/check_mutations.py [--anchors-only]
Each mutant is (id, file, old, new, what). `old` must occur exactly once in the file. The pack folder is copied to a
temp dir (without MANIFEST.sha256) so nothing in the repo is touched. Exit 0 = every mutant killed.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL, PACK = "reference_model.py", "pack.json"
TRUE = "tr" + "ue"

MUTANTS = [
    ("M01", MODEL, r'r"(0|[1-9][0-9]*)\.[0-9]{2}")', r'r"(0|[1-9][0-9]*)\.[0-9]{1,2}")', "money accepts one decimal"),
    ("M02", MODEL, r'(0|[1-9][0-9]*)\.[0-9]{2}")', r'([0-9]+)\.[0-9]{2}")', "money accepts leading zeros"),
    ("M03", MODEL, '        if body == "0.00":\n            _fail("NEGATIVE_ZERO", path)', '        if False:\n            _fail("NEGATIVE_ZERO", path)', "negative zero accepted"),
    ("M04", MODEL, '        if not signed:\n            _fail("NEGATIVE_NOT_ALLOWED", path)', '        if False:\n            _fail("NEGATIVE_NOT_ALLOWED", path)', "negative allowed in unsigned head"),
    ("M05", MODEL, '    if d > P["max_abs"]:\n        _fail("AMOUNT_OUT_OF_RANGE", path)', '    if False:\n        _fail("AMOUNT_OUT_OF_RANGE", path)', "no amount ceiling"),
    ("M06", MODEL, '        if k in out:\n            raise InputError("DUPLICATE_KEY"', '        if False:\n            raise InputError("DUPLICATE_KEY"', "duplicate JSON keys accepted"),
    ("M07", MODEL, '        if k not in allowed:\n            _fail("UNKNOWN_FIELD", _join(path, k))', '        if False:\n            _fail("UNKNOWN_FIELD", _join(path, k))', "unknown fields accepted"),
    ("M08", MODEL, '        if k not in obj:\n            _fail("MISSING_FIELD", _join(path, k))', '        if False:\n            _fail("MISSING_FIELD", _join(path, k))', "missing fields accepted"),
    ("M09", MODEL, 'if doc["period"] != P["period"]:', 'if False:', "period not checked"),
    ("M10", MODEL, 'if doc["act"] != P["act"]:', 'if False:', "act not checked"),
    ("M11", MODEL, 'if doc["ici_version"] != P["ici_version"]:', 'if False:', "version not checked"),
    ("M12", MODEL, '            if size > P["max_bytes"]:\n                _fail("INPUT_TOO_LARGE")', '            if False:\n                _fail("INPUT_TOO_LARGE")', "text size limit removed"),
    ("M13", MODEL, '            if len(raw) > P["max_bytes"]:\n                _fail("INPUT_TOO_LARGE")', '            if False:\n                _fail("INPUT_TOO_LARGE")', "byte size limit removed"),
    ("M14", MODEL, 'if d > P["max_depth"]:', 'if d > 99999:', "nesting limit effectively removed"),
    ("M15", MODEL, '        elif not (cur is None or isinstance(cur, (str, bool, int))):', '        elif False:', "floats allowed in pass-through content"),
    ("M16", MODEL, 'if any(e.get("source") == "CG_PASS_THROUGH" for e in part["set_off"][1]):', 'if False:', "capital loss can be passed through twice"),
    ("M17", MODEL, 'a_hp = min(l_hp, P["hp_cap"]) if P["hp_allowed"][regime] else ZERO', 'a_hp = l_hp if P["hp_allowed"][regime] else ZERO', "house-property cap ignored"),
    ("M18", MODEL, 'if P["hp_allowed"][regime] else ZERO', 'if P["hp_allowed"]["OLD"] else ZERO', "regime swapped: new regime gets old-regime permission"),
    ("M19", MODEL, 'min(l_hp, P["hp_cap"])', 'min(l_hp, P["hp_cap"] + Decimal("0.01"))', "cap off by one paise"),
    ("M20", MODEL, '                pools[target] -= x', '                pools[target] += x', "sign flipped when absorbing"),
    ("M21", MODEL, '                avail[kind] -= x', '                avail[kind] -= ZERO', "loss never used up"),
    ("M22", MODEL, '        spec_loss = -pools[SPEC]\n        pools[SPEC] = ZERO', '        spec_loss = -pools[SPEC]\n        pass', "speculative loss left in the head"),
    ("M23", MODEL, 'x = min(-pools[BUS], pools[SPEC])', 'x = max(-pools[BUS], pools[SPEC])', "intra-head amount uses max"),
    ("M24", MODEL, 'if P["nonspec_vs_spec"] and pools[BUS] < 0 and pools[SPEC] > 0:', 'if False:', "intra-head set-off disabled"),
    ("M25", MODEL, '        for target in P["orders"][reading][kind]:', '        for target in P["orders"][reading][kind] + ([SAL] if kind == "BUSINESS_LOSS" else []):', "business loss may reduce salary"),
    ("M26", MODEL, '        for target in P["orders"][reading][kind]:', '        for target in P["orders"][reading][kind] + (["capital_gains.VDA_115BBH"] if kind == "BUSINESS_LOSS" else []):', "business loss may reduce VDA income"),
    ("M27", MODEL, 'for kind in P["loss_source_order"]:', 'for kind in reversed(P["loss_source_order"]):', "least restricted loss processed first"),
    ("M28", MODEL, '"hp_cf": hp_unabsorbed if hp_cf_allowed else ZERO}', '"hp_cf": ZERO}', "house-property carry-forward dropped"),
    ("M29", MODEL, 'alt = _absorb(regime, pools_in, _other(reading, P), allowed, P)', 'alt = _absorb(regime, pools_in, reading, allowed, P)', "alternative reading equals the default"),
    ("M30", MODEL, 'order_dependent = any(main["pools"][p] != alt["pools"][p] for p in main["pools"])', 'order_dependent = any(main["pools"][p] == alt["pools"][p] for p in main["pools"])', "ORDER_DEPENDENT condition inverted"),
    ("M31", MODEL, 'if any(P["cf_timely"][k] for k, a, s in cf):', 'if False:', "timely-return warning dropped"),
    ("M32", MODEL, 'main["l_hp"] > P["hp_cap"]:', 'main["l_hp"] >= P["hp_cap"]:', "cap warning fires at the cap"),
    ("M33", MODEL, 'if losses_present and totals["no_setoff_income"] > 0:', 'if losses_present or totals["no_setoff_income"] > 0:', "no-set-off warning condition loosened"),
    ("M34", MODEL, '            if amt > 0:\n                bf_count += 1', '            if amt > Decimal("0.01"):\n                bf_count += 1', "brought-forward threshold off by one paise"),
    ("M35", MODEL, 'if parsed["bf_count"] > 0:', 'if False:', "brought-forward losses silently ignored"),
    ("M36", MODEL, 'if _sum(main["pools"].values()) != _sum(pools_in.values()) + cf_current + main["hp_lapsed"]:', 'if False:', "conservation guard removed"),
    ("M37", MODEL, 'if any(v < 0 for v in main["pools"].values()):', 'if False:', "negative-head guard removed"),
    ("M38", MODEL, 's = format(d, "f")', 's = format(d, "e")', "money rendered with exponent notation"),
    ("M39", MODEL, 'for k in P["cf_order"] if cf_amount[k] > 0]', 'for k in reversed(P["cf_order"]) if cf_amount[k] > 0]', "carry-forward order not canonical"),
    ("M40", MODEL, 'd = Decimal(body)', 'd = Decimal(float(body))', "float used for money"),
    ("M41", MODEL, 'if regime == P["hp_cf_adr_regime"] and main["hp_unabsorbed"] > 0:\n        warnings.append', 'if False:\n        warnings.append', "ADR-011 carry-forward reading warning dropped"),
    ("M42", MODEL, 'regimes = [r for r in REGIMES if r in parsed["parts"]]', 'regimes = [r for r in REGIMES if r in parsed["parts"]][:1]', "DUAL: second regime skipped"),
    ("M53", MODEL, 'if "options" in req:', 'if req.get("options") is not None:', "options: null treated as absent"),
    ("M54", MODEL, 'if "taxpayer" in doc:', 'if doc.get("taxpayer") is not None:', "taxpayer: null treated as absent"),
    ("M43", PACK, '"value": "200000.00"', '"value": "250000.00"', "pack.json: cap changed"),
    ("M44", PACK, '"value": {"OLD": true, "NEW": false},\n      "unit": "bool_by_regime",\n      "citations"', '"value": {"OLD": true, "NEW": true},\n      "unit": "bool_by_regime",\n      "citations"', "pack.json: new regime allowed inter-head set-off"),
    ("M45", PACK, '"BUSINESS_LOSS": 8, "SPECULATIVE_LOSS": 4', '"BUSINESS_LOSS": 8, "SPECULATIVE_LOSS": 8', "pack.json: speculative loss kept 8 years"),
    ("M46", PACK, '"CF_REQUIRES_TIMELY_RETURN": {\n      "value": {"HP_LOSS": false', '"CF_REQUIRES_TIMELY_RETURN": {\n      "value": {"HP_LOSS": ' + TRUE, "pack.json: house-property carry-forward needs a timely return"),
    ("M47", PACK, '"default": "NORMAL_RATE_FIRST",\n      "alternative": "SPECIAL_RATE_FIRST"', '"default": "SPECIAL_RATE_FIRST",\n      "alternative": "NORMAL_RATE_FIRST"', "pack.json: default and alternative readings swapped"),
    ("M48", PACK, '"loss_source_order": ["BUSINESS_LOSS", "HP_LOSS"]', '"loss_source_order": ["HP_LOSS", "BUSINESS_LOSS"]', "pack.json: loss source order swapped"),
    ("M49", PACK, '"value": {"OLD": true, "NEW": true},\n      "unit": "bool_by_regime",\n      "adr011"', '"value": {"OLD": true, "NEW": false},\n      "unit": "bool_by_regime",\n      "adr011"', "pack.json: new-regime HP carry-forward switched off"),
    ("M50", PACK, '"MAX_ABS_AMOUNT": {"value": "999999999999.99"', '"MAX_ABS_AMOUNT": {"value": "9999999999999.99"', "pack.json: amount ceiling raised"),
    ("M51", PACK, '"approved": false', '"approved": ' + TRUE, "pack.json: approval claim flag set"),
    ("M52", PACK, '"NO_SETOFF_POOLS": {\n      "value": ["capital_gains.VDA_115BBH", "other_sources.special.WINNINGS_115BB"]', '"NO_SETOFF_POOLS": {\n      "value": ["capital_gains.VDA_115BBH"]', "pack.json: winnings no longer protected"),
    ("M55", MODEL, '        if b in seen_cg:\n            _fail("DUPLICATE_BUCKET", ip + ".bucket")', '        if False:\n            _fail("DUPLICATE_BUCKET", ip + ".bucket")', "ICI 0.1 duplicate CG bucket accepted"),
    ("M56", MODEL, '        run_applied[key] = run_applied.get(key, ZERO) + Decimal(a["amount"])', '        run_applied[key] = Decimal(a["amount"])', "ICI 0.1 multi-bucket applied overwrites instead of sums"),
    ("M57", MODEL, '    if env["workings"].get("alternative_document") is not None:\n        env["workings"]["alternative_document"] = _to_ici_doc(env["workings"]["alternative_document"])', '    if False:\n        env["workings"]["alternative_document"] = _to_ici_doc(env["workings"]["alternative_document"])', "ICI 0.1 alternative_document left in A6 shape"),
    ("M58", MODEL, '    doc = request["ici"]\n    _plain(doc, "ici")', '    doc = request["ici"]', "ICI 0.1 pass-through float check bypassed"),
]


def copy_tree(dst):
    root = dst / "rulepacks" / "SETOFF_FY2526"
    shutil.copytree(HERE, root, ignore=shutil.ignore_patterns("MANIFEST.sha256", "__pycache__", "check_mutations.py"))
    return root


def run_tests(root):
    r = subprocess.run([sys.executable, "-I", str(root / "test_pack.py"), "--quiet", "--fail-fast"],
                       capture_output=True, text=True, timeout=600)
    lines = (r.stdout + r.stderr).strip().splitlines()
    fail = next((ln for ln in lines if ln.startswith("FAIL ")), "")
    last = lines[-1] if lines else ""
    return r.returncode, fail, last


def main():
    anchors_only = "--anchors-only" in sys.argv
    bad = []
    for mid, fname, old, new, what in MUTANTS:
        text = (HERE / fname).read_text(encoding="utf-8")
        if text.count(old) != 1:
            bad.append("%s: anchor occurs %d times in %s" % (mid, text.count(old), fname))
    if bad:
        print("ANCHOR PROBLEMS:\n  " + "\n  ".join(bad))
        return 2
    print("anchors ok: %d mutants (%d in %s, %d in %s)" % (len(MUTANTS), sum(m[1] == MODEL for m in MUTANTS), MODEL,
                                                          sum(m[1] == PACK for m in MUTANTS), PACK))
    if anchors_only:
        return 0
    with tempfile.TemporaryDirectory() as td:
        base = copy_tree(Path(td) / "baseline")
        code, fail, last = run_tests(base)
        print("baseline on the copy: %s" % last)
        if code != 0:
            print("BASELINE FAILS - mutation results would be meaningless")
            return 2
        killed, survivors = 0, []
        for mid, fname, old, new, what in MUTANTS:
            work = copy_tree(Path(td) / mid)
            path = work / fname
            path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
            code, fail, last = run_tests(work)
            if code != 0:
                killed += 1
                print("%s killed  (%s)  %s" % (mid, what, fail[:90] if fail else "crash at load: " + last[:70]))
            else:
                survivors.append((mid, what))
                print("%s SURVIVED (%s)" % (mid, what))
    print("MUTATION: planted %d, killed %d, survivors: %s" % (len(MUTANTS), killed, survivors or "none"))
    return 0 if not survivors else 1


if __name__ == "__main__":
    sys.exit(main())
