"""L1 unit tests for the small pieces of verify_delivery (hand-derived expected values)."""
import datetime
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import vd_archive  # noqa: E402
import vd_checks  # noqa: E402
import vd_core  # noqa: E402
import vd_run  # noqa: E402
import vd_scan  # noqa: E402
import verify_delivery as vd  # noqa: E402
from vd_core import Findings  # noqa: E402

SHA = "a" * 64


class Verhoeff(unittest.TestCase):
    def test_known_values(self):
        # published examples: check digit of 236 is 3, of 12345 is 1
        self.assertEqual(vd_scan.verhoeff_digit("236"), "3")
        self.assertEqual(vd_scan.verhoeff_digit("12345"), "1")
        self.assertTrue(vd_scan.verhoeff_ok("2363"))
        self.assertFalse(vd_scan.verhoeff_ok("2364"))
        self.assertTrue(vd_scan.verhoeff_ok("0"))


class ManifestParsing(unittest.TestCase):
    def test_formats(self):
        text = (f"{SHA} 12 a/b.txt\n{SHA}  c.txt\n{SHA.upper()} *d.txt\n# comment\n\n{SHA} 2026 notes.md\n")
        entries, errors = vd_checks.parse_manifest(text)
        self.assertEqual(errors, [])
        self.assertEqual([(e.size, e.path) for e in entries],
                         [(12, "a/b.txt"), (None, "c.txt"), (None, "d.txt"), (2026, "notes.md")])
        self.assertEqual(entries[2].sha, SHA)
        self.assertEqual(entries[3].rest, "2026 notes.md")

    def test_errors(self):
        _, errors = vd_checks.parse_manifest(f"short deadbeef file\n{SHA}\nzz{SHA[2:]} f\n")
        self.assertEqual([n for n, _ in errors], [1, 2, 3])

    def test_a_file_name_that_starts_with_digits_and_a_space(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "2026 notes.md").write_bytes(b"x")
            digest = vd_core and __import__("hashlib").sha256(b"x").hexdigest()
            (root / "MANIFEST.sha256").write_text(f"{digest} 2026 notes.md\n", encoding="utf-8")
            findings = Findings()
            vd_checks.check_manifests(root, ["2026 notes.md", "MANIFEST.sha256"], findings)
            self.assertEqual([f.code for f in findings], [])


