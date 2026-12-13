"""L3 property tests (seeded): invariants that must hold for any input, not just the vectors."""
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import fixtures  # noqa: E402
import vd_archive  # noqa: E402
import vd_checks  # noqa: E402
import vd_scan  # noqa: E402
import verify_delivery as vd  # noqa: E402
from vd_core import Findings  # noqa: E402

SEED = 20261212
RANK = {"ACCEPT": 0, "ACCEPT_WITH_FIXES": 1, "REJECT": 2}
SAFE = "abcdefghijklmnopqrstuvwxyz0123456789_-"


def random_tree(rng, root, count):
    files = {}
    for _ in range(count):
        depth = rng.randint(0, 3)
        parts = ["".join(rng.choice(SAFE) for _ in range(rng.randint(1, 8))) for _ in range(depth)]
        name = "".join(rng.choice(SAFE + ".") for _ in range(rng.randint(1, 10))).strip(".") or "f"
        rel = "/".join(["rulepacks/P"] + parts + [name])
        if any(rel == other or other.startswith(rel + "/") or rel.startswith(other + "/") for other in files):
            continue
        files[rel] = rng.randbytes(rng.randint(0, 200))
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[rel])
    return files


def manifest_findings(root, files):
    (root / "rulepacks/P").mkdir(parents=True, exist_ok=True)
    (root / "rulepacks/P/MANIFEST.sha256").write_bytes(fixtures.manifest_text(files))
    listing = sorted(list(files) + ["rulepacks/P/MANIFEST.sha256"])
    findings = Findings()
    vd_checks.check_manifests(root, listing, findings, strict=True)
    return findings


class ManifestProperties(unittest.TestCase):
    def test_round_trip_is_always_clean(self):
        rng = random.Random(SEED)
        for _ in range(25):
            with tempfile.TemporaryDirectory() as tmp:
                files = random_tree(rng, Path(tmp), rng.randint(1, 12))
                self.assertEqual([f.code for f in manifest_findings(Path(tmp), files)], [])

    def test_any_single_byte_flip_is_detected(self):
        rng = random.Random(SEED + 1)
        for _ in range(25):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files = {k: v for k, v in random_tree(rng, root, rng.randint(2, 10)).items() if v}
                if not files:
                    continue
                (root / "rulepacks/P").mkdir(parents=True, exist_ok=True)
                (root / "rulepacks/P/MANIFEST.sha256").write_bytes(fixtures.manifest_text(files))
                victim = rng.choice(sorted(files))
                data = bytearray(files[victim])
                data[rng.randrange(len(data))] ^= 1 << rng.randrange(8)
                (root / victim).write_bytes(bytes(data))
                findings = Findings()
                vd_checks.check_manifests(root, sorted(list(files) + ["rulepacks/P/MANIFEST.sha256"]), findings)
                self.assertIn("MANIFEST_HASH_MISMATCH", {f.code for f in findings})

    def test_any_extra_or_missing_file_is_detected(self):
        rng = random.Random(SEED + 2)
        for _ in range(20):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files = random_tree(rng, root, rng.randint(2, 8))
                (root / "rulepacks/P").mkdir(parents=True, exist_ok=True)
                (root / "rulepacks/P/MANIFEST.sha256").write_bytes(fixtures.manifest_text(files))
                listing = sorted(list(files) + ["rulepacks/P/MANIFEST.sha256"])
                (root / "rulepacks/P/zz_extra_file").write_bytes(b"x")
                findings = Findings()
                vd_checks.check_manifests(root, listing + ["rulepacks/P/zz_extra_file"], findings)
                self.assertIn("MANIFEST_UNLISTED", {f.code for f in findings})
                victim = rng.choice(sorted(files))
                (root / victim).unlink()
                findings = Findings()
                vd_checks.check_manifests(root, [x for x in listing if x != victim], findings)
                self.assertIn("MANIFEST_ENTRY_MISSING", {f.code for f in findings})

    def test_both_manifest_line_formats_are_accepted(self):
        rng = random.Random(SEED + 3)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = random_tree(rng, root, 8)
            for with_size, separator in ((True, " "), (False, " "), (False, "  ")):
                text = fixtures.manifest_text(files, with_size=with_size).decode()
                if separator == "  ":
                    text = text.replace(" rulepacks/", "  rulepacks/")
                (root / "rulepacks/P").mkdir(parents=True, exist_ok=True)
                (root / "rulepacks/P/MANIFEST.sha256").write_text(text, encoding="utf-8")
                findings = Findings()
                vd_checks.check_manifests(root, sorted(list(files) + ["rulepacks/P/MANIFEST.sha256"]), findings)
                self.assertEqual([f.code for f in findings], [], (with_size, separator))


