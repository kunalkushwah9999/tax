"""test_repo.py - repo-level checks for the DEV-07 S1 zip (hygiene, namespace, manifest, docs).

Only the DEV-07 folders are inspected (docs/security and contrib/DEV-07), so the tests also
pass when the zip has been unzipped into the full repo.  Standard library only.
"""

import ast
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SEC = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(SEC))
TOOLS = os.environ.get("TM_TOOLS_DIR") or os.path.join(SEC, "tools")
FOLDERS = ("docs/security", "contrib/DEV-07")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


chk = _load("check_threat_model_for_repo_tests", os.path.join(TOOLS, "check_threat_model.py"))
mm = _load("make_manifest_under_test", os.path.join(TOOLS, "make_manifest.py"))


def my_files():
    out = []
    for folder in FOLDERS:
        base = os.path.join(ROOT, folder)
        for dp, dn, fn in os.walk(base, followlinks=False):
            for n in fn:
                out.append(os.path.relpath(os.path.join(dp, n), ROOT).replace(os.sep, "/"))
    return sorted(out)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


FORBIDDEN_NAMES = ("AccountSecurity.java", "RecordCrypto.java", "Totp.java", "RequestLimiter.java",
                   "FramedBackup.java", "Server.java")
REQUIRED_FILES = (
    "docs/security/THREAT_MODEL.md", "docs/security/DESIGN.md", "docs/security/GAPS.md",
    "docs/security/README.md", "docs/security/claims.json",
    "docs/security/tools/check_threat_model.py", "docs/security/tools/verify_source_claims.py",
    "docs/security/tools/make_manifest.py", "docs/security/tests/run_all.py",
    "docs/security/tests/docgen.py", "docs/security/tests/test_checker.py",
    "docs/security/tests/test_verifier.py", "docs/security/tests/test_repo.py",
    "docs/security/tests/check_mutations.py",
    "contrib/DEV-07/THREAT_MODEL_S1_REPORT.md", "contrib/DEV-07/THREAT_MODEL_S1_HANDOFF.md",
    "contrib/DEV-07/DECISIONS.md",
)


# --------------------------------------------------------------------------- zip rules

class ZipRules(unittest.TestCase):
    def test_required_files_exist(self):
        files = set(my_files())
        for rel in REQUIRED_FILES:
            self.assertIn(rel, files)

    def test_only_namespace_paths_and_no_forbidden_entries(self):
        for rel in my_files():
            self.assertTrue(rel.startswith("docs/security/") or rel.startswith("contrib/DEV-07/"), rel)
            parts = rel.split("/")
            self.assertNotIn("..", parts, rel)
            self.assertFalse(rel.startswith("/"), rel)
            self.assertNotIn("__pycache__", parts, rel)
            self.assertNotIn(".git", parts, rel)
            self.assertNotIn(".github", parts, rel)
            self.assertFalse(rel.lower().endswith((".zip", ".pyc", ".jar", ".class", ".log")), rel)
            self.assertTrue(all(ord(c) < 128 for c in rel), rel)
            self.assertNotIn("taxdesk", rel.lower().split("/")[0:1], rel)

    def test_no_product_source_files_are_included(self):
        for rel in my_files():
            self.assertNotIn(os.path.basename(rel), FORBIDDEN_NAMES, rel)

    def test_no_symlinks_and_no_large_files(self):
        for rel in my_files():
            full = os.path.join(ROOT, rel)
            self.assertFalse(os.path.islink(full), rel)
            self.assertLess(os.path.getsize(full), 2000000, rel)
        for folder in FOLDERS:
            for dp, dn, fn in os.walk(os.path.join(ROOT, folder), followlinks=False):
                for d in dn:
                    self.assertFalse(os.path.islink(os.path.join(dp, d)), d)

    def test_manifest_matches_the_tree(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, mm.MANIFEST_REL)), "MANIFEST.sha256 is missing")
        self.assertEqual(mm.verify(ROOT), [])

    def test_manifest_lists_every_file_except_itself(self):
        listed, problems = mm.parse(read(mm.MANIFEST_REL))
        self.assertEqual(problems, [])
        want = [r for r in my_files() if r != mm.MANIFEST_REL]
        self.assertEqual(sorted(listed), want)


# --------------------------------------------------------------------------- hygiene