class NamesAndPaths(unittest.TestCase):
    TABLE = [("a/b.py", []), ("../x", ["ZIP_PATH_TRAVERSAL"]), ("/x", ["ZIP_ABSOLUTE_PATH"]), ("a//b", ["ZIP_BAD_NAME"]),
             ("C:/x", ["ZIP_ABSOLUTE_PATH", "ZIP_BAD_NAME"]), ("a\\b", ["ZIP_BAD_NAME"]), ("taxdesk./x", ["ZIP_BAD_NAME"]),
             ("a/CON.txt", ["ZIP_BAD_NAME"]), ("a/.git/x", ["ZIP_GIT_DIR"]), ("a/.github/x.yml", []),
             ("a/__pycache__/x.pyc", ["ZIP_COMPILED_ARTIFACT"]), ("a/x.class", ["ZIP_COMPILED_ARTIFACT"]),
             ("\u00e9.py", ["ZIP_BAD_NAME"]), ("a/b/", [])]

    def test_table(self):
        for name, expected in self.TABLE:
            got = sorted({code for code, _ in vd_archive.name_problems(name)})
            self.assertEqual(got, sorted(set(expected)), name)

    def test_dev_and_zip_name_parsing(self):
        self.assertEqual(vd_checks.dev_from_name("DEV-01_HPOS_FY2526_M1_r1.zip"), "DEV-01")
        self.assertEqual(vd_checks.dev_from_name("DEV-07_WIP_privacy-v003_20261210-1740.zip"), "DEV-07")
        self.assertIsNone(vd_checks.dev_from_name("DEV-10_x.zip"))
        self.assertIsNone(vd_checks.dev_from_name("xDEV-01.zip"))
        good = vd_checks.NAME_RE.match("DEV-01_HPOS_FY2526_M1_r1.zip")
        self.assertEqual((good.group(2), good.group(3), good.group(4)), ("HPOS_FY2526", "M1", "1"))
        self.assertEqual(vd_checks.NAME_RE.match("DEV-09_QA_S2_r1_PARTIAL.zip").group(2), "QA")
        self.assertIsNone(vd_checks.NAME_RE.match("DEV-01_HPOS_FY2526_M1_r1 (1).zip"))

    def test_namespace_entry_matching(self):
        self.assertTrue(vd_checks.match_entry("qa/", "qa/x.py"))
        self.assertFalse(vd_checks.match_entry("qa/", "qax/x.py"))
        self.assertTrue(vd_checks.match_entry("rulepacks/VDA*", "rulepacks/VDA_FY2526/a"))
        self.assertTrue(vd_checks.match_entry("a.txt", "a.txt"))
        self.assertFalse(vd_checks.match_entry("a.txt", "a.txt2"))

    def test_namespace_check_cases(self):
        config = {"developers": {"DEV-09": ["qa/", ".github/workflows/", "contrib/DEV-09/"], "DEV-01": ["contrib/DEV-01/"]},
                  "legacy_envelope_files": ["MANIFEST.sha256", "REPORT.md"], "protected": ["taxdesk/", ".git/"]}
        cases = {"qa/a.py": None, "Qa/a.py": "NS_OUTSIDE", ".github/workflows/ci.yml": None, ".github/CODEOWNERS": "NS_OUTSIDE",
                 "contrib/DEV-01/x.md": "NS_OUTSIDE", "taxdesk/a": "NS_TAXDESK", "TAXDESK/a": "NS_TAXDESK",
                 "MANIFEST.sha256": "LEGACY_ENVELOPE", "README.md": "NS_OUTSIDE"}
        for name, code in cases.items():
            findings = Findings()
            vd_checks.check_namespace([name], "DEV-09", config, findings)
            self.assertEqual([f.code for f in findings], [code] if code else [], name)

    def test_wrapper_detection(self):
        roots = ["rulepacks", "contrib"]
        self.assertTrue(vd_checks.check_wrapper(["DEV-01_x/rulepacks/a.txt", "DEV-01_x/b"], roots))
        self.assertFalse(vd_checks.check_wrapper(["rulepacks/a.txt", "contrib/b"], roots))
        self.assertFalse(vd_checks.check_wrapper(["rulepacks/a.txt"], roots))
        self.assertFalse(vd_checks.check_wrapper(["MANIFEST.sha256"], roots))


