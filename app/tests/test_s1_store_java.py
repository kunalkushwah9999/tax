"""T-STO-*: compile the Java in-memory store with the JDK's own compiler and run its plain-JDK test runner (one Python test per Java test id)."""
import importlib.util, pathlib, re, subprocess, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)

SRC = C.read_text(C.APP / "src/test/java/com/taxplatform/app/store/StoreTests.java")
IDS = re.findall(r'test\("(T-STO-\d+)"', SRC)
_CACHE = {}


def outcome():
    if "r" in _CACHE:
        return _CACHE["r"]
    cls, why = C.java_classes()
    if cls is None:
        _CACHE["r"] = {"skip": why} if why.startswith("SKIPPED_NO_JDK") else {"seen": {}, "rc": 3, "summary": None, "out": why, "err": ""}
        return _CACHE["r"]
    r = subprocess.run(["java", "-cp", cls, "com.taxplatform.app.store.StoreTests"], capture_output=True, text=True, timeout=240)
    seen = {m.group(1): (m.group(2), m.group(3).strip()) for m in re.finditer(r"^TEST (T-STO-\d+) (PASS|FAIL)(.*)$", r.stdout, re.M)}
    summary = re.search(r"^RESULT total=(\d+) failed=(\d+)$", r.stdout, re.M)
    _CACHE["r"] = {"seen": seen, "rc": r.returncode, "summary": summary.groups() if summary else None, "out": r.stdout[-800:], "err": r.stderr[-400:]}
    return _CACHE["r"]


class StoreJavaTests(unittest.TestCase):
    def test_T_STO_00_runner_is_complete_and_green(self):
        o = outcome()
        if "skip" in o:
            self.skipTest(o["skip"])
        self.assertEqual(len(IDS), len(set(IDS)), "duplicate Java test id")
        self.assertGreaterEqual(len(IDS), 50)
        self.assertEqual(set(IDS), set(o["seen"]), "a Java test did not report (compile/runtime problem?) " + o["out"] + o["err"])
        self.assertEqual((str(len(IDS)), "0"), o["summary"])
        self.assertEqual(0, o["rc"])


def _make(tid):
    def t(self):
        o = outcome()
        if "skip" in o:
            self.skipTest(o["skip"])
        self.assertIn(tid, o["seen"], "not reported by the Java runner")
        self.assertEqual("PASS", o["seen"][tid][0], o["seen"][tid][1])
    return t


for _tid in IDS:
    setattr(StoreJavaTests, "test_" + _tid.replace("-", "_"), _make(_tid))

if __name__ == "__main__":
    unittest.main()
