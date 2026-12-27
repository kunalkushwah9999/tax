#!/usr/bin/env python3
"""Compare SETOFF_FY2526 with the REAL ICI 0.1.0 examples (V08 -> V09 and I13) once they exist in the repo.

Run from anywhere:  python3 -I rulepacks/SETOFF_FY2526/contract_probe.py
Exit codes: 0 = every V08 -> V09 pair reproduced exactly; 2 = ICI_0_1/examples not found (nothing compared);
            3 = shape or value mismatch (details printed). Content status: DRAFT_UNAPPROVED.
The document shape inside this pack is ASSUMED (A6 in contrib/DEV-03/ICI_PEER_CHECK.md); this probe is how the
assumption gets checked against the real contract. It never edits anything.
"""
from decimal import Decimal
import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "_contracts" / "ICI_0_1" / "examples"


def load_model():
    spec = importlib.util.spec_from_file_location("setoff_reference_model", HERE / "reference_model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def strict_load(path):
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise ValueError("duplicate key %r in %s" % (k, path.name))
            out[k] = v
        return out
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_float=Decimal)


def find(prefix):
    return sorted(p for p in EXAMPLES.rglob("*.json") if p.name.upper().startswith(prefix))


def flatten(obj, prefix=""):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out.update(flatten(v, prefix + "." + k if prefix else k))
        return out
    if isinstance(obj, list):
        out = {}
        for i, v in enumerate(obj):
            out.update(flatten(v, "%s[%d]" % (prefix, i)))
        return out
    return {prefix: obj}


def diff_lines(got, want, limit=40):
    a, b = flatten(got), flatten(want)
    lines = []
    for k in sorted(set(a) | set(b)):
        if k not in a:
            lines.append("  only in V09: %s = %r" % (k, b[k]))
        elif k not in b:
            lines.append("  only in pack output: %s = %r" % (k, a[k]))
        elif a[k] != b[k]:
            lines.append("  differs: %s  pack=%r  V09=%r" % (k, a[k], b[k]))
    return lines[:limit], len(lines)


def as_request(doc):
    return doc if isinstance(doc, dict) and "ici" in doc else {"ici": doc}


def main():
    if not EXAMPLES.is_dir():
        print("CONTRACT PROBE SKIPPED: %s not found (nothing compared)." % EXAMPLES)
        return 2
    model = load_model()
    problems = 0
    v08s, v09s, i13s = find("V08"), find("V09"), find("I13")
    print("found: V08=%d V09=%d I13=%d file(s) under %s" % (len(v08s), len(v09s), len(i13s), EXAMPLES))
    if not v08s:
        print("MISMATCH: no V08 example found")
        problems += 1
    for i, p in enumerate(v08s):
        env = model.run(as_request(strict_load(p)))
        print("%s -> status %s" % (p.name, env["status"]))
        if env["status"] != "CALCULATED_UNAPPROVED":
            err = env["results"].get("error") if isinstance(env["results"], dict) else None
            print("  SHAPE MISMATCH (assumption A6): %s" % (err or env["scope_blocked"]))
            problems += 1
            continue
        if i < len(v09s):
            want = strict_load(v09s[i])
            want = want.get("results", {}).get("document", want) if isinstance(want, dict) else want
            lines, total = diff_lines(env["results"]["document"], want)
            if total:
                problems += 1
                print("  VALUE/SHAPE DIFFERENCES vs %s: %d (first %d shown)" % (v09s[i].name, total, len(lines)))
                print("\n".join(lines))
            else:
                print("  reproduces %s exactly" % v09s[i].name)
        else:
            print("  no V09 file to compare with")
    for p in i13s:
        env = model.run(as_request(strict_load(p)))
        err = env["results"].get("error") if isinstance(env["results"], dict) else None
        print("%s -> status %s %s (informational: which pack I13 targets is unknown)" % (
            p.name, env["status"], (err or {}).get("code", "")))
    print("PROBE RESULT: %s" % ("OK" if not problems else "%d problem(s)" % problems))
    return 0 if not problems else 3


if __name__ == "__main__":
    sys.exit(main())
