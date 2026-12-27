"""T-HYG-*: honesty, privacy, namespace and dependency rules from the COMMON RULES, checked over every file of the slice."""
import ast, importlib.util, os, pathlib, re, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)

CONTRIB = C.ROOT / "contrib" / "DEV-06"
TEXT_SUFFIXES = {".md", ".json", ".sql", ".java", ".py", ".tsv", ".txt"}
DOC_FILES = [C.APP / "DESIGN.md", C.APP / "GAPS.md", C.APP / "DECISIONS.md", C.APP / "PROVENANCE.md", C.APP / "OPEN_QUESTIONS.md", C.APP / "README.md",
             C.APP / "docs" / "API_CONVENTIONS.md", C.APP / "docs" / "CAPACITY_MODEL.md", C.APP / "docs" / "ADR-013_engine-hosting.md", C.APP / "docs" / "OPS_CONTRACT.md"]
REQUIRED = [C.APP / "DESIGN.md", C.APP / "GAPS.md", C.APP / "DECISIONS.md", C.APP / "PROVENANCE.md", C.APP / "OPEN_QUESTIONS.md", C.APP / "README.md", C.APP / "api" / "openapi.json",
            C.APP / "api" / "permissions.json", C.APP / "config" / "params.json", C.APP / "db" / "schema_mysql8.sql", C.APP / "db" / "verify_schema.sql",
            C.APP / "docs" / "API_CONVENTIONS.md", C.APP / "docs" / "CAPACITY_MODEL.md", C.APP / "docs" / "ADR-013_engine-hosting.md", C.APP / "docs" / "OPS_CONTRACT.md",
            C.APP / "tools" / "capacity_model.py", C.APP / "tools" / "JavaBuild.java", C.APP / "tools" / "render_matrix.py", C.APP / "tools" / "make_manifest.py",
            C.APP / "tools" / "mutations_s1.py", C.APP / "tools" / "check_zip.py", C.APP / "tests" / "run_all.py", C.APP / "perf" / "engine_bench" / "run_bench.py"]


def scanned_files():
    """Product files (not the test suite itself, whose job is to contain the banned patterns)."""
    out = []
    for p in C.all_files(C.APP, CONTRIB):
        rel = p.relative_to(C.ROOT).as_posix()
        if p.suffix in TEXT_SUFFIXES and not rel.startswith("app/tests/") and "MANIFEST" not in p.name and not p.name.startswith(("ENGINE_BENCH_", "MUTATION_")):
            out.append(p)
    return out