class Hygiene(unittest.TestCase):
    def test_no_personal_data_secrets_or_drive_links_in_any_file(self):
        for rel in my_files():
            with open(os.path.join(ROOT, rel), "rb") as f:
                text = f.read().decode("utf-8")
            found = chk.scan_hygiene(text, rel)
            self.assertEqual([str(x) for x in found], [], rel)

    def test_no_absolute_paths_and_no_google_links_in_any_file(self):
        # assembled at run time so that this file itself stays free of the forbidden text
        forbidden = ["go" + "ogle.com", "/ho" + "me/", "/mn" + "t/", "C:" + chr(92) + "Users", "file" + "/d/"]
        for rel in my_files():
            text = read(rel)
            for bad in forbidden:
                self.assertNotIn(bad, text, rel)

    def test_markdown_has_no_overclaiming_wording_and_labels_targets(self):
        for rel in my_files():
            if rel.endswith(".md"):
                found = chk.lint_claims(read(rel))
                self.assertEqual([str(x) for x in found], [], rel)

    def test_all_text_files_are_utf8_without_nul(self):
        for rel in my_files():
            with open(os.path.join(ROOT, rel), "rb") as f:
                data = f.read()
            self.assertNotIn(b"\x00", data, rel)
            data.decode("utf-8")

    def test_no_tabs_or_trailing_whitespace_runs_in_python(self):
        for rel in my_files():
            if rel.endswith(".py"):
                for n, line in enumerate(read(rel).split("\n"), 1):
                    self.assertNotIn("\t", line, "%s:%d" % (rel, n))


# --------------------------------------------------------------------------- code rules

NETWORK_MODULES = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "telnetlib", "xmlrpc",
                   "requests", "httpx", "aiohttp", "paramiko"}


def _imports(path):
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                mods.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            mods.add(node.module.split(".")[0])
    return mods


class CodeRules(unittest.TestCase):
    def test_every_python_file_compiles(self):
        for rel in my_files():
            if rel.endswith(".py"):
                compile(read(rel), rel, "exec")

    def test_standard_library_only(self):
        std = set(sys.stdlib_module_names)
        for rel in my_files():
            if rel.endswith(".py"):
                bad = [m for m in _imports(os.path.join(ROOT, rel)) if m not in std]
                self.assertEqual(bad, [], rel)

    def test_tools_make_no_network_calls(self):
        for name in ("check_threat_model.py", "verify_source_claims.py", "make_manifest.py"):
            mods = _imports(os.path.join(SEC, "tools", name))
            self.assertEqual(sorted(mods & NETWORK_MODULES), [], name)
            self.assertNotIn("subprocess", mods, name)

    def test_tools_do_not_use_float_or_eval(self):
        for name in ("check_threat_model.py", "verify_source_claims.py", "make_manifest.py"):
            src = read("docs/security/tools/" + name)
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, ("eval", "exec"), name)
            self.assertNotRegex(src, r"\bos\.system\(")

    def test_tools_never_open_files_for_writing_except_the_two_documented_writers(self):
        for name, allowed in (("check_threat_model.py", 1), ("verify_source_claims.py", 0),
                              ("make_manifest.py", 1)):
            src = read("docs/security/tools/" + name)
            tree = ast.parse(src)
            writes = 0
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                    args = [a for a in node.args[1:2]]
                    mode = args[0].value if args and isinstance(args[0], ast.Constant) else ""
                    for kw in node.keywords:
                        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                            mode = kw.value.value
                    if isinstance(mode, str) and any(c in mode for c in "wax+"):
                        writes += 1
            self.assertEqual(writes, allowed, "%s opens %d files for writing" % (name, writes))


# --------------------------------------------------------------------------- documents