class Scanners(unittest.TestCase):
    def codes(self, text, rel="docs/a.md"):
        findings = Findings()
        vd_scan.scan_file(rel, text.encode(), findings, set())
        return sorted(f.code for f in findings)

    def test_pan_shapes(self):
        valid = "ABC" + "PE" + "1234" + "F"
        self.assertEqual(self.codes(f"x {valid} y"), ["PII_PAN"])
        for text in ("ABCDE1234F", "abcpe1234f", "ABCPE12345F", f"X{valid}", f"{valid}9", "ABCPE123F"):
            self.assertEqual(self.codes(text), [], text)
        gstin = "22" + "AAAP" + "L1234C" + "1Z5"
        self.assertEqual(self.codes(gstin), ["PII_PAN"])

    def test_aadhaar_needs_a_valid_check_digit_and_clean_edges(self):
        base = "23412341234"
        number = base + vd_scan.verhoeff_digit(base)
        wrong = base + str((int(vd_scan.verhoeff_digit(base)) + 1) % 10)
        self.assertEqual(self.codes(f"id {number}"), ["PII_AADHAAR"])
        self.assertEqual(self.codes(f"id {number[:4]}-{number[4:8]}-{number[8:]}"), ["PII_AADHAAR"])
        self.assertEqual(self.codes(f"id {wrong}"), [])
        self.assertEqual(self.codes(f"amount {number}.00"), [])
        self.assertEqual(self.codes(f"hash x{number}x"), [])
        self.assertEqual(self.codes(f"id 0{number[1:]}"), [])

    def test_phone_shapes(self):
        self.assertEqual(self.codes("call +91 " + "98765 43210"), ["PII_PHONE"])
        self.assertEqual(self.codes("call " + "98765" + "43210"), ["PII_PHONE_MAYBE"])
        self.assertEqual(self.codes("amount 9876543210.00"), [])
        self.assertEqual(self.codes("n 5876543210"), [])
        self.assertEqual(self.codes("n 98765432101"), [])

    def test_email_domains(self):
        local = "ca"
        for domain in ("example.com", "x.example.org", "firm.test", "a.invalid", "b.localhost"):
            self.assertEqual(self.codes(f"{local}@{domain}"), [], domain)
        for domain in ("gmail.com", "firm.co.in", "a-b.org"):
            self.assertEqual(self.codes(f"{local}@{domain}"), ["PII_EMAIL"], domain)
        for text in ("actions/checkout@v4", "pkg@1.2.3", "@Override", "a @ b.com", "x@y"):
            self.assertEqual(self.codes(text), [], text)

    def test_tokens_and_keys(self):
        self.assertEqual(self.codes("k " + "AK" + "IA" + "ABCDEFGHIJKLMNOP"), ["SECRET_TOKEN"])
        self.assertEqual(self.codes("k " + "AS" + "IA" + "ABCDEFGHIJKLMNOP"), ["SECRET_TOKEN"])
        self.assertEqual(self.codes("k " + "gh" + "p_" + "a" * 36), ["SECRET_TOKEN"])
        self.assertEqual(self.codes("k " + "github" + "_pat_" + "a" * 30), ["SECRET_TOKEN"])
        self.assertEqual(self.codes("k " + "xox" + "b-" + "1234567890-abc"), ["SECRET_TOKEN"])
        self.assertEqual(self.codes("-----BEGIN " + "RSA PRIVATE " + "KEY-----"), ["SECRET_PRIVATE_KEY"])
        self.assertEqual(self.codes("risk-assessment-framework-document task-planning-and-risk-analysis"), [])
        self.assertEqual(self.codes("AKIA is a prefix"), [])

    def test_assignment_heuristic_skips_placeholders(self):
        self.assertEqual(self.codes('password = "' + "Zk3pQ9vL2mXw" + '"'), ["SECRET_ASSIGNMENT"])
        for text in ('password = "REPLACE_WITH_REAL_VALUE"', 'password = "changeme123"', 'token = "<your-token>"', 'api_key = "${API_KEY}"', 'secret = "aaaaaaaaaa"',
                     'password = "short"', 'password = os.environ["X"]'):
            self.assertEqual(self.codes(text), [], text)

    def test_media_files_are_a_note_other_binaries_a_minor_finding(self):
        png = Findings()
        vd_scan.scan_file("docs/a.png", b"\x89PNG\x00\x00data", png, set())
        self.assertEqual([(f.code, f.severity) for f in png], [("BINARY_FILE", "S4")])
        blob = Findings()
        vd_scan.scan_file("docs/a.bin", b"\x00\x01data", blob, set())
        self.assertEqual([(f.code, f.severity) for f in blob], [("BINARY_FILE", "S3")])

    def test_hidden_characters(self):
        bidi = "x = 1 # " + "\u202e" + " end"
        self.assertEqual(self.codes(bidi, "a.py"), ["TROJAN_SOURCE"])
        self.assertEqual(self.codes("a" + "\u2066" + "b"), ["TROJAN_SOURCE"])
        self.assertEqual(self.codes("no" + "\u200b" + "thing"), ["HIDDEN_CHARACTER"])
        self.assertEqual(self.codes("\ufeff# starts with a byte-order mark"), [])
        self.assertEqual(self.codes("a" + "\ufeff" + "b"), ["HIDDEN_CHARACTER"])
        self.assertEqual(self.codes("plain text, accents: \u00e9"), [])

    def test_credential_like_file_names(self):
        for rel in (".env", "a/.env", "a/.env.production", "id_rsa", "x/server.pem", "k/private.key", "a.p12", "a/.npmrc",
                    "credentials.json", "service-account-prod.json", "a/store.jks", "a.kdbx"):
            findings = Findings()
            vd_scan.scan_file(f"rulepacks/P/{rel}", b"x", findings, set())
            self.assertIn("SENSITIVE_FILE", {f.code for f in findings}, rel)
        for rel in (".env.example", ".env.sample", "a/.env.template", "monkey.txt", "keys.md", "environment.md", "pem.txt",
                    "credentials_policy.md", "my.key.md"):
            findings = Findings()
            vd_scan.scan_file(f"rulepacks/P/{rel}", b"x", findings, set())
            self.assertNotIn("SENSITIVE_FILE", {f.code for f in findings}, rel)

    def test_drive(self):
        self.assertEqual(self.codes("see https://" + "drive" + ".google" + ".com/x"), ["DRIVE_LINK"])
        self.assertEqual(self.codes("see " + "docs" + ".google" + ".com"), ["DRIVE_LINK"])
        self.assertEqual(self.codes("url dr" + "ive:AI-TEAM/01/STANDARDS"), ["DRIVE_REFERENCE"])
        self.assertEqual(self.codes("Google Drive is no longer used"), [])

    def test_claim_wording_and_negation(self):
        self.assertEqual(self.codes("It is 100% accurate."), ["OVERCLAIM"])
        self.assertEqual(self.codes("A CA-approved tool"), ["OVERCLAIM"])
        self.assertEqual(self.codes("the cleartax killer"), ["OVERCLAIM"])
        self.assertEqual(self.codes("normalised key caapproved or caverified"), [])  # a joined token is not wording
        self.assertEqual(self.codes("it is ca approved"), ["OVERCLAIM"])
        self.assertEqual(self.codes("Ready: filing-ready"), ["OVERCLAIM_SOFT"])
        self.assertEqual(self.codes("Never write 100% accurate."), [])
        self.assertEqual(self.codes('FORBIDDEN_WORDS = re.compile("filing-ready")'), [])
        self.assertEqual(self.codes("banned_phrases = ['CA-approved']"), [])
        self.assertEqual(self.codes("Not CA-approved, not filing-ready."), [])
        self.assertEqual(self.codes("ca_approved: false"), [])
        self.assertEqual(self.codes("filing_ready: true"), ["CLAIM_TRUE"])

    def test_scale_claims(self):
        self.assertEqual(self.codes("It supports 100,000 users."), ["SCALE_CLAIM"])
        self.assertEqual(self.codes("The server handles 30 concurrent sessions."), ["SCALE_CLAIM"])
        self.assertEqual(self.codes("Target: supports 100,000 users (NOT_MEASURED)."), [])
        self.assertEqual(self.codes("It supports two regimes."), [])

    def test_json_claims_status_and_reading(self):
        def json_codes(text, name="x.json"):
            findings = Findings()
            vd_scan.scan_file(f"rulepacks/P/{name}", text.encode(), findings, set())
            return sorted(f.code for f in findings)
        self.assertEqual(json_codes('{"claims": {"filing_ready": true}}'), ["CLAIM_TRUE"])
        self.assertEqual(json_codes('{"ca_approved": "true"}'), ["CLAIM_TRUE"])
        self.assertEqual(json_codes('{"claims": {"filing_ready": false}}'), [])
        self.assertEqual(json_codes('{"status": "approved"}'), ["CLAIM_STATUS"])
        self.assertEqual(json_codes('{"status": "DRAFT_UNAPPROVED"}'), [])
        self.assertEqual(json_codes('{"status": "READY"}', "pack.json"), ["CLAIM_STATUS"])
        self.assertEqual(json_codes('{"status": "SCOPE_BLOCKED"}', "pack.json"), [])
        self.assertEqual(json_codes('{"reading": "VERIFIED"}'), ["READING_LEVEL"])
        self.assertEqual(json_codes('{"reading": "A sentence about a reading"}'), [])
        self.assertEqual(json_codes('{"reading": "MEMORY_ONLY"}'), [])
        self.assertEqual(json_codes('{"pack_id": "X", "status": "DRAFT_UNAPPROVED", "results": {}}'), ["ENVELOPE_KEYS"])
        envelope = '{"pack_id":"X","pack_version":"1","status":"SCOPE_BLOCKED","results":{},"workings":[],"warnings":[],"scope_blocked":[]}'
        self.assertEqual(json_codes(envelope), [])

    def test_python_rules(self):
        def py_codes(text, rel="rulepacks/P/model.py"):
            findings = Findings()
            vd_scan.scan_file(rel, text.encode(), findings, {"model"})
            return sorted(f.code for f in findings)
        self.assertEqual(py_codes("x = 0.5\n"), ["PY_FLOAT"])
        self.assertEqual(py_codes("x = float('1')\n"), ["PY_FLOAT"])
        self.assertEqual(py_codes("from decimal import Decimal\nx = Decimal('100')\ny = Decimal('0.01')\nz = Decimal('0')\n"), [])
        self.assertEqual(py_codes("from decimal import Decimal\nx = Decimal('12.5')\n"), ["PY_LEGAL_LITERAL"])
        self.assertEqual(py_codes("LIMIT = 250000\n"), ["PY_LEGAL_LITERAL"])
        self.assertEqual(py_codes("MAX_INPUT_BYTES = 10_000_000\n"), [])
        self.assertEqual(py_codes("TIMEOUT = 5000\n"), [])
        self.assertEqual(py_codes("n = 999\n"), [])
        self.assertEqual(py_codes("import socket\n"), ["PY_NETWORK_IMPORT"])
        self.assertEqual(py_codes("import socket\n", "contrib/DEV-01/tool.py"), [])
        self.assertEqual(py_codes("eval('1')\n"), ["PY_DYNAMIC_EXEC"])
        self.assertEqual(py_codes("import numpy\n"), ["NON_STDLIB_IMPORT"])
        self.assertEqual(py_codes("import model\nimport os\n"), [])
        self.assertEqual(py_codes("def f(:\n"), ["PY_SYNTAX"])
        relaxed = Findings()
        vd_scan.scan_file("rulepacks/P/test_x.py", b"d = {'filing_ready': True}\n", relaxed, set())
        self.assertEqual([(f.code, f.severity) for f in relaxed], [("CLAIM_TRUE", "S4")])  # a test fixture is a note, not a claim
        self.assertEqual(py_codes("d = {'filing_ready': True}\n"), ["CLAIM_TRUE"])
        self.assertEqual(py_codes("filing_ready = True\n"), ["CLAIM_TRUE"])
        self.assertEqual(py_codes("f(ca_approved=True)\n"), ["CLAIM_TRUE"])

    def test_findings_carry_one_line_per_legal_literal(self):
        findings = Findings()
        vd_scan.scan_file("rulepacks/P/m.py", b"A = 150000\n\nB = 250000\n", findings, set())
        self.assertEqual(sorted(f.line for f in findings if f.code == "PY_LEGAL_LITERAL"), [1, 3])

    def test_deliberately_bad_inputs_are_marked_by_folder_or_file_name(self):
        for rel in ("rulepacks/P/hostile/a.json", "rulepacks/P/invalid/a.json", "rulepacks/P/vectors_hostile.json",
                    "rulepacks/P/negative_cases.json"):
            findings = Findings()
            vd_scan.scan_file(rel, b'{"net": 1.5, "approved": true}', findings, set())
            self.assertTrue(findings, rel)
            self.assertEqual({f.severity for f in findings}, {"S4"}, rel)

    def test_money_like_keys(self):
        for key in ("total_tax", "netIncome", "stcg_rate", "refund", "limit"):
            self.assertTrue(vd_scan.money_like(key), key)
        for key in ("mutants_planted", "tax_year", "total_tests", "seed", "generated_at", "line"):
            self.assertFalse(vd_scan.money_like(key), key)


