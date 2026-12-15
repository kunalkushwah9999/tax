"""Mutation self-check for HPOS_FY2526 (DEV-01, M1).

Copies this pack to a temporary directory, plants one defect at a time (a moved threshold, a swapped regime,
a missing cap, a rounding change, a sign flip, an off-by-one), runs test_pack.py on the copy and requires
every mutant to FAIL at least one test. Writes mutation_results.json with the hash of every pack file.
Usage: python3 check_mutations.py [output_path]
Standard library only; no subprocess; writes only to a temporary directory and the output path.
"""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_HASH = ("mutation_results.json", "MANIFEST.sha256")

# (id, description, old text (must occur exactly once), new text) in reference_impl.py
PY_MUTANTS = [
    ("M01", "municipal tax check > moved to >=", 'if taxes_ded > gav:', 'if taxes_ded >= gav:'),
    ("M02", "vacancy rule applies even with zero vacancy months", 'elif p["vac"] > 0 and r < er:', 'elif p["vac"] >= 0 and r < er:'),
    ("M03", "standard rent cap removed", 'er = min(er_base, p["sr"]) if p["sr"] > ZERO else er_base', 'er = er_base'),
    ("M04", "sixth pre-construction instalment allowed", 'if k <= cnt:', 'if k <= cnt + 1:'),
    ("M05", "five-year completion window off by one", 'p["cy"] + 1 > p["bfy"] + 1', 'p["cy"] + 1 >= p["bfy"] + 1'),
    ("M06", "1 April 1999 cut-off moved a year", 'if p["bfy"] < int(P["sop_enhanced_first_fy_start"]):', 'if p["bfy"] <= int(P["sop_enhanced_first_fy_start"]):'),
    ("M07", "regime swapped for self-occupied interest", 'if regime == "NEW":  # R-HPOS-08 step 2', 'if regime == "OLD":  # R-HPOS-08 step 2'),
    ("M08", "gift threshold > moved to >=", 'gifts_tax = gifts if gifts > Decimal(P["gift_threshold"]) else ZERO', 'gifts_tax = gifts if gifts >= Decimal(P["gift_threshold"]) else ZERO'),
    ("M09", "rounding mode half-up changed to half-even", 'return x.quantize(CENT, rounding=ROUND_HALF_UP)', 'return x.quantize(CENT, rounding="ROUND_HALF_EVEN")'),
    ("M10", "sign flip on the loss", 'loss = -net if net < ZERO else ZERO', 'loss = net if net < ZERO else ZERO'),
    ("M11", "set-off cap missing", 'sa = min(loss, cap)', 'sa = loss'),
    ("M12", "aggregation amount ignores the limit", 'agg = net if net >= ZERO else -sa', 'agg = net'),
    ("M13", "family pension deduction takes the larger of the two", 'fp_ded = min(', 'fp_ded = max('),
    ("M14", "family pension caps swapped between regimes", 'if regime == "NEW" else Decimal(P["family_pension_cap_old"])', 'if regime == "OLD" else Decimal(P["family_pension_cap_old"])'),
    ("M15", "dividend interest deduction takes the larger of the two", 'div_ded = min(', 'div_ded = max('),
    ("M16", "arrears 30% deduction dropped", 'arr_tax = p["arrears"] - _q(p["arrears"] * Decimal(P["arrears_deduction_percent"]) / HUNDRED)', 'arr_tax = p["arrears"]'),
    ("M17", "arrears sign flipped in income", 'income = nav - sd - allowed + arr_tax', 'income = nav - sd - allowed - arr_tax'),
    ("M18", "co-ownership share not applied", 'gav = _q(gav_full * p["share"] / HUNDRED)', 'gav = gav_full'),
    ("M19", "pre-construction instalment not divided", 'inst = _q(p["precon"] / cnt)', 'inst = p["precon"]'),
    ("M20", "self-occupied interest cap missing", 'allowed = min(claim, cap)', 'allowed = claim'),
    ("M21", "regime swapped in the loss logic", 'if regime == "OLD":  # R-HPOS-12', 'if regime == "NEW":  # R-HPOS-12'),
    ("M22", "standard deduction not rounded", 'sd = _q(nav * Decimal(P["std_deduction_percent"]) / HUNDRED)', 'sd = nav * Decimal(P["std_deduction_percent"]) / HUNDRED'),
    ("M23", "property count limit > moved to >=", 'if len(props_in) > int(P["max_properties_in_scope"]):', 'if len(props_in) >= int(P["max_properties_in_scope"]):'),
    ("M24", "self-occupied count limit > moved to >=", 'if sum(1 for p in props if p["type"] == "SELF_OCCUPIED") > int(P["max_self_occupied_nil"]):', 'if sum(1 for p in props if p["type"] == "SELF_OCCUPIED") >= int(P["max_self_occupied_nil"]):'),
    ("M25", "loan purpose demanded even with no interest", 'elif claim > ZERO:', 'elif claim >= ZERO:'),
    ("M26", "money regex drops \\Z allowing trailing newline", r'_MONEY = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}\Z")', r'_MONEY = re.compile(r"^\d+\.\d{2}$")'),
    ("M27", "leading zero regex bypassed", r'_PCT = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")', r'_PCT = re.compile(r"^\d+(\.\d+)?$")'),
    ("M28", "aggregate SOP ceiling decrements skipped", 'next_sop_rem = max(ZERO, sop_rem - allowed)', 'next_sop_rem = sop_rem'),
    ("M29", "aggregate cap ignored (cap = cap_ind only)", 'cap = min(cap_ind, sop_rem)', 'cap = cap_ind'),
    ("M30", "missing parameter check disabled", 'if k not in P or P[k] is None:', 'if False:'),
]
# (id, description, parameter name, new value) in rules.json
PARAM_MUTANTS = [
    ("P01", "self-occupied enhanced cap +1", "sop_interest_cap_enhanced", "200001.00"),
    ("P02", "self-occupied basic cap +1", "sop_interest_cap_basic", "30001.00"),
    ("P03", "standard deduction 31%", "std_deduction_percent", "31"),
    ("P04", "loss set-off cap +1", "loss_setoff_cap", "200001.00"),
    ("P05", "gift threshold +1", "gift_threshold", "50001.00"),
    ("P06", "family pension old limit +1", "family_pension_cap_old", "15001.00"),
    ("P07", "family pension new limit +1", "family_pension_cap_new", "25001.00"),
    ("P08", "dividend interest cap 21%", "dividend_interest_cap_percent", "21"),
    ("P09", "arrears deduction 29%", "arrears_deduction_percent", "29"),
    ("P10", "property limit 3", "max_properties_in_scope", 3),
    ("P11", "six pre-construction instalments", "preconstruction_instalments", 6),
    ("P12", "1999 cut-off year 2000", "sop_enhanced_first_fy_start", 2000),
    ("P13", "completion window six years", "sop_enhanced_completion_years", 6),
    ("P14", "self-occupied limit 3", "max_self_occupied_nil", 3),
    ("P15", "family pension fraction one half", "family_pension_fraction", "1/2"),
    ("P16", "winnings bucket renamed", "winnings_bucket", "WINNINGS_115B"),
    ("P17", "supported income year changed", "supported_income_fy", "2024-25"),
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def copy_pack(dst):
    shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "mutation_results.json"))


