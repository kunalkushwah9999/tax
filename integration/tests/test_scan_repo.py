"""Tests for integration/scan_repo.py covering every Section 8.3 rule."""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

import scan_repo as sr  # noqa: E402


def _make_verhoeff_12(prefix11: str) -> str:
    """Compute a 12-digit Verhoeff-valid string starting with prefix11 at runtime."""
    total = 0
    for idx, ch in enumerate(reversed(prefix11)):
        total = sr._VD[total][sr._VP[(idx + 1) % 8][int(ch)]]
    return prefix11 + str(sr._VINV[total])


class ScanRepoTests(unittest.TestCase):
    def _write(self, root: Path, rel: str, data: bytes | str) -> Path:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        raw = data.encode("utf-8") if isinstance(data, str) else data
        p.write_bytes(raw)
        return p

    def _scan(self, root: Path, paths: list[str] | None = None) -> list[sr.Finding]:
        return sr.scan_paths(root, paths, scan_all=True, base_ref="origin/main", include_sealed=False)

    def _codes(self, root: Path, paths: list[str] | None = None) -> set[str]:
        return {f.code for f in self._scan(root, paths)}

    def test_clean_pack_fixture_with_all_placeholders_passes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pack_meta = {
                "pack_id": "DEMO_FY2526",
                "status": "DRAFT_UNAPPROVED",
                "claims": {"filing_ready": False, "independent_ca_approved": False},
                "rate": {"reading_level": "OFFICIAL_SUMMARY_READ"},
            }
            sources = [
                {
                    "id": "SRC-1",
                    "reading_level": "PRIMARY_TEXT_READ",
                    "date_read": "2026-12-15",
                }
            ]
            valid_doc = {
                "pans": [
                    "AAA" + "AA0000A",
                    "ZZZ" + "ZZ9999Z",
                    "ABC" + "DE1234F",
                    "ZZZ" + "ZZ0000Z",
                ],
                "email": "taxpayer@" + "example.org",
                "alt_email": "ca@" + "firm.invalid",
            }
            py_code = (
                "from decimal import Decimal\n"
                "def compute(x: str) -> str:\n"
                "    ratio: float = 0  # not money\n"
                "    return str(Decimal(x) * Decimal('1'))\n"
            )
            self._write(root, "rulepacks/DEMO_FY2526/pack.json", json.dumps(pack_meta, indent=2) + "\n")
            self._write(root, "rulepacks/DEMO_FY2526/sources.json", json.dumps(sources, indent=2) + "\n")
            self._write(root, "rulepacks/DEMO_FY2526/examples/valid/v1.json", json.dumps(valid_doc, indent=2) + "\n")
            self._write(root, "rulepacks/DEMO_FY2526/reference_model.py", py_code)
            self._write(root, "rulepacks/DEMO_FY2526/NOTES.md", "# Draft\nNot approved; seal verified cleanly.\n")
            self.assertEqual(self._scan(root), [])

    def test_detects_drive_links_and_token_urls(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            host = "dr" + "ive." + "goo" + "gle.com"
            self._write(root, "a.md", f"see https://{host}/file/d/abc123\n")
            self.assertIn("DRIVE_LINK", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "b.md", "ref " + "dr" + "ive:folder/file.txt\n")
            self.assertIn("DRIVE_REFERENCE", self._codes(root))

        for q in (
            "https://api.example.invalid/x?to" + "ken=AbcDef123456",
            "https://api.example.invalid/x#access_to" + "ken=SecretToken999",
            "https://us" + "er:mysecretpass@api.example.invalid/data",
        ):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                self._write(root, "u.md", q + "\n")
                self.assertIn("URL_WITH_TOKEN", self._codes(root), q)

    def test_detects_secrets_hex_and_base64_blobs(self):
        secrets = [
            ("SECRET_PRIVATE_KEY", "-----BEGIN " + "PRIVATE KEY-----\n"),
            ("SECRET_TOKEN", "key = " + "AK" + "IA" + "0123456789ABCDEF\n"),
            ("SECRET_TOKEN", "tok = " + "gh" + "p_" + "A" * 36 + "\n"),
            ("SECRET_TOKEN", "auth = 'Bea" + "rer AbCdEf1234567890GhIj'\n"),
            ("SECRET_JWT", "jwt = eyJ" + "hbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk\n"),
            ("SECRET_ASSIGNMENT", 'api_' + 'key = "R9kL2pQ8zX1vM4nT"\n'),
            ("SECRET_ASSIGNMENT", 'signing_' + 'key = "Xy9Kp2"\n'),
            ("SECRET_HEX_BLOB", "# commit\nblob = " + ("a1b2c3d4" * 6) + "\n"),
            ("SECRET_BASE64_BLOB", "# hash\nraw = " + "QmFzZTY0U2VjcmV0" + "VG9rZW5CbG9iMTIzNDU2Nzg5MFBhc3M=" + "\n"),
        ]
        for expected_code, text in secrets:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                self._write(root, "leak.txt", text)
                self.assertIn(expected_code, self._codes(root), expected_code)

        # Hex hash labelled as sha256 or inside MANIFEST.sha256 is permitted
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            digest = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
            self._write(root, "notes.md", f"sha256: {digest}\n")
            self._write(root, "MANIFEST.sha256", f"{digest}  notes.md\n")
            self.assertEqual(self._scan(root), [])

    def test_detects_absolute_host_and_sandbox_paths(self):
        bad_paths = [
            "C:\\" + "Us" + "ers\\dev\\secret.txt\n",
            "/ho" + "me/devuser/tax/out.txt\n",
            "/Us" + "ers/devuser/work.md\n",
            "out = '/tm" + "p/sandbox_leak.json'\n",
        ]
        for line in bad_paths:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                self._write(root, "paths.txt", line)
                self.assertIn("ABS_PATH", self._codes(root), line)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "safe.py", "import tempfile\nwith tempfile.TemporaryDirectory() as d:\n    pass\n")
            self.assertEqual(self._scan(root), [])

    def test_detects_real_pii_while_allowing_synthetic_defaults(self):
        bad_pan = "BXP" + "PA" + "1234" + "K"
        valid_aadhaar = _make_verhoeff_12("23456789012")
        bad_aadhaar = valid_aadhaar[:-1] + str((int(valid_aadhaar[-1]) + 1) % 10)
        real_phone = "+91 98" + "76543210"
        real_email = "person" + "@gmail.com"

        for code, snippet in (
            ("PII_PAN", bad_pan),
            ("PII_GSTIN", "27" + bad_pan + "1Z5"),
            ("PII_AADHAAR", valid_aadhaar),
            ("PII_PHONE", real_phone),
            ("PII_EMAIL", real_email),
        ):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                self._write(root, "pii.txt", snippet + "\n")
                self.assertIn(code, self._codes(root), code)

        # Invalid Verhoeff check digit should not trigger PII_AADHAAR
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "not_aadhaar.txt", bad_aadhaar + "\n")
            self.assertNotIn("PII_AADHAAR", self._codes(root))

    def test_contract_policy_and_duplicate_fixture_exceptions_are_narrow(self):
        level = '"reading_level": "CONTRACT_' + 'POLICY"'
        allowed = {
            "rulepacks/pack/sources.json": '[{"id": "TEAM_CONTRACT_X", %s}]' % level,
            "rulepacks/pack/params/FY.json": '[{"id": "P_X", "kind": "PRODUCT_POLICY", %s}]' % level,
            "rulepacks/pack/examples/invalid/I02_duplicate_key.input.json": '{"a": 1, "a": 2}',
        }
        refused = [
            ("pack/sources.json", '[{"id": "ACT_1961", %s}]' % level, "READING_LEVEL"),
            ("pack/params/FY.json", '[{"id": "L_X", "kind": "LEGAL", %s}]' % level, "READING_LEVEL"),
            ("pack/rules.json", '[{"id": "P_X", "kind": "PRODUCT_POLICY", %s}]' % level, "READING_LEVEL"),
            ("pack/examples/invalid/I03_bad.input.json", '{"a": 1, "a": 2}', "JSON_DUPLICATE_KEY"),
            ("pack/examples/V1_duplicate.input.json", '{"a": 1, "a": 2}', "JSON_DUPLICATE_KEY"),
        ]
        for rel, body in allowed.items():
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                self._write(root, rel, body + "\n")
                self.assertEqual(self._codes(root) & {"READING_LEVEL", "JSON_DUPLICATE_KEY"}, set(), rel)
        for rel, body, code in refused:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                self._write(root, rel, body + "\n")
                self.assertIn(code, self._codes(root), rel)

    def test_json_hygiene_reading_levels_and_primary_date(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "dup.json", '{"a": 1, "a": 2}\n')
            self.assertIn("JSON_DUPLICATE_KEY", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "nan.json", '{"x": NaN}\n')
            self.assertIn("JSON_NONFINITE", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "money.json", '{"total_tax": 1' + '25.5}\n')
            self.assertIn("MONEY_FLOAT", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "bad_syntax.json", "{not json\n")
            self.assertIn("JSON_INVALID", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "deep.json", ("[" * 1500) + "0" + ("]" * 1500) + "\n")
            self.assertIn("JSON_INVALID", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "pack.json", '{"status": "APP' + 'ROVED", "claims": {"fil' + 'ing_ready": true}}\n')
            codes = self._codes(root)
            self.assertIn("CLAIM_STATUS", codes)
            self.assertIn("CLAIM_TRUE", codes)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "src.json", '{"reading_level": "PROMPT_FACT"}\n')
            self.assertIn("READING_LEVEL", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "sources.json", '[{"id": "S1", "reading_level": "PRIMARY_TEXT_READ"}]\n')
            self.assertIn("PRIMARY_TEXT_NO_DATE", self._codes(root))

    def test_python_float_annotation_todo_and_pack_rules(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "bad_lit.py", "x = 1" + ".5\n")
            self.assertIn("PY_FLOAT", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "bad_call.py", "y = flo" + "at('1')\n")
            self.assertIn("PY_FLOAT", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Multi-line return annotation must inspect return line, not def line
            src = "def f(\n    a: int,\n) -> flo" + "at:\n    return 0\n"
            self._write(root, "bad_ann.py", src)
            self.assertIn("PY_FLOAT_ANNOTATION", self._codes(root))

            ok_src = "def g(\n    a: int,\n) -> flo" + "at:  # not money\n    return 0\n"
            self._write(root, "bad_ann.py", ok_src)
            self.assertEqual(self._scan(root), [])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "todo.py", "# " + "TO" + "DO: not finished\n")
            self.assertIn("TODO_FIXME", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pack_py = (
                "import json, socket\n"
                "def run(s):\n"
                "    return json.loads(s)\n"
            )
            self._write(root, "rulepacks/X/reference_model.py", pack_py)
            codes = self._codes(root)
            self.assertIn("PY_NETWORK_IMPORT", codes)
            self.assertIn("PY_JSON_FLOAT_PARSE", codes)

    def test_file_encoding_crlf_size_binary_and_path_hygiene(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "crlf.txt", b"a\r\nb\r\n")
            self.assertIn("CRLF_LINE_ENDING", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "bad_utf8.txt", b"\xff\xfe\x41")
            self.assertIn("NOT_UTF8", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "exact.txt", b"a" * 1048576)
            self.assertEqual(self._scan(root), [])
            self._write(root, "big.txt", b"a" * 1048577)
            self.assertIn("FILE_OVER_1MB", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "bin.dat", b"\x00\x01\x02")
            self.assertIn("BINARY_FILE", self._codes(root))

        for bad_rel in ("has space.txt", "non_ascii_\u00e9.txt", ("a/" * 100) + "f.txt", "pkg/mod.zip", "__pycache__/x.py"):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                self._write(root, bad_rel, "ok\n")
                self.assertTrue(len(self._scan(root)) >= 1, f"expected finding for {bad_rel!r}")

        # Exact path length boundary: 200 ok, 201 flagged
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ok_rel = ("a" * 196) + ".txt"
            bad_rel = ("b" * 197) + ".txt"
            self.assertEqual(len(ok_rel), 200)
            self.assertEqual(len(bad_rel), 201)
            self._write(root, ok_rel, "ok\n")
            self.assertEqual(self._scan(root), [])
            self._write(root, bad_rel, "ok\n")
            self.assertIn("PATH_TOO_LONG", self._codes(root))

    def test_case_collision_overclaim_and_capacity_checks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "CaseA.txt", "1\n")
            fake = [("CaseA.txt", root / "CaseA.txt"), ("casea.txt", root / "CaseA.txt")]
            with mock.patch.object(sr, "_walk_directory", return_value=fake):
                self.assertIn("CASE_COLLISION", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "claim.md", "TaxDesk outputs are 100" + "% accu" + "rate and " + "guar" + "anteed!\n")
            self.assertIn("OVERCLAIM", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "cap.md", "TaxDesk " + "supp" + "orts 100000 " + "concurrent us" + "ers today.\n")
            self.assertIn("CAPACITY_CLAIM", self._codes(root))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            neg = "Outputs are not app" + "roved; target is 30 " + "concurrent us" + "ers (NOT_REPRESENTATIVE).\n"
            self._write(root, "honest.md", neg)
            self.assertEqual(self._scan(root), [])

    def test_at_flood_stops_early_and_seeded_clean_property_holds(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "flood.txt", "@" * 12000 + "\n")
            self.assertIn("SCAN_LIMIT", self._codes(root))

        rng = random.Random(20261215)
        pans = list(sr.ALLOWED_PLACEHOLDER_PANS)
        levels = sorted(sr.ALLOWED_READING_LEVELS)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for idx in range(50):
                lvl = levels[rng.randrange(len(levels))]
                doc = {
                    "id": f"P{idx:02d}",
                    "pan": pans[rng.randrange(len(pans))],
                    "email": f"u{idx}@example.org",
                    "reading_level": lvl,
                    "date_read": "2026-12-15" if lvl == "PRIMARY_TEXT_READ" else "",
                    "status": "DRAFT_UNAPPROVED",
                }
                self._write(root, f"sources_{idx}.json", json.dumps(doc) + "\n")
            self.assertEqual(self._scan(root), [])

    def test_cli_json_and_missing_path_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "clean.md", "hello\n")
            import io
            from contextlib import redirect_stderr, redirect_stdout
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sr.main(["--root", str(root), "--all", "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertTrue(payload["clean"])
            with redirect_stderr(io.StringIO()):
                self.assertEqual(sr.main(["--root", str(Path(td) / "missing")]), 2)
            self._write(root, "bad.txt", b"crlf\r\n")
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = sr.main(["--root", str(root), "--all", "--json"])
            self.assertEqual(rc2, 1)
            self.assertFalse(json.loads(buf2.getvalue())["clean"])

    def test_git_changed_mode_and_additional_ast_and_artifact_edges(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".git").mkdir()
            self._write(root, "integration/a.py", "def fn(x: flo" + "at, y: int) -> int:\n    return y\n")
            self._write(root, "integration/mod.jar", b"012")
            self._write(root, "web/node_modules/pkg.js", "ok\n")
            self._write(
                root,
                "rulepacks/X/sources.json",
                '[{"id": "S1", "reading_level": "PRIMARY_TEXT_READ", "date read": "2026-12-15"},'
                ' {"id": "S2", "reading_level": "PRIMARY_TEXT_READ", "date_read": "  "}]\n',
            )
            fake_outs = [
                "integration/a.py\n",
                "",
                "",
                "rulepacks/X/sources.json\nweb/node_modules/pkg.js\n",
            ]
            call_idx = {"i": 0}

            def fake_run(_cmd, cwd=None, capture_output=False, text=False):
                val = fake_outs[call_idx["i"]]
                call_idx["i"] += 1
                res = mock.MagicMock()
                res.returncode = 0
                res.stdout = val
                return res

            with mock.patch.object(sr.subprocess, "run", side_effect=fake_run):
                findings = sr.scan_paths(root, None, scan_all=False, base_ref="origin/main", include_sealed=False)
            codes = {f.code for f in findings}
            self.assertIn("PY_FLOAT_ANNOTATION", codes)
            self.assertIn("PRIMARY_TEXT_NO_DATE", codes)
            self.assertIn("GENERATED_DIR", codes)
            self.assertIn("GENERATED_OR_ARCHIVE", codes)
            # Entry S1 with "date read" and valid date must not fail PRIMARY_TEXT_NO_DATE
            no_date = [f.detail for f in findings if f.code == "PRIMARY_TEXT_NO_DATE"]
            self.assertEqual(len(no_date), 1)
            self.assertIn("S2", no_date[0])

    def test_a02_contract_policy_tightening_positive_and_near_misses(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "rulepacks/X/params/FY2025-26.json", json.dumps({"kind": "CONTRACT_POLICY", "reading_level": "CONTRACT_POLICY"}) + "\n")
            self._write(root, "rulepacks/X/sources.json", json.dumps({"id": "TEAM_CONTRACT_01", "kind": "STANDARD", "reading_level": "CONTRACT_POLICY"}) + "\n")
            self.assertEqual(self._scan(root), [])

            # Near-misses must ALL fail READING_LEVEL
            self._write(root, "rulepacks/X/sources.json", json.dumps({"id": "TEAM_CONTRACT_LAW", "kind": "STATUTE", "reading_level": "CONTRACT_POLICY"}) + "\n")
            self._write(root, "rulepacks/Y/sources.json", json.dumps({"id": "ITA_1961_80C", "kind": "STANDARD", "reading_level": "CONTRACT_POLICY"}) + "\n")
            self._write(root, "rulepacks/Y/params/FY2025-26.json", json.dumps({"kind": "STATUTE", "reading_level": "CONTRACT_POLICY"}) + "\n")
            self._write(root, "docs/params/FY2025-26.json", json.dumps({"kind": "CONTRACT_POLICY", "reading_level": "CONTRACT_POLICY"}) + "\n")
            findings = self._scan(root)
            rl_paths = sorted(f.path for f in findings if f.code == "READING_LEVEL")
            self.assertEqual(
                rl_paths,
                [
                    "docs/params/FY2025-26.json",
                    "rulepacks/X/sources.json",
                    "rulepacks/Y/params/FY2025-26.json",
                    "rulepacks/Y/sources.json",
                ],
            )

    def test_a02_duplicate_key_fixture_tightening_positive_and_near_misses(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dup_body = '{"regime": "NEW", "regime": "OLD"}\n'
            self._write(root, "rulepacks/P/examples/invalid/I02_duplicate_key.input.json", dup_body)
            self._write(root, "rulepacks/P/examples/invalid/I03_duplicate_json_key.output.json", dup_body)
            self.assertEqual([f for f in self._scan(root) if f.code == "JSON_DUPLICATE_KEY"], [])

            # Near-misses must fail JSON_DUPLICATE_KEY
            self._write(root, "rulepacks/P/examples/invalid/update_dup.json", dup_body)
            self._write(root, "rulepacks/P/examples/valid/I02_duplicate_key.json", dup_body)
            self._write(root, "integration/examples/invalid/I02_duplicate_key.json", dup_body)
            dup_paths = sorted(f.path for f in self._scan(root) if f.code == "JSON_DUPLICATE_KEY")
            self.assertEqual(
                dup_paths,
                [
                    "integration/examples/invalid/I02_duplicate_key.json",
                    "rulepacks/P/examples/invalid/update_dup.json",
                    "rulepacks/P/examples/valid/I02_duplicate_key.json",
                ],
            )

    def test_a02_hex_context_year_bound_and_schema_json_load_narrowing(self):
        expected_sha = "2611a4b8ea684441f58de967274d3b4383858896f722f277135a3ac5e5c8695d"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write(root, "qa/ok_results.json", '{\n  "file_hashes": {\n    "a.py": "' + expected_sha + '"\n  }\n}\n')
            self._write(root, "docs/t.py", f'line = "{expected_sha}  6  docs/a.md"\n')
            self._write(root, "rulepacks/P/reference_model.py", (
                "import json\n"
                "def _read_parameters():\n"
                "    with _SCHEMA_FILE.open('r', encoding='utf-8') as h:\n"
                "        return json.load(h)\n"
                "def f(start):\n"
                "    return 1900 <= start <= 2200\n"
            ))
            self._write(root, "rulepacks/P/test_pack.py", (
                "def gen(rng):\n"
                "    if rng.random() < 0.3:\n"
                "        for value in ('-0.00', 'NaN', 1.5):\n"
                "            pass\n"
                "    for bad in (1.5,):\n"
                "        pass\n"
            ))
            self.assertEqual(self._scan(root), [])

            # Near-misses must STILL fail!
            self._write(root, "qa/bad_results.json", '{\n  "tokens": {\n    "a.py": "' + expected_sha + '"\n  }\n}\n')
            self._write(root, "docs/t_bad.py", f'line = "{expected_sha}  notnum  docs/a.md"\n')
            self._write(root, "rulepacks/Q/reference_model.py", (
                "import json\n"
                "def parse_user(h):\n"
                "    return json.load(h)\n"
                "def g(amount):\n"
                "    return amount <= 2000\n"
            ))
            findings = self._scan(root)
            by_file_code = {(f.path, f.code) for f in findings}
            self.assertIn(("qa/bad_results.json", "SECRET_HEX_BLOB"), by_file_code)
            self.assertIn(("docs/t_bad.py", "SECRET_HEX_BLOB"), by_file_code)
            self.assertIn(("rulepacks/Q/reference_model.py", "PY_JSON_FLOAT_PARSE"), by_file_code)
            self.assertIn(("rulepacks/Q/reference_model.py", "PY_LEGAL_LITERAL"), by_file_code)

    def test_a02_services_non_python_and_dependency_policy(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            fake_pan = "ABCP" + "Z1234K"
            fake_path = "/" + "ho" + "me/dev/svc"
            fake_tok = "gh" + "p_" + ("A" * 36)
            self._write(root, "services/demo_go/main.go", f'package main\nvar pan = "{fake_pan}"\nvar p = "{fake_path}"\nvar tok = "{fake_tok}"\n')
            self._write(root, "services/demo_go/go.mod", "module demo\nrequire (\n\tgithub.com/evil/pkg v1.2.3\n)\n")
            self._write(root, "services/demo_py/requirements.txt", "flask==3.0.0\n")
            self._write(root, "services/demo_js/package.json", '{"dependencies": {"lodash": "4.17.21"}}\n')
            self._write(root, "services/demo_rs/Cargo.toml", '[dependencies]\nserde = "1.0"\n')
            self._write(root, "services/demo_java/pom.xml", "<project><dependencies><dependency><artifactId>guava</artifactId></dependency></dependencies></project>\n")
            self._write(root, "services/demo_go/note.txt", f"CA-approved service for {fake_pan}\n")

            # Without integration/dependency_policy.json, DEPENDENCY_NOT_ALLOWLISTED must be silent
            f_no_pol = self._scan(root)
            codes_no_pol = {f.code for f in f_no_pol}
            self.assertNotIn("DEPENDENCY_NOT_ALLOWLISTED", codes_no_pol)
            self.assertIn("PII_PAN", codes_no_pol)
            self.assertIn("ABS_PATH", codes_no_pol)
            self.assertIn("SECRET_TOKEN", codes_no_pol)
            self.assertIn("OVERCLAIM", codes_no_pol)

            # With policy file, every unallowlisted dependency across all 5 ecosystems must fail
            self._write(
                root,
                "integration/dependency_policy.json",
                json.dumps({"allow": {"python": [], "node": [], "rust": [], "go": [], "java": []}}) + "\n",
            )
            f_pol = self._scan(root)
            dep_details = sorted(f.detail for f in f_pol if f.code == "DEPENDENCY_NOT_ALLOWLISTED")
            self.assertEqual(
                dep_details,
                [
                    "go: github.com/evil/pkg",
                    "java: guava",
                    "node: lodash",
                    "python: flask",
                    "rust: serde",
                ],
            )


if __name__ == "__main__":
    unittest.main()