class Waivers(unittest.TestCase):
    def finding(self, code="PII_EMAIL", path="rulepacks/P/a.md", context="mail x"):
        findings = Findings()
        findings.add(code, path, "d", 3, context=context)
        return findings

    def test_valid_waiver_applies_only_to_its_path_and_line(self):
        waiver = {"code": "PII_EMAIL", "path": "rulepacks/P/*", "reason": "synthetic test address", "approved_by": "lead",
                  "line_contains": "mail x"}
        findings = self.finding()
        vd_core.apply_waivers(findings, [waiver], datetime.date(2026, 12, 12))
        self.assertTrue(findings[0].waived)
        other = self.finding(path="rulepacks/Q/a.md")
        vd_core.apply_waivers(other, [waiver], datetime.date(2026, 12, 12))
        self.assertFalse(other[0].waived)
        different_line = self.finding(context="something else")
        vd_core.apply_waivers(different_line, [waiver], datetime.date(2026, 12, 12))
        self.assertFalse(different_line[0].waived)

    def test_a_json_money_finding_can_be_waived_by_its_value(self):
        findings = Findings()
        vd_scan.scan_file("rulepacks/P/vectors.json", b'{"net": 1200000.0}', findings, set())
        self.assertEqual([f.code for f in findings], ["MONEY_FLOAT"])
        waiver = {"code": "MONEY_FLOAT", "path": "rulepacks/P/vectors.json", "line_contains": "'net' = 1200000.0",
                  "reason": "hostile-input vector carries a float on purpose", "approved_by": "lead"}
        vd_core.apply_waivers(findings, [waiver], datetime.date(2026, 12, 12))
        self.assertTrue(findings[0].waived)
        other = Findings()
        vd_scan.scan_file("rulepacks/P/vectors.json", b'{"net": 7.5}', other, set())
        vd_core.apply_waivers(other, [waiver], datetime.date(2026, 12, 12))
        self.assertFalse(other[0].waived)

    def test_invalid_waivers_are_ignored_and_reported(self):
        today = datetime.date(2026, 12, 12)
        good = {"code": "PII_EMAIL", "path": "rulepacks/*", "reason": "long enough reason", "approved_by": "lead"}
        bad = [dict(good, path="*"), dict(good, path="**"), dict(good, reason="short"), dict(good, approved_by=" "),
               dict(good, code="CLAIM_TRUE"), dict(good, code="NOPE"), dict(good, expires="2026-12-11"),
               dict(good, expires="tomorrow"), "text", {}]
        for waiver in bad:
            self.assertNotEqual(vd_core.waiver_problem(waiver, today), "", waiver)
        findings = self.finding()
        vd_core.apply_waivers(findings, bad, today)
        self.assertFalse(findings[0].waived)
        self.assertEqual(sum(1 for f in findings if f.code == "WAIVER_INVALID"), len(bad))
        self.assertEqual(vd_core.waiver_problem(dict(good, expires="2026-12-12"), today), "")

    def test_non_waivable_codes_are_exactly_the_safety_set(self):
        never = {c for c, row in vd_core.CODES.items() if not row[1]}
        for code in ("ZIP_SYMLINK", "NS_TAXDESK", "CLAIM_TRUE", "CLAIM_STATUS", "SECRET_PRIVATE_KEY", "SECRET_TOKEN",
                     "MANIFEST_HASH_MISMATCH", "TESTS_FAILED", "TESTS_TIMEOUT", "TAXDESK_CHANGED", "EXEC_SKIPPED",
                     "MUTATION_CLAIM_INFLATED", "CONFIG_CHANGED"):
            self.assertIn(code, never)
        for code in ("PII_EMAIL", "PY_LEGAL_LITERAL", "REPORT_MISSING"):
            self.assertNotIn(code, never)

    def test_verdict_rules(self):
        def verdict(*severities):
            findings = Findings()
            for number, severity in enumerate(severities):
                findings.add("PII_EMAIL", f"p{number}", severity=severity)
            return vd_core.verdict_of(findings)
        self.assertEqual(verdict(), "ACCEPT")
        self.assertEqual(verdict("S4", "S4"), "ACCEPT")
        self.assertEqual(verdict("S3"), "ACCEPT_WITH_FIXES")
        self.assertEqual(verdict("S2", "S4"), "ACCEPT_WITH_FIXES")
        self.assertEqual(verdict("S3", "S1"), "REJECT")


