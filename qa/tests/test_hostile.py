"""L4 hostile-input tests: bad archives, bad files, bad numbers. A clear finding, never a traceback."""
import json
import random
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import fixtures  # noqa: E402
import verify_delivery as vd  # noqa: E402
import vd_archive  # noqa: E402
import vd_scan  # noqa: E402
from vd_core import Findings  # noqa: E402

PACK = fixtures.PACK


def opts(**kw):
    base = dict(execute=False, mutations=False, base=None, namespaces=fixtures.NAMESPACES)
    base.update(kw)
    return vd.Options(**base)


def codes_of(report):
    return {f["code"] for f in report["findings"] if not f.get("waived")}


def verify_bytes(tmp, blob, name=fixtures.ZIP_NAME):
    target = Path(tmp) / name
    target.write_bytes(blob)
    return vd.verify_zip(target, opts())


def single_entry_zip(name, data, compression=zipfile.ZIP_STORED):
    import io
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        archive.writestr(fixtures.entry_info(name), data)
    return buffer.getvalue()


class BadArchives(unittest.TestCase):
    def test_empty_file_random_bytes_and_truncation(self):
        good = single_entry_zip(f"{PACK}/a.txt", b"hello" * 50)
        with tempfile.TemporaryDirectory() as tmp:
            for label, blob in (("empty", b""), ("random", random.Random(7).randbytes(4000)),
                                ("truncated", good[: len(good) // 2]), ("header only", good[:30])):
                report = verify_bytes(tmp, blob)
                self.assertIn("ARCHIVE_UNREADABLE", codes_of(report), label)
                self.assertEqual(report["verdict"], "REJECT", label)

    def test_zip_without_entries_or_only_folders(self):
        import io
        buffer = io.BytesIO()
        zipfile.ZipFile(buffer, "w").close()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("ZIP_EMPTY", codes_of(verify_bytes(tmp, buffer.getvalue())))
            folder_only = io.BytesIO()
            with zipfile.ZipFile(folder_only, "w") as archive:
                archive.writestr(fixtures.entry_info("rulepacks/", 0o040755), b"")
            report = verify_bytes(tmp, folder_only.getvalue())
            self.assertEqual(report["verdict"], "REJECT")
            self.assertIn("MANIFEST_MISSING", codes_of(report))

    def test_flipped_data_byte_fails_the_crc(self):
        data = random.Random(3).randbytes(3000)
        blob = bytearray(single_entry_zip(f"{PACK}/a.bin", data))
        blob[100 + len(f"{PACK}/a.bin") + 1000] ^= 0xFF
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("ARCHIVE_UNREADABLE", codes_of(verify_bytes(tmp, bytes(blob))))

    def test_local_header_name_that_disagrees_with_the_directory(self):
        name = f"{PACK}/a.txt"
        blob = single_entry_zip(name, b"hello")
        forged = blob.replace(name.encode(), f"{PACK}/b.txt".encode(), 1)  # first hit = local header
        self.assertNotEqual(forged, blob)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("ARCHIVE_UNREADABLE", codes_of(verify_bytes(tmp, forged)))

    def test_unsupported_compression_method(self):
        name = f"{PACK}/a.txt"
        data = bytearray(single_entry_zip(name, b"hello"))
        for signature, offset in ((b"PK\x03\x04", 8), (b"PK\x01\x02", 10)):
            at = bytes(data).find(signature)
            data[at + offset:at + offset + 2] = (99).to_bytes(2, "little")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("ARCHIVE_UNREADABLE", codes_of(verify_bytes(tmp, bytes(data))))

    def test_hostile_entry_names(self):
        names = ["rulepacks/a\nb.txt", "rulepacks/" + "x" * 300 + ".txt", "rulepacks/caf\u00e9.txt",
                 "rulepacks/a|b.txt", "rulepacks/NUL.txt", "rulepacks/trail ", "rulepacks/a:stream"]
        for name in names:
            findings = Findings()
            self.assertTrue(vd_archive.name_problems(name), repr(name))
        import io
        with tempfile.TemporaryDirectory() as tmp:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for name in names:
                    archive.writestr(fixtures.entry_info(name), b"x")
            report = verify_bytes(tmp, buffer.getvalue())
            self.assertIn("ZIP_BAD_NAME", codes_of(report))
            self.assertTrue(all(ch >= " " for f in report["findings"] for ch in f["path"]), "control character leaked into a path")

    def test_entry_count_boundary(self):
        import io
        for count, expect in ((5000, False), (5001, True)):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for number in range(count):
                    archive.writestr(fixtures.entry_info(f"rulepacks/DEMO_FY2526/f{number}.txt"), b"x")
            findings = Findings()
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "x.zip"
                path.write_bytes(buffer.getvalue())
                vd_archive.safe_extract(path, Path(tmp) / "out", findings)
            self.assertEqual(any(f.code == "ZIP_TOO_MANY_FILES" for f in findings), expect, count)

    def test_unpacked_size_boundary(self):
        limits = vd_archive.Limits(max_total_bytes=1000)
        for size, expect in ((1000, False), (1001, True)):
            findings = Findings()
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "x.zip"
                path.write_bytes(single_entry_zip(f"{PACK}/a.txt", b"x" * size, zipfile.ZIP_DEFLATED))
                vd_archive.safe_extract(path, Path(tmp) / "out", findings, limits)
            self.assertEqual(any(f.code == "ZIP_TOO_BIG" for f in findings), expect, size)

    def test_high_compression_ratio_is_a_note_not_a_crash(self):
        findings = Findings()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.zip"
            path.write_bytes(single_entry_zip(f"{PACK}/z.txt", b"\0" * (3 << 20), zipfile.ZIP_DEFLATED))
            vd_archive.safe_extract(path, Path(tmp) / "out", findings)
        self.assertIn("ZIP_HIGH_RATIO", {f.code for f in findings})

    def test_folder_input_without_taxdesk_is_rejected_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = vd.verify_repo(Path(tmp), opts(static_only=True))
            self.assertIn("TAXDESK_MISSING", codes_of(report))


class MoreArchiveShapes(unittest.TestCase):
    def extract(self, entries):
        import io
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for info, data in entries:
                archive.writestr(info, data)
        findings = Findings()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.zip"
            path.write_bytes(buffer.getvalue())
            result = vd_archive.safe_extract(path, Path(tmp) / "out", findings)
            files = sorted(result.files) if result else []
        return findings, files

    def test_special_file_entry_is_refused(self):
        import stat
        findings, files = self.extract([(fixtures.entry_info(f"{PACK}/pipe", stat.S_IFIFO | 0o644), b"")])
        self.assertIn("ZIP_SPECIAL_FILE", {f.code for f in findings})
        self.assertEqual(files, [])

    def test_archive_extensions_are_refused_even_when_the_content_is_plain_text(self):
        for ext in (".zip", ".jar", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz"):
            findings, files = self.extract([(fixtures.entry_info(f"{PACK}/a{ext}"), b"plain text")])
            self.assertIn("ZIP_NESTED_ARCHIVE", {f.code for f in findings}, ext)
            self.assertEqual(files, [], ext)

    def test_executable_formats_are_recognised_by_content_and_by_name(self):
        pe = bytearray(0x100)
        pe[0:2] = b"MZ"
        pe[0x3C:0x40] = (0x80).to_bytes(4, "little")
        pe[0x80:0x84] = b"PE\0\0"
        samples = {"ELF": b"\x7fELF\x02\x01", "Windows PE": bytes(pe), "Mach-O or Java class": b"\xca\xfe\xba\xbe\0\0"}
        for name, head in samples.items():
            self.assertEqual(vd_archive.executable_magic(head), name)
        self.assertEqual(vd_archive.executable_magic(b"MZ is a person's initials"), "")
        self.assertEqual(vd_archive.executable_magic(b"MZ" + b"x" * 200), "")  # long text that only starts with MZ
        not_pe = bytearray(0x100)
        not_pe[0:2] = b"MZ"
        not_pe[0x3C:0x40] = (0x80).to_bytes(4, "little")  # points inside the file, but no PE signature there
        self.assertEqual(vd_archive.executable_magic(bytes(not_pe)), "")
        self.assertEqual(vd_archive.executable_magic(b"plain"), "")
        for ext in (".exe", ".dll", ".so", ".dylib", ".msi"):
            findings, files = self.extract([(fixtures.entry_info(f"{PACK}/tool{ext}"), b"text only")])
            self.assertIn("ZIP_EXECUTABLE", {f.code for f in findings}, ext)
            self.assertEqual(files, [], ext)

    def test_every_archive_magic_is_recognised(self):
        samples = {"zip": b"PK\x03\x04rest", "gzip": b"\x1f\x8brest", "7z": b"7z\xbc\xaf\x27\x1crest", "rar": b"Rar!\x1a\x07rest",
                   "bzip2": b"BZh9rest", "xz": b"\xfd7zXZ\x00rest", "zstd": b"\x28\xb5\x2f\xfdrest",
                   "tar": b"x" * 257 + b"ustar" + b"x" * 10}
        for name, head in samples.items():
            self.assertEqual(vd_archive.archive_magic(head), name)
        self.assertEqual(vd_archive.archive_magic(b"just text"), "")

    def test_office_files_are_scanned_inside_not_refused(self):
        import io
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as book:
            book.writestr("xl/sharedStrings.xml", "<si><t>" + "someone" + "@" + "gmail" + ".com</t></si>")
        findings, files = self.extract([(fixtures.entry_info(f"{PACK}/sheet.xlsx"), inner.getvalue())])
        self.assertEqual(files, [f"{PACK}/sheet.xlsx"])
        self.assertNotIn("ZIP_NESTED_ARCHIVE", {f.code for f in findings})
        scan = Findings()
        vd_scan.scan_file(f"{PACK}/sheet.xlsx", inner.getvalue(), scan, set())
        self.assertEqual([(f.code, f.path) for f in scan], [("PII_EMAIL", f"{PACK}/sheet.xlsx!xl/sharedStrings.xml")])

    def test_an_office_file_inside_an_office_file_is_refused(self):
        import io
        innermost = io.BytesIO()
        with zipfile.ZipFile(innermost, "w") as book:
            book.writestr("a.txt", "x")
        outer = io.BytesIO()
        with zipfile.ZipFile(outer, "w") as book:
            book.writestr("embedded.xlsx", innermost.getvalue())
        scan = Findings()
        vd_scan.scan_file(f"{PACK}/outer.xlsx", outer.getvalue(), scan, set())
        self.assertIn("ZIP_NESTED_ARCHIVE", {f.code for f in scan})


class BadFiles(unittest.TestCase):
    def scan(self, rel, data):
        findings = Findings()
        started = time.monotonic()
        vd_scan.scan_file(rel, data, findings, set())
        return findings, time.monotonic() - started

    def test_ten_megabyte_json_line(self):
        data = b'{"note": "' + b"x" * (10 << 20) + b'"}'
        findings, seconds = self.scan(f"{PACK}/big.json", data)
        self.assertLess(seconds, 20)
        self.assertFalse([f for f in findings if f.severity in ("S1", "S2")])

    def test_deeply_nested_json_is_invalid_not_a_crash(self):
        findings, _ = self.scan(f"{PACK}/deep.json", b"[" * 200000 + b"]" * 200000)
        self.assertIn("JSON_INVALID", {f.code for f in findings})

    def test_deeply_nested_python_is_a_finding_not_a_crash(self):
        findings, _ = self.scan(f"{PACK}/deep.py", b"x = " + b"(" * 5000 + b"1" + b")" * 5000 + b"\n")
        self.assertTrue({f.code for f in findings} <= {"PY_SYNTAX"} or not findings)

    def test_invalid_utf8_and_nul_bytes(self):
        for rel, data in ((f"{PACK}/a.json", b'{"a": "\xff\xfe"}'), (f"{PACK}/a.py", b"x = '\xff'\n"),
                          (f"{PACK}/b.py", b"x = 1\x00\n")):
            findings, _ = self.scan(rel, data)
            self.assertTrue({f.code for f in findings} & {"NOT_UTF8", "BINARY_FILE"}, rel)

    def test_number_forms_in_json(self):
        cases = {b'{"net": 1e999}': "JSON_NONFINITE", b'{"a": NaN}': "JSON_NONFINITE",
                 b'{"a": -Infinity}': "JSON_NONFINITE", b'{"a": 00012}': "JSON_INVALID",
                 b'{"net": -0.0}': "MONEY_FLOAT", b'{"total_tax": 1234.5}': "MONEY_FLOAT",
                 b'{"limit": 150000}': "MONEY_INT", b'{"a": 1, "a": 2}': "JSON_DUPLICATE_KEY"}
        for data, code in cases.items():
            findings, _ = self.scan(f"{PACK}/n.json", data)
            self.assertIn(code, {f.code for f in findings}, data)

    def test_counts_and_years_are_not_money(self):
        for data in (b'{"mutants_planted": 28, "total_tests": 5000}', b'{"tax_year": 2025}', b'{"seconds": 1.5}'):
            findings, _ = self.scan(f"{PACK}/n.json", data)
            self.assertEqual([f.code for f in findings], [], data)

    def test_a_megabyte_of_at_signs_stops_early(self):
        findings, seconds = self.scan(f"{PACK}/at.txt", b"@" * (1 << 20))
        self.assertLess(seconds, 25)
        self.assertIn("SCAN_LIMIT", {f.code for f in findings})

    def test_long_run_before_an_at_sign_is_not_quadratic(self):
        findings, seconds = self.scan(f"{PACK}/long.txt", b"a" * (10 << 20) + b"@example.com\n")
        self.assertLess(seconds, 20)

    def test_flood_of_findings_is_capped_per_file(self):
        token = "ABC" + "PE" + "1234" + "F"
        findings, _ = self.scan(f"{PACK}/flood.txt", (token + "\n").encode() * 100000)
        self.assertLessEqual(sum(1 for f in findings if f.code == "PII_PAN"), 21)

    def test_garbage_manifest_lines_are_reported_with_line_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = fixtures.build_zip([["set_unlisted", f"{PACK}/MANIFEST.sha256", "garbage line\n"]], Path(tmp) / fixtures.ZIP_NAME)
            report = vd.verify_zip(target, opts())
            rows = [f for f in report["findings"] if f["code"] == "MANIFEST_PARSE"]
            self.assertTrue(rows)
            self.assertEqual(rows[0]["line"], 1)

    def test_each_manifest_path_that_tries_to_escape_is_reported(self):
        digest = "0" * 64
        for bad in ("../outside.txt", "a/../../b", "/etc/passwd", "C:/x", "a\\b"):
            with tempfile.TemporaryDirectory() as tmp:
                target = fixtures.build_zip([["set_unlisted", f"{PACK}/MANIFEST.sha256", f"{digest} 1 {bad}\n"]],
                                            Path(tmp) / fixtures.ZIP_NAME)
                report = vd.verify_zip(target, opts())
                self.assertIn("MANIFEST_BAD_PATH", codes_of(report), bad)


if __name__ == "__main__":
    unittest.main()
