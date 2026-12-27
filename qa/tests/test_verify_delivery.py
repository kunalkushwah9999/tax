"""L1 vectors + L8 security + CLI tests for qa/verify_delivery.py (standard library only)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
QA = HERE.parent
sys.path.insert(0, str(QA))
sys.path.insert(0, str(HERE))

import fixtures  # noqa: E402
import verify_delivery as vd  # noqa: E402
from vd_core import CODES  # noqa: E402

VECTORS = json.loads((HERE / "vectors.json").read_text(encoding="utf-8"))
FAKE_ENV = {"QA_FAKE_CI_SECRET": "should-not-leak", "GITHUB_TOKEN": "should-not-leak"}


def options(**kw):
    base = dict(execute=False, mutations=False, timeout=120, base=None, namespaces=fixtures.NAMESPACES)
    base.update(kw)
    return vd.Options(**base)


def active(report):
    return {f["code"] for f in report["findings"] if not f.get("waived")}


def run_zip(ops, **kw):
    with tempfile.TemporaryDirectory() as tmp:
        target = fixtures.build_zip(ops, Path(tmp) / fixtures.ZIP_NAME)
        with mock.patch.dict(os.environ, FAKE_ENV):
            return vd.verify_zip(target, options(**kw))


def make_zip_test(case):
    def test(self):
        report = run_zip(case["ops"], execute=case.get("exec", False), mutations=case.get("mutations", False),
                         timeout=case.get("timeout", 120), waivers=case.get("waivers", []))
        codes = active(report)
        self.assertEqual(report["verdict"], case["verdict"], f"{case['id']} {case['title']}: {sorted(codes)}")
        for code in case["codes"]:
            self.assertIn(code, codes, f"{case['id']} expected {code}")
        for code in case.get("absent", []):
            self.assertNotIn(code, codes, f"{case['id']} must not report {code}")
    return test


def make_repo_test(case):
    def test(self):
        with tempfile.TemporaryDirectory() as tmp:
            seal = fixtures.build_repo(case["ops"], Path(tmp) / "repo")
            executes = case.get("exec", False)
            with mock.patch.dict(os.environ, FAKE_ENV):
                report = vd.verify_repo(Path(tmp) / "repo", options(execute=executes, static_only=not executes,
                                                                   mutations=executes, seal=seal))
        codes = active(report)
        self.assertEqual(report["verdict"], case["verdict"], f"{case['id']} {case['title']}: {sorted(codes)}")
        for code in case["codes"]:
            self.assertIn(code, codes, f"{case['id']} expected {code}")
    return test


class ZipVectors(unittest.TestCase):
    pass


class RepoVectors(unittest.TestCase):
    pass


for _case in VECTORS["zip"]:
    setattr(ZipVectors, f"test_{_case['id']}", make_zip_test(_case))
for _case in VECTORS["repo"]:
    setattr(RepoVectors, f"test_{_case['id']}", make_repo_test(_case))


class VectorFile(unittest.TestCase):
    def test_at_least_twelve_vectors_and_unique_ids(self):
        ids = [c["id"] for c in VECTORS["zip"] + VECTORS["repo"]]
        self.assertGreaterEqual(len(VECTORS["zip"]), 12)
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_expected_code_exists_in_the_catalogue(self):
        for case in VECTORS["zip"] + VECTORS["repo"]:
            for code in case["codes"] + case.get("absent", []):
                self.assertIn(code, CODES, case["id"])

    def test_every_catalogue_code_has_four_fields_and_a_known_severity(self):
        for code, row in CODES.items():
            self.assertEqual(len(row), 4, code)
            self.assertIn(row[0], ("S1", "S2", "S3", "S4"), code)
            self.assertIsInstance(row[1], bool, code)


class Security(unittest.TestCase):
    def test_unsafe_archive_never_executes_delivered_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "marker.txt"
            code = ("import pathlib, unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                    f"        pathlib.Path({str(marker)!r}).write_text('ran')\n")
            report = run_zip([["set", "rulepacks/DEMO_FY2526/test_marker.py", code], ["raw", "../evil.txt"]], execute=True)
            self.assertFalse(marker.exists(), "delivered code ran from an unsafe archive")
            self.assertIn("EXEC_BLOCKED", active(report))
            self.assertEqual(report["verdict"], "REJECT")

    def test_timeout_kills_the_whole_process_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "late.txt"
            child = f"import pathlib,time; time.sleep(4); pathlib.Path({str(marker)!r}).write_text('x')"
            code = ("import subprocess, sys, time, unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                    f"        subprocess.Popen([sys.executable, '-c', {child!r}])\n        time.sleep(60)\n")
            report = run_zip([["set", "rulepacks/DEMO_FY2526/test_tree.py", code]], execute=True, timeout=2)
            self.assertIn("TESTS_TIMEOUT", active(report))
            time.sleep(5)
            self.assertFalse(marker.exists(), "a grandchild process survived the timeout")

    def test_reports_never_contain_the_secrets_they_found(self):
        ops = [["secret", kind] for kind in ("aws", "github", "pan", "aadhaar_valid", "email", "phone")]
        report = run_zip(ops)
        text = json.dumps(report)
        for kind in ("aws", "github", "pan", "aadhaar_valid", "email", "phone"):
            raw = fixtures.secret_text(kind).split(" ", 1)[1].strip()
            self.assertNotIn(raw, text, kind)
        self.assertNotIn("someone@", text)

    def test_secrets_printed_by_failing_tests_are_redacted_from_the_tail(self):
        code = ("import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                "        token = 'gh' + 'p_' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8'\n        self.fail(token)\n")
        report = run_zip([["set", "rulepacks/DEMO_FY2526/test_leak.py", code]], execute=True)
        tails = " ".join(row.get("tail", "") for row in report["runs"])
        self.assertIn("TESTS_FAILED", active(report))
        self.assertNotIn("A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8", tails)

    def test_a_delivered_test_that_writes_into_the_pack_is_reported(self):
        code = ("import pathlib, unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                "        pathlib.Path(__file__).with_name('side_effect.txt').write_text('x')\n")
        report = run_zip([["set", "rulepacks/DEMO_FY2526/test_side.py", code]], execute=True)
        self.assertIn("TESTS_MODIFIED_FILES", active(report))

    def test_base_repo_is_overlaid_and_taxdesk_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base"
            (base / "taxdesk").mkdir(parents=True)
            (base / "taxdesk" / "app.txt").write_text("original", encoding="utf-8")
            probe = ("import pathlib, unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                     "        root = pathlib.Path(__file__).resolve().parents[2]\n"
                     "        self.assertEqual((root / 'taxdesk' / 'app.txt').read_text(), 'original')\n")
            target = fixtures.build_zip([["set", "rulepacks/DEMO_FY2526/test_probe.py", probe],
                                         ["set", "taxdesk/app.txt", "hacked"]], Path(tmp) / fixtures.ZIP_NAME)
            report = vd.verify_zip(target, options(execute=True, base=base))
            self.assertIn("NS_TAXDESK", active(report))
            self.assertNotIn("TESTS_FAILED", active(report), "taxdesk was overlaid in the work copy")


class Config(unittest.TestCase):
    def test_real_namespaces_cover_all_nine_developers(self):
        namespaces, waivers = vd.load_config(QA / "namespaces.json", QA / "waivers.json")
        self.assertEqual(sorted(namespaces["developers"]), [f"DEV-{n:02d}" for n in range(1, 12)])
        self.assertEqual(namespaces["developers"]["DEV-09"], ["qa/", ".github/workflows/", "contrib/DEV-09/"])
        for dev, entries in namespaces["developers"].items():
            self.assertIn(f"contrib/{dev}/", entries)

    def test_every_shipped_waiver_is_valid_and_narrow(self):
        import datetime
        from vd_core import waiver_problem
        _, waivers = vd.load_config(QA / "namespaces.json", QA / "waivers.json")
        for waiver in waivers:
            self.assertEqual(waiver_problem(waiver, datetime.date.today()), "", waiver)
            self.assertIn("line_contains", waiver)

    def test_broken_config_is_a_tool_error_not_a_silent_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "ns.json"
            bad.write_text("{not json", encoding="utf-8")
            with self.assertRaises(vd.ToolError):
                vd.load_config(bad, Path(tmp) / "none.json")
            bad.write_text(json.dumps({"developers": {"DEV-01": "rulepacks/"}}), encoding="utf-8")
            with self.assertRaises(vd.ToolError):
                vd.load_config(bad, Path(tmp) / "none.json")


class CommandLine(unittest.TestCase):
    def call(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = vd.main(args)
        return code, out.getvalue(), err.getvalue()

    def make_ns(self, tmp):
        path = Path(tmp) / "ns.json"
        path.write_text(json.dumps(fixtures.NAMESPACES), encoding="utf-8")
        return str(path), str(Path(tmp) / "no_waivers.json")

    def test_exit_codes_and_five_line_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            good = fixtures.build_zip([], Path(tmp) / fixtures.ZIP_NAME)
            report_path = Path(tmp) / "r.json"
            code, out, _ = self.call([str(good), "--no-base", "--namespaces", ns, "--waivers", wv, "--json", str(report_path)])
            self.assertEqual(code, 0, out)
            self.assertIn("VERDICT: ACCEPT -", out)
            summary = [line for line in out.splitlines() if not line.startswith("machine report")]
            self.assertEqual(len(summary), 5)
            self.assertEqual(json.loads(report_path.read_text())["verdict"], "ACCEPT")
            code, out, _ = self.call([str(good), "--no-base", "--no-exec", "--namespaces", ns, "--waivers", wv, "--json", str(report_path)])
            self.assertEqual(code, 1)
            code, out, _ = self.call([str(good), "--no-base", "--no-exec", "--fail-on", "reject", "--namespaces", ns,
                                      "--waivers", wv, "--json", str(report_path)])
            self.assertEqual(code, 0)
            bad = fixtures.build_zip([["raw", "../evil.txt"]], Path(tmp) / "DEV-02_DEMO_FY2526_M1_r2.zip")
            code, out, _ = self.call([str(bad), "--no-base", "--no-exec", "--namespaces", ns, "--waivers", wv, "--json", str(report_path)])
            self.assertEqual(code, 2)
            self.assertIn("VERDICT: REJECT", out)

    def test_tool_errors_exit_3_with_a_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            code, _, err = self.call([str(Path(tmp) / "missing.zip"), "--namespaces", ns, "--waivers", wv])
            self.assertEqual(code, 3)
            self.assertIn("TOOL ERROR", err)
            code, _, err = self.call([str(tmp), "--dev", "DEV-12", "--namespaces", ns, "--waivers", wv])
            self.assertEqual(code, 3)

    def test_defect_notes_are_paste_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            bad = fixtures.build_zip([["secret", "aws"], ["raw", "../evil.txt"]], Path(tmp) / fixtures.ZIP_NAME)
            notes = Path(tmp) / "notes.md"
            self.call([str(bad), "--no-base", "--no-exec", "--namespaces", ns, "--waivers", wv, "--notes", str(notes),
                       "--json", str(Path(tmp) / "r.json")])
            text = notes.read_text(encoding="utf-8")
            self.assertIn("FOR DEV-02: DEF-001 [S1]", text)
            self.assertIn("Founder re-check: python3 qa/verify_delivery.py", text)
            self.assertIn("Check yourself:", text)
            self.assertIn("Expected:", text)
            self.assertIn("Fix:", text)
            self.assertNotIn(fixtures.secret_text("aws").split(" = ")[1].strip(), text)

    def test_a_bug_inside_the_tool_exits_3_never_like_a_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            good = fixtures.build_zip([], Path(tmp) / fixtures.ZIP_NAME)
            with mock.patch.object(vd, "verify_zip", side_effect=RuntimeError("boom")):
                code, out, err = self.call([str(good), "--no-base", "--namespaces", ns, "--waivers", wv])
            self.assertEqual(code, 3)
            self.assertIn("TOOL ERROR (bug", err)
            self.assertNotIn("VERDICT", out)

    def test_old_python_is_a_tool_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            with mock.patch.object(sys, "version_info", (3, 9, 0)):
                code, _, err = self.call([str(tmp), "--namespaces", ns, "--waivers", wv])
            self.assertEqual(code, 3)
            self.assertIn("3.10", err)

    def test_json_to_stdout_is_pure_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            good = fixtures.build_zip([], Path(tmp) / fixtures.ZIP_NAME)
            code, out, err = self.call([str(good), "--no-base", "--no-exec", "--namespaces", ns, "--waivers", wv, "--json", "-"])
            self.assertEqual(json.loads(out)["verdict"], "ACCEPT_WITH_FIXES")
            self.assertIn("VERDICT:", err)

    def test_executing_prints_a_no_sandbox_note_and_no_exec_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            good = fixtures.build_zip([], Path(tmp) / fixtures.ZIP_NAME)
            _, _, err = self.call([str(good), "--no-base", "--namespaces", ns, "--waivers", wv, "--json", str(Path(tmp) / "r.json")])
            self.assertIn("without a sandbox", err)
            _, _, err = self.call([str(good), "--no-base", "--no-exec", "--namespaces", ns, "--waivers", wv, "--json", str(Path(tmp) / "r.json")])
            self.assertNotIn("without a sandbox", err)

    def test_dev_option_overrides_a_zip_name_without_developer(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns, wv = self.make_ns(tmp)
            odd = fixtures.build_zip([], Path(tmp) / "delivery.zip")
            code, out, _ = self.call([str(odd), "--no-base", "--no-exec", "--namespaces", ns, "--waivers", wv,
                                      "--json", str(Path(tmp) / "r.json")])
            self.assertEqual(code, 2)
            report = json.loads((Path(tmp) / "r.json").read_text())
            self.assertIn("DEV_UNKNOWN", {f["code"] for f in report["findings"]})
            code, out, _ = self.call([str(odd), "--dev", "DEV-02", "--no-base", "--no-exec", "--namespaces", ns,
                                      "--waivers", wv, "--json", str(Path(tmp) / "r.json")])
            report = json.loads((Path(tmp) / "r.json").read_text())
            self.assertNotIn("DEV_UNKNOWN", {f["code"] for f in report["findings"]})


if __name__ == "__main__":
    unittest.main()