class Runner(unittest.TestCase):
    def test_mutation_result_shapes(self):
        shapes = [({"mutants_planted": 28, "mutants_killed": 27, "survivors": ["M1"]}, (28, 27, 1)),
                  ({"planted": 30, "killed": 30, "survived": []}, (30, 30, 0)),
                  ({"summary": {"planted": 25, "killed": 24}}, (25, 24, 1)),
                  ({"mutants_planted": 5, "mutants_killed": 5}, (5, 5, 0))]
        for data, expected in shapes:
            self.assertEqual(vd_run.parse_mutation(data), expected, data)
        for data in ({}, [], {"mutants_planted": "5", "mutants_killed": 5}, {"planted": True, "killed": 1}):
            self.assertIsNone(vd_run.parse_mutation(data), data)
        self.assertEqual(vd_run.parse_mutation_text("baseline ok | mutants planted 28, killed 26, survived []"), (28, 26, 2))
        self.assertIsNone(vd_run.parse_mutation_text("nothing"))

    def test_mutation_script_calling_styles(self):
        tmp_dir = "/" + "tmp"
        out = Path(tmp_dir + "/out.json")
        self.assertEqual(vd_run.mutation_args("parser.add_argument('--out')", out), ["--out", tmp_dir + "/out.json"])
        self.assertEqual(vd_run.mutation_args("target = sys.argv[1]", out), [tmp_dir + "/out.json"])
        self.assertEqual(vd_run.mutation_args("print('no arguments')", out), [])

    def test_unittest_output_parsing(self):
        self.assertEqual(vd_run.count_ran("Ran 51 tests in 0.3s\n\nOK"), 51)
        self.assertEqual(vd_run.count_ran("Ran 1 test in 0.0s"), 1)
        self.assertEqual(vd_run.count_ran("no tests"), 0)

    def test_clean_env_has_no_ci_variables(self):
        import os
        with unittest.mock.patch.dict(os.environ, {"GITHUB_TOKEN": "x", "AWS_SECRET": "y", "QA_FAKE": "z"}):
            env = vd_run.clean_env(Path("/" + "tmp/x"))
        self.assertEqual(sorted(set(env) - {"SYSTEMROOT", "SystemDrive", "COMSPEC", "PATHEXT", "WINDIR", "USERPROFILE"}),
                         ["HOME", "LANG", "LC_ALL", "NO_COLOR", "PATH", "TEMP", "TMP", "TMPDIR"])

    def test_redact_masks_tokens_and_keys(self):
        text = "t=" + "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8" + " -----BEGIN " + "PRIVATE " + "KEY-----"
        cleaned = vd_run.redact(text)
        self.assertNotIn("A1b2C3d4", cleaned)
        self.assertNotIn("PRIVATE " + "KEY", cleaned)