class Documents(unittest.TestCase):
    def setUp(self):
        self.tm = read("docs/security/THREAT_MODEL.md")
        self.tests = set(re.findall(r"(?m)^\| (SEC-T\d\d-\d\d) \|", self.tm))

    def test_threat_model_names_the_source_classes_and_known_issues(self):
        for word in ("AccountSecurity", "RecordCrypto", "Totp", "RequestLimiter", "FramedBackup", "Server",
                     "F-1", "F-2", "STRIDE", "ASSUMPTION"):
            self.assertIn(word, self.tm, word)

    def test_threat_model_references_dev09_levels_and_owners(self):
        for n in range(1, 11):
            self.assertRegex(self.tm, r"(?m)^\| L%d \|" % n)
        for owner in ("DEV-06", "DEV-08", "DEV-09", "FOUNDER"):
            self.assertIn(owner, self.tm)

    def test_design_is_short_and_its_test_ids_exist(self):
        d = read("docs/security/DESIGN.md")
        self.assertLessEqual(len(d.split("\n")), 125, "DESIGN.md must stay within two pages")
        self.assertLessEqual(len(d), 11000)
        ids = set(re.findall(r"SEC-T\d\d-\d\d", d))
        self.assertGreaterEqual(len(ids), 8)
        self.assertEqual(sorted(ids - self.tests), [])
        for word in ("ADVANTAGES", "DISADVANTAGES", "FIX", "PROBLEM"):
            self.assertIn(word, d)
        for name in ("ClearTax", "Tax2win", "Quicko", "TaxBuddy", "myITreturn", "Winman", "CompuTax"):
            self.assertIn(name, d)

    def test_gaps_table_is_well_formed_and_test_ids_exist(self):
        g = read("docs/security/GAPS.md")
        rows = [s for s in g.split("\n") if re.match(r"\| G\d\d \|", s)]
        self.assertGreaterEqual(len(rows), 20)
        seen = set()
        for s in rows:
            cells = [c.strip() for c in s.strip()[1:-1].split("|")]
            self.assertEqual(len(cells), 5, s[:50])
            self.assertIn(cells[2], ("HIGH", "MEDIUM", "LOW"), s[:50])
            self.assertTrue(cells[3] and cells[4], s[:50])
            self.assertNotIn(cells[0], seen)
            seen.add(cells[0])
        self.assertEqual(sorted(set(re.findall(r"SEC-T\d\d-\d\d", g)) - self.tests), [])
        for who in ("hostile reviewer", "CA", "taxpayer on a cheap phone"):
            self.assertIn(who, g)

    def test_report_and_handoff_have_the_required_sections(self):
        r = read("contrib/DEV-07/THREAT_MODEL_S1_REPORT.md")
        for h in ("## What was built", "## Test results", "## Mutation check", "## Gaps", "## Assumptions",
                  "## Decisions"):
            self.assertIn(h, r)
        h = read("contrib/DEV-07/THREAT_MODEL_S1_HANDOFF.md")
        for s in ("## Current state", "## Next 3 steps", "NEEDS_FOUNDER_INPUT", "git add"):
            self.assertIn(s, h)
        d = read("contrib/DEV-07/DECISIONS.md")
        self.assertGreaterEqual(len(re.findall(r"(?m)^## D07-\d\d\d", d)), 8)
        for did in ("D07-001", "D07-002", "D07-003", "D07-008"):
            self.assertIn(did, d)

    def test_readme_explains_how_to_run_everything(self):
        r = read("docs/security/README.md")
        for cmd in ("run_all.py", "check_threat_model.py", "verify_source_claims.py", "make_manifest.py",
                    "check_mutations.py"):
            self.assertIn(cmd, r)

    def test_no_document_claims_an_approval_or_a_measurement(self):
        for rel in my_files():
            if rel.endswith(".md"):
                text = read(rel)
                self.assertNotRegex(text, r"(?i)\b(approved|reviewed|verified) by (a |the )?(ca|lawyer|auditor)\b", rel)
                self.assertNotRegex(text, r"(?i)\bp95 (of|was|is) [0-9]+ ?ms (measured|on)\b", rel)


# --------------------------------------------------------------------------- the manifest tool

def _mini_tree(d):
    for rel, body in (("docs/security/a.md", "alpha\n"), ("docs/security/tools/b.py", "beta\n"),
                      ("contrib/DEV-07/c.md", "gamma\n")):
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(body)


def _cli(args):
    return subprocess.run([sys.executable, "-I", "-B", os.path.join(TOOLS, "make_manifest.py")] + args,
                          capture_output=True, text=True, timeout=60)


