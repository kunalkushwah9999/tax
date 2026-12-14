#!/usr/bin/env python3
"""run_all.py - runs every DEV-07 S1 test module and prints real counts.

    python3 -I docs/security/tests/run_all.py                      (all modules)
    python3 -I docs/security/tests/run_all.py test_checker.py      (one module)
    python3 -I docs/security/tests/run_all.py test_repo.py:ManifestTool   (one class)
    python3 -I docs/security/tests/run_all.py --failfast ...       (stop at the first failure)

Modules are loaded by explicit path (under -I the script folder is not on sys.path).
Python bytecode is not written, so the zip stays clean.  Exit code 0 only if every test passed
and nothing was skipped silently; skips are counted and printed.
"""

import importlib.util
import io
import os
import sys
import time
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = ["test_checker.py", "test_verifier.py", "test_repo.py"]


def load(path):
    name = "dev07_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    failfast = "--failfast" in argv
    wanted = {}
    for a in argv[1:]:
        if a.startswith("-"):
            continue
        name, _, cls = a.partition(":")
        wanted.setdefault(name, [])
        if cls:
            wanted[name].append(cls)
    total = {"run": 0, "failures": 0, "errors": 0, "skipped": 0}
    problems = []
    t0 = time.time()
    for fn in MODULES:
        if wanted and fn not in wanted:
            continue
        path = os.path.join(HERE, fn)
        try:
            mod = load(path)
        except Exception as exc:  # a module that cannot even load is a failure
            print("%-18s LOAD ERROR %s: %s" % (fn, type(exc).__name__, exc))
            total["errors"] += 1
            problems.append("%s: cannot load (%s)" % (fn, exc))
            continue
        if wanted.get(fn):
            suite = unittest.TestSuite()
            for cls in wanted[fn]:
                suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(getattr(mod, cls)))
        else:
            suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
        stream = io.StringIO()
        res = unittest.TextTestRunner(stream=stream, verbosity=0, failfast=failfast).run(suite)
        passed = res.testsRun - len(res.failures) - len(res.errors) - len(res.skipped)
        print("%-18s run=%-4d passed=%-4d failures=%d errors=%d skipped=%d" % (
            fn, res.testsRun, passed, len(res.failures), len(res.errors), len(res.skipped)))
        total["run"] += res.testsRun
        total["failures"] += len(res.failures)
        total["errors"] += len(res.errors)
        total["skipped"] += len(res.skipped)
        for case, tb in res.failures + res.errors:
            problems.append("%s\n%s" % (case.id(), tb.strip().split("\n")[-1][:300]))
        for case, why in res.skipped:
            problems.append("SKIPPED %s: %s" % (case.id(), why))
    passed = total["run"] - total["failures"] - total["errors"] - total["skipped"]
    print("TESTS: run=%d passed=%d failures=%d errors=%d skipped=%d (%.1f s)" % (
        total["run"], passed, total["failures"], total["errors"], total["skipped"], time.time() - t0))
    for p in problems[:40]:
        print("  " + p)
    ok = total["failures"] == 0 and total["errors"] == 0 and total["skipped"] == 0 and total["run"] > 0
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
