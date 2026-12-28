"""T-BEN-*: the ADR-013 stand-in pack (Python vs Java parity on hand-derived vectors), the worker protocol and the benchmark file."""
import importlib.util, json, pathlib, re, struct, subprocess, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)

BENCH = C.APP / "perf" / "engine_bench"
RP = C.load_module("ref_pack", BENCH / "ref_pack.py")
ROWS = [ln.rstrip("\n").split("\t") for ln in C.read_text(BENCH / "vectors.tsv").splitlines() if ln.strip() and not ln.startswith("#")]
RESULT_FILES = sorted((C.APP / "perf").glob("ENGINE_BENCH_*.json"))


class VectorTests(unittest.TestCase):
    pass


def _make(row):
    def t(self):
        doc = {"regime": row[1], "salary": row[2], "interest": row[3]}
        if row[4] == "ERR":
            with self.assertRaises(RP.PackError) as cm:
                RP.compute(doc)
            self.assertEqual(row[5], cm.exception.code)
        else:
            env = RP.compute(doc)
            r = env["results"]
            self.assertEqual(row[4:8], [r["taxable_income"], r["tax_before_cess"], r["cess"], r["total_tax"]])
            self.assertEqual("CALCULATED_UNAPPROVED", env["status"])
    return t


for _i, _row in enumerate(ROWS, start=1):
    setattr(VectorTests, "test_T_BEN_%02d_python_vector_%s" % (_i, _row[0]), _make(_row))


def frame(payload):
    return struct.pack(">I", len(payload)) + payload


def read_frame(stream):
    hdr = stream.read(4)
    if len(hdr) < 4:
        return None
    (n,) = struct.unpack(">I", hdr)
    return json.loads(stream.read(n).decode("utf-8"))