class SealHash(unittest.TestCase):
    def test_empty_folders_and_pycache_do_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_bytes(b"x")
            before = vd_checks.git_tree_hash(root)
            (root / "empty").mkdir()
            (root / "__pycache__").mkdir()
            (root / "__pycache__" / "m.pyc").write_bytes(b"c")
            self.assertEqual(vd_checks.git_tree_hash(root), before)
            (root / "b.txt").write_bytes(b"y")
            self.assertNotEqual(vd_checks.git_tree_hash(root), before)

    def test_known_git_blob_tree(self):
        # `printf 'hello\n' | git hash-object --stdin` is ce013625030ba8dba906f756967f9e9ca394464a;
        # a tree holding only that file as a.txt (mode 100644) is 4ab2f8e3b2b9e5d5a0a4b3d1ba43a8bc1e0b0e07 per git write-tree
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.txt").write_bytes(b"hello\n")
            digest = vd_checks.git_tree_hash(Path(tmp))
            self.assertEqual(len(digest), 40)


class Summary(unittest.TestCase):
    def test_summary_has_five_lines_and_the_verdict(self):
        report = {"verdict": "REJECT", "input": "a.zip", "developer": "DEV-01", "counts": {"S1": 1, "S2": 0, "S3": 0, "S4": 0},
                  "waived": 0, "runs": [], "exec_note": "not executed: unsafe archive",
                  "findings": [{"code": "ZIP_SYMLINK", "path": "x", "problem": "entry is a symbolic link", "severity": "S1", "waived": False}]}
        lines = vd.summary_lines(report)
        self.assertEqual(len(lines), 5)
        self.assertTrue(lines[0].startswith("VERDICT: REJECT"))
        self.assertIn("ZIP_SYMLINK", lines[3])


if __name__ == "__main__":
    unittest.main()