class HygieneTests(unittest.TestCase):
    def test_T_HYG_01_no_unmeasured_capacity_claims_or_banned_marketing(self):
        banned = [r"100\s*%\s*accurate", r"\bCA[- ]approved\b", r"ClearTax killer"]
        claim = [r"\b(supports?|handles?|serves?)\b[^.\n]{0,50}\b(100,?000|1 lakh|100k)\b[^.\n]{0,20}\busers\b", r"\b(supports?|handles?)\b[^.\n]{0,40}\b30 concurrent",
                 r"\bproduction[- ]ready\b", r"\bfiling[- ]ready\b"]
        for p in scanned_files():
            for n, line in enumerate(C.read_text(p).splitlines(), 1):
                for rx in banned:
                    self.assertIsNone(re.search(rx, line, re.I), "%s:%d %s" % (p.name, n, line.strip()[:100]))
                for rx in claim:
                    if re.search(rx, line, re.I) and not re.search(r"\b(target|NOT_MEASURED|never|not|no|false|must not)\b", line, re.I):
                        self.fail("%s:%d unmeasured claim: %s" % (p.name, n, line.strip()[:100]))

    def test_T_HYG_02_no_secrets_and_no_personal_data(self):
        rx = {"PAN": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", "Aadhaar-like": r"\b[2-9][0-9]{3}\s[0-9]{4}\s[0-9]{4}\b", "mobile": r"\b[6-9][0-9]{9}\b",
              "gdrive": r"drive\.google\.com|docs\.google\.com", "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "aws key": r"AKIA[0-9A-Z]{16}",
              "jwt": r"eyJ[A-Za-z0-9_-]{20,}", "assigned secret": r"(?i)(secret|api[_-]?key|passwd|password|token)\s*[:=]\s*[\"'][^\"']{12,}[\"']"}
        email = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
        for p in scanned_files():
            if p.parent.name == "engine_bench" and p.suffix == ".tsv":
                continue
            text = C.read_text(p)
            for name, r in rx.items():
                m = re.search(r, text)
                self.assertIsNone(m, "%s in %s: %r" % (name, p.name, m and m.group(0)))
            for m in email.finditer(text):
                self.assertRegex(m.group(1), r"^(example\.(com|org|net|invalid)|localhost)$", "%s has e-mail %s" % (p.name, m.group(0)))

    def test_T_HYG_03_tree_is_inside_the_namespace_and_clean(self):
        is_monorepo = (C.ROOT / "integration").is_dir()
        if is_monorepo:
            # G-INT-06: inside the integrated monorepo, scope cleanliness checks to app/ and contrib/DEV-06/.
            self.assertTrue((C.ROOT / "app").is_dir())
            self.assertTrue((C.ROOT / "contrib" / "DEV-06").is_dir())
            walk_roots = [C.ROOT / "app", C.ROOT / "contrib" / "DEV-06"]
        else:
            tops = {e for e in os.listdir(C.ROOT) if not e.startswith(".DS")}
            self.assertEqual({"app", "contrib"}, tops)
            self.assertEqual(["DEV-06"], sorted(os.listdir(C.ROOT / "contrib")))
            walk_roots = [C.ROOT]
        for wr in walk_roots:
            for dirpath, dirs, files in os.walk(wr):
                for name in dirs + files:
                    p = pathlib.Path(dirpath) / name
                    self.assertFalse(p.is_symlink(), p)
                    self.assertNotIn(name, ("__pycache__", ".git", "taxdesk", "node_modules"), p)
                    if p.is_file():
                        self.assertNotIn(p.suffix, (".zip", ".jar", ".class", ".pyc", ".gz"), p)
                        self.assertLess(p.stat().st_size, 2 * 1024 * 1024, p)
        for p in scanned_files():
            text = C.read_text(p)
            for bad in ("/ho" + "me/claude", "/mnt/user" + "-data", "C:" + "\\Users"):
                self.assertNotIn(bad, text, "absolute path in " + p.name)

    def test_T_HYG_05_every_test_id_named_in_design_exists(self):
        design = C.read_text(C.APP / "DESIGN.md")
        named = set(re.findall(r"\bT-[A-Z]{3}-\d{2}\b", design))
        self.assertGreaterEqual(len(named), 12, "the PROBLEM -> FEATURE -> TEST table must cite real test ids")
        have = set()
        for p in C.all_files(C.TESTS, suffixes={".py"}):
            have |= {m.replace("_", "-") for m in re.findall(r"test_(T_[A-Z]{3}_\d{2})", C.read_text(p))}
        java = C.read_text(C.APP / "src/test/java/com/taxplatform/app/store/StoreTests.java")
        have |= set(re.findall(r'test\("(T-STO-\d{2})"', java))
        # dynamically generated tests: T-CAP-01..N (one per vector) and T-BEN-01..N (one per vector row)
        have |= {"T-CAP-%02d" % i for i in range(1, len(C.load_json_strict(C.TESTS / "vectors" / "capacity_vectors.json")["vectors"]) + 1)}
        have |= {"T-BEN-%02d" % i for i in range(1, 27)}
        self.assertFalse(named - have, "DESIGN.md cites unknown tests: %s" % sorted(named - have))

    def test_T_HYG_06_every_document_declares_its_status(self):
        for p in DOC_FILES:
            text = C.read_text(p)
            self.assertIn("DRAFT_UNAPPROVED", text, p.name)

    def test_T_HYG_07_design_stays_within_two_pages(self):
        text = C.read_text(C.APP / "DESIGN.md")
        self.assertLessEqual(len(text.splitlines()), 140)
        self.assertLessEqual(len(re.findall(r"\S+", text)), 1500)

    def test_T_HYG_08_python_is_stdlib_only_and_java_is_jdk_only(self):
        std = set(sys.stdlib_module_names)
        for p in C.all_files(C.APP, suffixes={".py"}):
            for node in ast.walk(ast.parse(C.read_text(p))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
                for n in names:
                    self.assertIn(n.split(".")[0], std, "%s imports third-party %s" % (p.name, n))
        for p in C.all_files(C.APP, suffixes={".java"}):
            for imp in re.findall(r"^import (?:static )?([\w.]+)", C.read_text(p), re.M):
                self.assertRegex(imp, r"^(java|javax|com\.taxplatform)\.", "%s imports %s" % (p.name, imp))

    def test_T_HYG_09_required_deliverables_exist(self):
        for p in REQUIRED:
            self.assertTrue(p.is_file(), "missing " + p.relative_to(C.ROOT).as_posix())

    def test_T_HYG_10_provenance_matches_reality(self):
        text = C.read_text(C.APP / "PROVENANCE.md")
        self.assertIn("No file was copied", text)
        for p in C.all_files(C.APP, suffixes={".java", ".py"}):
            self.assertNotRegex(C.read_text(p)[:600], r"(?i)copied from|taxdesk/startup_app", p.name)

    def test_T_HYG_11_local_markdown_links_resolve(self):
        for p in DOC_FILES:
            for target in re.findall(r"\]\(([^)#\s]+)\)", C.read_text(p)):
                if "://" in target or target.startswith("mailto:"):
                    continue
                self.assertTrue((p.parent / target).exists(), "%s links to missing %s" % (p.name, target))

    def test_T_HYG_13_every_error_code_is_documented_with_its_status(self):
        doc = C.read_text(C.APP / "docs" / "API_CONVENTIONS.md")
        for e in C.spec()["x-error-catalogue"]:
            self.assertIn("| `%s` | %d |" % (e["code"], e["status"]), doc, e["code"])

    def test_T_HYG_12_no_true_claim_flags_anywhere(self):
        for p in scanned_files():
            text = C.read_text(p)
            for flag in ("approved", "filing_ready", "ca_reviewed", "production_ready"):
                self.assertIsNone(re.search(r'"%s"\s*:\s*true' % flag, text), "%s sets %s true" % (p.name, flag))


if __name__ == "__main__":
    unittest.main()
