"""Run every S1 test module. Usage: python3 -I app/tests/run_all.py [--only mod1,mod2] [--json out.json] [--ids]
Prints failures in detail and one summary line: RESULT passed=P failed=F errors=E skipped=S total=T"""
import importlib.util, json, pathlib, re, sys, time, unittest

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent


class Collect(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = []

    def _id(self, test):
        m = re.search(r"test_(T_[A-Z]+_\d+)", test.id())
        return m.group(1).replace("_", "-") if m else test.id().rsplit(".", 1)[-1]

    def addSuccess(self, test):
        self.rows.append((self._id(test), "PASS", ""))

    def addFailure(self, test, err):
        self.rows.append((self._id(test), "FAIL", self._exc_info_to_string(err, test)))

    def addError(self, test, err):
        self.rows.append((self._id(test), "ERROR", self._exc_info_to_string(err, test)))

    def addSkip(self, test, reason):
        self.rows.append((self._id(test), "SKIP", reason))


def main(argv):
    only = set(argv[argv.index("--only") + 1].split(",")) if "--only" in argv else None
    out_json = argv[argv.index("--json") + 1] if "--json" in argv else None
    total = {"PASS": 0, "FAIL": 0, "ERROR": 0, "SKIP": 0}
    allrows, t0 = [], time.time()
    for path in sorted(HERE.glob("test_s1_*.py")):
        if only and path.stem not in only:
            continue
        spec = importlib.util.spec_from_file_location(path.stem, str(path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[path.stem] = mod
        spec.loader.exec_module(mod)
        res = Collect()
        unittest.defaultTestLoader.loadTestsFromModule(mod).run(res)
        counts = {k: sum(1 for r in res.rows if r[1] == k) for k in total}
        for k in total:
            total[k] += counts[k]
        allrows += [(path.stem,) + r for r in res.rows]
        print("%-24s pass=%-3d fail=%d error=%d skip=%d" % (path.stem, counts["PASS"], counts["FAIL"], counts["ERROR"], counts["SKIP"]))
        for tid, st, detail in res.rows:
            if st in ("FAIL", "ERROR"):
                print("  %s %s\n    %s" % (st, tid, "\n    ".join(detail.strip().splitlines()[-6:])))
            if st == "SKIP":
                print("  SKIP %s: %s" % (tid, detail))
    n = sum(total.values())
    print("RESULT passed=%d failed=%d errors=%d skipped=%d total=%d seconds=%.1f" % (total["PASS"], total["FAIL"], total["ERROR"], total["SKIP"], n, time.time() - t0))
    if out_json:
        pathlib.Path(out_json).write_text(json.dumps({"summary": total, "rows": allrows}, indent=1), encoding="utf-8")
    return 0 if total["FAIL"] == 0 and total["ERROR"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
