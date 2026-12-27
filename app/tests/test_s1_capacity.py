"""T-CAP-*: the capacity model. Vectors are hand-derived (tests/vectors/capacity_vectors.json); invariants use app/config/params.json."""
import importlib.util, math, pathlib, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)
M = C.load_module("capacity_model", C.APP / "tools" / "capacity_model.py")
PARAMS = C.params()
A = PARAMS["capacity_assumptions"]
VEC = C.load_json_strict(C.TESTS / "vectors" / "capacity_vectors.json")["vectors"]
REPORT = M.report(PARAMS)


class CapacityVectorTests(unittest.TestCase):
    pass


def _make(v):
    def t(self):
        got = getattr(M, v["fn"])(*v["args"])
        self.assertAlmostEqual(v["expect"], got, delta=v["tol"] if v["tol"] else 0, msg=v["derivation"])
    return t


for _i, _v in enumerate(VEC, start=1):
    setattr(CapacityVectorTests, "test_T_CAP_%02d_%s" % (_i, _v["fn"]), _make(_v))


class CapacityInvariantTests(unittest.TestCase):
    def test_T_CAP_40_at_least_twelve_vectors_and_all_functions_covered(self):
        self.assertGreaterEqual(len(VEC), 12)
        fns = {v["fn"] for v in VEC}
        for f in ("little_residence_ms", "max_service_ms", "session_rps", "db_size_gib", "retained_db_gib", "memory_headroom_gib", "pbkdf2_cost_ms",
                  "login_capacity_per_s", "pool_size", "queue_wait_ms"):
            self.assertIn(f, fns)

    def test_T_CAP_41_memory_budget_keeps_headroom(self):
        total = REPORT["memory_total_gib"]
        self.assertAlmostEqual(8.8, total, places=9)  # not money: GiB memory model
        self.assertLessEqual(total, A["vm_ram_gib"] * (1 - A["memory_headroom_min_fraction"]))
        self.assertAlmostEqual(3.2, REPORT["memory_headroom_gib"], places=9)  # not money: GiB memory model

    def test_T_CAP_42_cpu_slots_are_reserved_not_oversubscribed(self):
        pol = lambda i: M.policy(PARAMS, i)
        self.assertLess(pol("auth.hash_concurrency"), A["vm_ocpu"], "leave a core for compute while hashing")
        self.assertEqual(A["vm_ocpu"], pol("compute.max_concurrency"))
        self.assertEqual(A["vm_ocpu"], pol("engine.workers"))
        self.assertLessEqual(pol("db.pool_size"), pol("db.max_connections") - 10)

    def test_T_CAP_43_closed_loop_design_point_meets_the_target_with_tail(self):
        self.assertLessEqual(REPORT["closed_loop_p95_ms"], A["target_p95_compute_ms"])
        self.assertGreaterEqual(REPORT["max_service_ms"], A["design_service_ms"])
        self.assertAlmostEqual(150.0, REPORT["closed_loop_residence_ms"], places=9)  # not money: latency ms model

    def test_T_CAP_44_bounded_queue_cannot_break_the_target_by_itself(self):
        self.assertLessEqual(REPORT["queue_worst_wait_ms"], A["target_p95_compute_ms"])
        self.assertLessEqual(REPORT["queue_worst_wait_ms"], M.policy(PARAMS, "compute.queue_wait_ms"))

    def test_T_CAP_45_connection_pool_is_enough_for_the_peak(self):
        self.assertLessEqual(REPORT["db_pool_needed"], M.policy(PARAMS, "db.pool_size"))

    def test_T_CAP_46_database_fits_the_data_volume_for_both_retention_values(self):
        limit = A["data_volume_gib"] * A["data_volume_max_fill"]
        self.assertLessEqual(REPORT["db_retained_default_gib"], limit)
        self.assertLessEqual(REPORT["db_retained_alt_gib"], limit, "the alternative retention value must also fit (OPEN_QUESTIONS Q1)")
        self.assertAlmostEqual(8.0 * REPORT["db_half_active_gib"], REPORT["db_retained_default_gib"], places=9)  # not money: GiB memory model

    def test_T_CAP_47_password_hash_cost_and_login_headroom(self):
        self.assertLessEqual(REPORT["pbkdf2_cost_ms_assumed"], A["pbkdf2_max_cost_ms"])
        self.assertGreaterEqual(REPORT["login_capacity_per_s"], 10 * REPORT["login_peak_arrival_per_s"], "login slot must absorb the expected peak 10 times over")
        self.assertEqual("PBKDF2WithHmacSHA256", M.policy(PARAMS, "auth.pbkdf2.algorithm"))
        self.assertGreaterEqual(M.policy(PARAMS, "auth.pbkdf2.iterations"), 600000)

    def test_T_CAP_48_hostile_inputs_raise_value_error(self):
        bad = [0, -1, float("nan"), float("inf"), True, "10", None]  # not money: invalid capacity inputs
        for b in bad:
            with self.assertRaises(ValueError, msg=repr(b)):
                M.little_residence_ms(b, 10, 2)
            with self.assertRaises(ValueError, msg=repr(b)):
                M.little_residence_ms(30, b, 2)
            with self.assertRaises(ValueError, msg=repr(b)):
                M.little_residence_ms(30, 10, b)
        with self.assertRaises(ValueError):
            M.db_size_gib(-1, 107, 1.5)  # not money: index factor
        with self.assertRaises(ValueError):
            M.session_rps(30, -1, 0)
        with self.assertRaises(ValueError):
            M.max_service_ms(300, 30, 2, 0)

    def test_T_CAP_49_monotone_in_the_obvious_directions(self):
        prev = 0
        for n in range(1, 200):
            r = M.little_residence_ms(n, 7.5, 2)  # not money: latency ms
            self.assertGreaterEqual(r, prev)
            prev = r
        self.assertGreater(M.db_size_gib(200000, 107, 1.5), M.db_size_gib(100000, 107, 1.5))  # not money: index factor
        self.assertGreater(M.max_service_ms(300, 30, 4, 1.0), M.max_service_ms(300, 30, 2, 1.0))  # not money: tail factor

    def test_T_CAP_50_document_quotes_the_model_numbers(self):
        text = C.read_text(C.APP / "docs" / "CAPACITY_MODEL.md")
        for tok in REPORT["doc_tokens"]:
            self.assertIn(tok, text, "CAPACITY_MODEL.md must quote %r (run tools/capacity_model.py)" % tok)

    def test_T_CAP_51_assumptions_are_labelled_not_measured(self):
        self.assertEqual("ASSUMPTION_NOT_MEASURED", A["kind"])
        text = C.read_text(C.APP / "docs" / "CAPACITY_MODEL.md")
        for tok in ("NOT_MEASURED", "NOT_REPRESENTATIVE", "TARGET"):
            self.assertIn(tok, text)


if __name__ == "__main__":
    unittest.main()