def run_suite(pack_dir):
    """Run test_pack.py from pack_dir in this process; return (tests run, failures, errors)."""
    saved = list(sys.path)
    for name in ("reference_impl", "reference_model", "hpos_reference_impl", "test_pack"):
        sys.modules.pop(name, None)
    sys.path.insert(0, pack_dir)
    try:
        suite = unittest.TestLoader().loadTestsFromName("test_pack")
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        return result.testsRun, len(result.failures), len(result.errors)
    except Exception:  # an import failure counts as an error
        return 0, 0, 1
    finally:
        sys.path[:] = saved
        for name in ("reference_impl", "reference_model", "hpos_reference_impl", "test_pack"):
            sys.modules.pop(name, None)


def apply_py(pack_dir, old, new):
    path = os.path.join(pack_dir, "reference_impl.py")
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    if text.count(old) != 1:
        raise SystemExit("mutation target must occur exactly once: %r (found %d)" % (old, text.count(old)))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.replace(old, new))


def apply_param(pack_dir, name, value):
    path = os.path.join(pack_dir, "rules.json")
    with open(path, "r", encoding="utf-8") as fh:
        rules = json.load(fh)
    hits = 0
    for rule in rules:
        if name in rule["parameters"]:
            rule["parameters"][name]["value"] = value
            hits += 1
    if hits != 1:
        raise SystemExit("parameter not found exactly once: " + name)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rules, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")


def main(argv):
    out_path = argv[1] if len(argv) > 1 else None
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "baseline")
        copy_pack(base)
        run, failures, errors = run_suite(base)
        if failures or errors or run == 0:
            print("baseline does not pass: run=%d failures=%d errors=%d" % (run, failures, errors))
            return 2
        results = []
        for mid, desc, old, new in PY_MUTANTS:
            d = os.path.join(tmp, mid)
            copy_pack(d)
            apply_py(d, old, new)
            r, f, e = run_suite(d)
            results.append({"id": mid, "kind": "code", "file": "reference_impl.py", "description": desc, "killed": (f + e) > 0, "failing_tests": f + e})
        for mid, desc, name, value in PARAM_MUTANTS:
            d = os.path.join(tmp, mid)
            copy_pack(d)
            apply_param(d, name, value)
            r, f, e = run_suite(d)
            results.append({"id": mid, "kind": "parameter", "file": "rules.json", "description": desc, "killed": (f + e) > 0, "failing_tests": f + e})
    hashes = {}
    for name in sorted(os.listdir(HERE)):
        full = os.path.join(HERE, name)
        if os.path.isfile(full) and name not in SKIP_HASH and not name.endswith(".pyc"):
            hashes[name] = sha256(full)
    survived = [m["id"] for m in results if not m["killed"]]
    summary = {"pack_id": "HPOS_FY2526", "generated_by": "check_mutations.py", "python": sys.version.split()[0],
               "baseline": {"tests_run": run, "failures": failures, "errors": errors},
               "planted": len(results), "killed": len(results) - len(survived), "survived": survived,
               "mutants": results, "file_sha256": hashes}
    if out_path is not None:
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(summary, fh, indent=2, sort_keys=True, ensure_ascii=False)
            fh.write("\n")
    print("baseline tests run: %d, failures %d, errors %d" % (run, failures, errors))
    print("mutants planted: %d, killed: %d" % (summary["planted"], summary["killed"]))
    return 0 if not survived else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
