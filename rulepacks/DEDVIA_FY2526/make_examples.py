"""Writes examples/valid and examples/invalid (input + output) from scenarios.json and the reference model.
The outputs are regression snapshots (test_examples_match_current_output); correctness is proven by the hand-derived
vectors in scenarios.json, not by these files.   Run:  python3 -I make_examples.py
"""
from decimal import Decimal
import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODEL = load("reference_model", "reference_model.py")
SCEN = dict((s["id"], s) for s in json.load(open(os.path.join(HERE, "scenarios.json"), encoding="utf-8"), parse_float=Decimal)["scenarios"])
ENGINE = MODEL.Engine(MODEL.load_pack(os.path.join(HERE, "pack.json")))

VALID = [("E01_kitchen_sink_senior_old", "DV-KS-01"), ("E02_dual_new_vs_old", "DV-REG-02"),
         ("E03_order_dependent_80g_80gg", "DV-RDG-02-01"), ("E04_claimed_vs_supportable", "DV-SUP-01"),
         ("E05_overall_limit_binding", "DV-OVR-01"), ("E06_new_regime_loses_80c", "DV-REG-01"),
         ("E07_80eeb_ev_loan_boundary", "DV-EEB-01")]
INVALID = [("I01_negative_house_property", "DV-IN-01"), ("I02_unknown_capital_gain_bucket", "DV-IN-04"),
           ("I03_unsupported_section_old_regime", "DV-REG-05"),
           ("I07_invalid_date_format", "DV-IN-14")]


def write(folder, name, text):
    base = os.path.join(HERE, "examples", folder)
    os.makedirs(base, exist_ok=True)
    with open(os.path.join(base, name + ".input.json"), "w", encoding="utf-8") as fh:
        fh.write(text)
    with open(os.path.join(base, name + ".output.json"), "w", encoding="utf-8") as fh:
        json.dump(ENGINE.run(text.encode("utf-8")), fh, indent=1)
        fh.write("\n")


for folder, items in (("valid", VALID), ("invalid", INVALID)):
    for name, sid in items:
        write(folder, name, json.dumps(SCEN[sid]["input"], indent=1) + "\n")
base_doc = SCEN["DV-C80-01"]["input"]
dup = json.dumps(base_doc, indent=1)
write("invalid", "I04_duplicate_key", dup.replace('"ici_version": "0.1.0",', '"ici_version": "0.1.0",\n "ici_version": "0.1.0",', 1) + "\n")
write("invalid", "I05_money_as_json_number", dup.replace('"net": "1200000.00"', '"net": 1200000.00', 1) + "\n")
write("invalid", "I06_money_with_leading_zero", dup.replace('"net": "1200000.00"', '"net": "01200000.00"', 1) + "\n")
print("examples written")