class ReferencePackTests(unittest.TestCase):
    def test_T_BEN_40_vector_file_has_hand_derived_coverage(self):
        valid = [r for r in ROWS if r[4] != "ERR"]
        errs = [r for r in ROWS if r[4] == "ERR"]
        self.assertGreaterEqual(len(valid), 12)
        self.assertGreaterEqual(len(errs), 8)
        self.assertEqual({"NEW", "OLD"}, {r[1] for r in valid})

    def test_T_BEN_41_hostile_inputs_never_crash(self):
        good = {"regime": "NEW", "salary": "100.00", "interest": "0.00"}
        cases = [({**good, "salary": "1.00\n"}, "BAD_MONEY"), ({**good, "salary": True}, "BAD_MONEY"), ({**good, "salary": None}, "BAD_MONEY"),
                 ({**good, "salary": 100}, "BAD_MONEY"), ({**good, "salary": "-0.00"}, "BAD_MONEY"), ({**good, "salary": "1e999"}, "BAD_MONEY"),
                 ({**good, "interest": "Infinity"}, "BAD_MONEY"), ({"regime": "NEW"}, "BAD_MONEY"), ({"salary": "1.00", "interest": "1.00"}, "BAD_REGIME"),
                 ([], "BAD_DOC"), ("x", "BAD_DOC"), (None, "BAD_DOC"), ({**good, "regime": "new"}, "BAD_REGIME")]
        for doc, code in cases:
            with self.assertRaises(RP.PackError, msg=repr(doc)) as cm:
                RP.compute(doc)
            self.assertEqual(code, cm.exception.code, repr(doc))
        for rep in (0, -1, 10001, True, 2.0, "5", None):  # not money: invalid type fixture
            with self.assertRaises(RP.PackError, msg=repr(rep)) as cm:
                RP.compute(good, rep)
            self.assertEqual("BAD_REPEAT", cm.exception.code)
        self.assertEqual(RP.compute(good, 1)["results"], RP.compute(good, 500)["results"])

    def test_T_BEN_42_money_values_stay_two_decimal_strings(self):
        env = RP.compute({"regime": "NEW", "salary": "820000.00", "interest": "0.00"})
        for k, v in env["results"].items():
            self.assertIsInstance(v, str, k)
            self.assertRegex(v, r"^(0|[1-9][0-9]*)\.[0-9]{2}$", k)
        self.assertEqual({"pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked"}, set(env))

    def test_T_BEN_43_java_port_matches_every_vector(self):
        cls, why = C.java_classes()
        if cls is None:
            self.assertTrue(why.startswith("SKIPPED_NO_JDK"), why)
            self.skipTest(why)
        r = subprocess.run(["java", "-cp", cls, "com.taxplatform.app.bench.EngineBench", "vectors", str(BENCH / "vectors.tsv")], capture_output=True, text=True, timeout=120)
        self.assertEqual(0, r.returncode, r.stdout[-500:])
        self.assertIn("VECRESULT ok=%d bad=0" % len(ROWS), r.stdout)

    def test_T_BEN_44_worker_survives_hostile_frames_and_stops_on_oversize(self):
        p = subprocess.Popen([sys.executable, "-I", str(BENCH / "worker.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            send = lambda b: (p.stdin.write(frame(b)), p.stdin.flush())
            send(json.dumps({"regime": "NEW", "salary": "420000.00", "interest": "0.00"}).encode())
            self.assertEqual("31200.00", read_frame(p.stdout)["results"]["total_tax"])
            for hostile, code in ((b"{not json", "ENGINE_ERROR"), (b"\xff\xfe\xfd", "ENGINE_ERROR"), (b"[]", "BAD_DOC"), (b"null", "BAD_DOC"), (b"123", "BAD_DOC"),
                                  (b'{"regime":"NEW","salary":"abc","interest":"0.00"}', "BAD_MONEY"),
                                  (b'{"regime":"NEW","salary":"1.00","interest":"0.00","repeat":99999}', "BAD_REPEAT"),
                                  (b'{"regime":"NEW","salary":"1.00","salary":"2.00","interest":"0.00"}', None)):
                send(hostile)
                out = read_frame(p.stdout)
                if code:
                    self.assertEqual(code, out["error"]["code"], hostile)
                else:
                    self.assertIn("results", out)
            send(json.dumps({"regime": "OLD", "salary": "700000.00", "interest": "0.00"}).encode())
            self.assertEqual("141440.00", read_frame(p.stdout)["results"]["total_tax"], "worker must still answer after hostile input")
            p.stdin.write(struct.pack(">I", 2_000_000))
            p.stdin.flush()
            p.stdin.close()
            self.assertEqual(0, p.wait(timeout=10), "oversize frame must end the worker cleanly (the supervisor restarts it)")
            self.assertNotIn(b"Traceback", p.stderr.read())
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            for stream in (p.stdin, p.stdout, p.stderr):
                try:
                    stream.close()
                except Exception:
                    pass

    def test_T_BEN_45_no_legal_constant_masquerades_as_law(self):
        self.assertIn("BENCH_ONLY_NOT_LAW", C.read_text(BENCH / "ref_pack.py"))
        self.assertIn("NOT law", C.read_text(C.APP / "src/main/java/com/taxplatform/app/bench/RefPack.java"))
        self.assertIn("NOT law", C.read_text(BENCH / "ref_pack.py").replace("NOT law", "NOT law"))


class BenchResultTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RESULT_FILES, "no ENGINE_BENCH_*.json: run app/perf/engine_bench/run_bench.py")
        self.doc = C.load_json_strict(RESULT_FILES[-1])

    def test_T_BEN_50_result_file_is_labelled_not_representative(self):
        d = self.doc
        self.assertIs(False, d["representative"])
        self.assertEqual("NOT_REPRESENTATIVE", d["label"])
        self.assertIn("NOT this machine", d["machine"]["target_vm"])
        self.assertIsInstance(d["machine"]["logical_cpus"], int)
        self.assertRegex(RESULT_FILES[-1].name, r"^ENGINE_BENCH_\d{4}-\d{2}-\d{2}\.json$")
        self.assertGreaterEqual(len(d["runs"]), 15)
        self.assertEqual(600000, d["pbkdf2_sample"]["iterations"])

    def test_T_BEN_51_runs_are_error_free_and_percentiles_ordered(self):
        for r in self.doc["runs"]:
            self.assertEqual(0, r["errors"], r)
            m = r["median_of_3"]
            self.assertLessEqual(m["p50_ms"], m["p95_ms"], r)
            self.assertLessEqual(m["p95_ms"], m["p99_ms"], r)
            self.assertEqual(30, r["threads"])
            self.assertEqual(3, len(r["raw_p95_ms"]))

    def test_T_BEN_52_littles_law_identity_holds_in_the_data(self):
        for r in self.doc["runs"]:
            if r["hosting"] in ("sidecar-fair", "inproc-gated") and r["weight"] != "light":
                m = r["median_of_3"]
                self.assertAlmostEqual(30.0, m["throughput_rps"] * m["mean_ms"] / 1000.0, delta=4.5, msg=str(r))  # not money: Little's Law throughput check

    def test_T_BEN_53_fair_admission_tightens_the_tail(self):
        def find(h, w, weight):
            return next(r for r in self.doc["runs"] if r["hosting"] == h and r["workers_or_permits"] == w and r["weight"] == weight)
        for weight in ("medium", "heavy"):
            for w in (1, 2):
                self.assertLess(find("sidecar-fair", w, weight)["median_of_3"]["p95_ms"], find("sidecar", w, weight)["median_of_3"]["p95_ms"], (weight, w))
        self.assertLess(find("inproc-gated", 1, "heavy")["median_of_3"]["p95_ms"], find("inproc", 0, "heavy")["median_of_3"]["p95_ms"])

    def test_T_BEN_55_docs_quote_the_numbers_of_the_result_file(self):
        fmt = lambda x: "%.3f" % x if x < 1 else "%.1f" % x
        run = lambda h, w, wt: next(r for r in self.doc["runs"] if r["hosting"] == h and r["workers_or_permits"] == w and r["weight"] == wt)["median_of_3"]
        adr = C.read_text(C.APP / "docs" / "ADR-013_engine-hosting.md")
        for h, w, wt in (("sidecar", 1, "medium"), ("sidecar-fair", 1, "medium"), ("sidecar", 1, "heavy"), ("sidecar-fair", 1, "heavy"), ("inproc", 0, "heavy"), ("inproc-gated", 1, "heavy")):
            self.assertIn(fmt(run(h, w, wt)["p95_ms"]), adr, (h, w, wt))
        self.assertIn(fmt(run("inproc", 0, "light")["p50_ms"]), adr)
        cap = C.read_text(C.APP / "docs" / "CAPACITY_MODEL.md")
        self.assertIn("%.1f" % self.doc["pbkdf2_sample"]["median_ms"], cap)

    def test_T_BEN_54_adr_quotes_the_file_it_decides_from(self):
        adr = C.read_text(C.APP / "docs" / "ADR-013_engine-hosting.md")
        self.assertIn(RESULT_FILES[-1].name, adr)
        for tok in ("NOT_REPRESENTATIVE", "(a)", "(b)", "(c)"):
            self.assertIn(tok, adr)


if __name__ == "__main__":
    unittest.main()