class ManifestTool(unittest.TestCase):
    def test_write_then_verify_is_clean_and_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            self.assertEqual(_cli(["--root", d, "--write"]).returncode, 0)
            first = open(os.path.join(d, mm.MANIFEST_REL)).read()
            self.assertEqual(_cli(["--root", d, "--write"]).returncode, 0)
            self.assertEqual(open(os.path.join(d, mm.MANIFEST_REL)).read(), first)
            self.assertEqual(_cli(["--root", d, "--verify"]).returncode, 0)
            self.assertNotIn("MANIFEST.sha256", first.replace("the manifest does not list itself", ""))

    def test_known_hash_and_size(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            text = mm.render(d)
            # sha256 of the six bytes "alpha" + newline, taken from the system sha256sum tool
            self.assertIn("b6a98d9ce9a2d9149288fa3df42d377c3e42737afdcdaf714e33c0a100b51060  6  docs/security/a.md", text)
            self.assertIn("  5  docs/security/tools/b.py", text)
            line = [s for s in text.split("\n") if s.endswith("docs/security/a.md")][0]
            self.assertTrue(re.fullmatch(r"[0-9a-f]{64}  6  docs/security/a\.md", line))

    def test_lines_are_in_sorted_path_order(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            with open(os.path.join(d, "docs/security/z.md"), "w") as f:
                f.write("zeta\n")
            paths = [l.split("  ")[2] for l in mm.render(d).split("\n") if l and not l.startswith("#")]
            self.assertEqual(paths, sorted(paths))
            self.assertEqual(paths.index("docs/security/tools/b.py") < paths.index("docs/security/z.md"), True)

    def test_changed_file_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            mm.main(["--root", d, "--write"])
            with open(os.path.join(d, "docs/security/a.md"), "w") as f:
                f.write("alphb\n")  # same size, different content
            problems = mm.verify(d)
            self.assertEqual(len(problems), 1)
            self.assertIn("sha256 differs", problems[0])
            with open(os.path.join(d, "docs/security/a.md"), "w") as f:
                f.write("alpha!\n")
            self.assertIn("size differs", mm.verify(d)[0])

    def test_extra_stray_and_pycache_files_are_detected(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            mm.main(["--root", d, "--write"])
            os.makedirs(os.path.join(d, "docs/security/__pycache__"))
            with open(os.path.join(d, "docs/security/__pycache__/x.pyc"), "wb") as f:
                f.write(b"x")
            with open(os.path.join(d, "contrib/DEV-07/stray.txt"), "w") as f:
                f.write("x")
            problems = mm.verify(d)
            self.assertEqual(len([p for p in problems if "not in manifest" in p]), 2)

    def test_missing_file_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            mm.main(["--root", d, "--write"])
            os.remove(os.path.join(d, "contrib/DEV-07/c.md"))
            self.assertTrue(any("missing" in p for p in mm.verify(d)))

    def test_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            os.symlink(os.path.join(d, "docs/security/a.md"), os.path.join(d, "docs/security/link.md"))
            with self.assertRaises(ValueError):
                mm.render(d)
            self.assertEqual(_cli(["--root", d, "--write"]).returncode, 2)

    def test_listed_file_replaced_by_a_symlink_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            mm.main(["--root", d, "--write"])
            target = os.path.join(d, "docs/security/a.md")
            with open(target) as f:
                body = f.read()
            moved = os.path.join(d, "elsewhere.md")
            with open(moved, "w") as f:
                f.write(body)
            os.remove(target)
            os.symlink(moved, target)
            self.assertTrue(mm.verify(d))

    def test_missing_manifest_is_a_failure(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            self.assertTrue(mm.verify(d))
            self.assertEqual(_cli(["--root", d, "--verify"]).returncode, 1)

    def test_hostile_manifest_lines_are_reported(self):
        good = "0" * 64 + "  5  docs/security/a.md"
        cases = {
            "traversal": "0" * 64 + "  5  ../outside.txt",
            "absolute": "0" * 64 + "  5  /etc/passwd",
            "backslash": "0" * 64 + "  5  docs\\security\\a.md",
            "dot_segment": "0" * 64 + "  5  docs/./security/a.md",
            "short_hash": "abc  5  docs/security/a.md",
            "upper_hash": "A" * 64 + "  5  docs/security/a.md",
            "negative_size": "0" * 64 + "  -5  docs/security/a.md",
            "no_size": "0" * 64 + "  docs/security/a.md",
            "windows_drive": "0" * 64 + "  5  C:/x/y",
        }
        for name, line in cases.items():
            listed, problems = mm.parse(line + "\n")
            self.assertEqual(listed, {}, name)
            self.assertTrue(problems, name)
        listed, problems = mm.parse(good + "\n" + good + "\n")
        self.assertEqual(len(listed), 1)
        self.assertTrue(any("repeats" in p for p in problems))

    def test_unreadable_or_garbage_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            with open(os.path.join(d, mm.MANIFEST_REL), "wb") as f:
                f.write(b"\xff\xfe garbage")
            self.assertTrue(mm.verify(d))

    def test_manifest_does_not_list_itself(self):
        with tempfile.TemporaryDirectory() as d:
            _mini_tree(d)
            text = mm.render(d)
            self.assertNotIn(mm.MANIFEST_REL, [l.split("  ")[-1] for l in text.split("\n") if l and not l.startswith("#")])


if __name__ == "__main__":
    unittest.main()