class VerdictProperties(unittest.TestCase):
    OPS = [["raw", "../x"], ["secret", "aws"], ["set", f"{fixtures.PACK}/e.json", '{"total_tax": 1.5}'],
           ["set", f"{fixtures.PACK}/h.py", "x = float(1)\n"], ["remove", "contrib/DEV-02/DEMO_FY2526_M1_REPORT.md"],
           ["set", f"{fixtures.PACK}/c.json", '{"approved": true}'], ["secret", "email"], ["tamper", f"{fixtures.PACK}/rules.json"],
           ["set", "contrib/DEV-04/n.md", "x"]]

    def verdict(self, ops, tmp, name="a.zip"):
        target = fixtures.build_zip(ops, Path(tmp) / fixtures.ZIP_NAME)
        return vd.verify_zip(target, vd.Options(execute=False, base=None, namespaces=fixtures.NAMESPACES))

    def test_adding_a_violation_never_improves_the_verdict(self):
        rng = random.Random(SEED + 4)
        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(12):
                chosen = rng.sample(self.OPS, rng.randint(0, 4))
                extra = rng.choice(self.OPS)
                before = RANK[self.verdict(chosen, tmp)["verdict"]]
                after = RANK[self.verdict(chosen + [extra], tmp)["verdict"]]
                self.assertGreaterEqual(after, before, (chosen, extra))

    def test_same_input_gives_identical_findings_twice(self):
        rng = random.Random(SEED + 5)
        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(6):
                ops = rng.sample(self.OPS, rng.randint(1, 4))
                first = self.verdict(ops, tmp)
                second = self.verdict(ops, tmp)
                self.assertEqual(first["findings"], second["findings"])
                self.assertEqual(first["verdict"], second["verdict"])

    def test_entry_order_inside_the_zip_does_not_change_the_result(self):
        rng = random.Random(SEED + 6)
        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(6):
                ops = rng.sample(self.OPS, rng.randint(1, 4))
                original = fixtures.build_zip(ops, Path(tmp) / fixtures.ZIP_NAME)
                shuffled = Path(tmp) / "shuffled" / fixtures.ZIP_NAME
                shuffled.parent.mkdir(exist_ok=True)
                with zipfile.ZipFile(original) as source, zipfile.ZipFile(shuffled, "w", zipfile.ZIP_DEFLATED) as target:
                    infos = source.infolist()
                    rng.shuffle(infos)
                    for info in infos:
                        target.writestr(info, source.read(info))
                options = vd.Options(execute=False, base=None, namespaces=fixtures.NAMESPACES)
                a, b = vd.verify_zip(original, options), vd.verify_zip(shuffled, options)
                self.assertEqual(a["verdict"], b["verdict"])
                key = lambda r: sorted((f["code"], f["path"], f["detail"]) for f in r["findings"])
                self.assertEqual(key(a), key(b))


class AlgorithmProperties(unittest.TestCase):
    def test_verhoeff_accepts_generated_and_rejects_every_single_digit_error(self):
        rng = random.Random(SEED + 7)
        for _ in range(200):
            base = "".join(rng.choice("0123456789") for _ in range(rng.randint(1, 20)))
            number = base + vd_scan.verhoeff_digit(base)
            self.assertTrue(vd_scan.verhoeff_ok(number))
            position = rng.randrange(len(number))
            wrong = rng.choice([d for d in "0123456789" if d != number[position]])
            self.assertFalse(vd_scan.verhoeff_ok(number[:position] + wrong + number[position + 1:]))

    def test_verhoeff_rejects_adjacent_transpositions(self):
        rng = random.Random(SEED + 8)
        for _ in range(200):
            base = "".join(rng.choice("0123456789") for _ in range(rng.randint(2, 15)))
            number = base + vd_scan.verhoeff_digit(base)
            position = rng.randrange(len(number) - 1)
            if number[position] == number[position + 1]:
                continue
            swapped = number[:position] + number[position + 1] + number[position] + number[position + 2:]
            self.assertFalse(vd_scan.verhoeff_ok(swapped))

    def test_tree_hash_matches_git_for_random_trees(self):
        if shutil.which("git") is None:
            self.skipTest("git not installed")
        rng = random.Random(SEED + 9)
        for _ in range(8):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                random_tree(rng, root, rng.randint(1, 15))
                (root / "a.txt").write_bytes(b"1")
                (root / "a").mkdir(exist_ok=True)
                (root / "a" / "b").write_bytes(b"2")  # a dir named like a file prefix: ordering trap
                (root / "a-b").write_bytes(b"3")
                subprocess.run(["git", "init", "-q"], cwd=root, check=True)
                subprocess.run(["git", "add", "-A", "-f"], cwd=root, check=True)
                expected = subprocess.run(["git", "write-tree"], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
                self.assertEqual(vd_checks.git_tree_hash(root), expected)

    def test_safe_names_are_never_flagged_and_traversal_always_is(self):
        rng = random.Random(SEED + 10)
        for _ in range(300):
            parts = ["".join(rng.choice(SAFE) for _ in range(rng.randint(1, 9))) for _ in range(rng.randint(1, 4))]
            parts = [p for p in parts if not vd_archive.WINDOWS_RESERVED.match(p) and p not in ("git~1",)]
            if not parts:
                continue
            name = "/".join(parts) + ".txt"
            self.assertEqual(vd_archive.name_problems(name), [], name)
            position = rng.randrange(len(parts) + 1)
            attack = "/".join(parts[:position] + [".."] + parts[position:] + ["f.txt"])
            self.assertIn("ZIP_PATH_TRAVERSAL", [c for c, _ in vd_archive.name_problems(attack)], attack)


if __name__ == "__main__":
    unittest.main()
