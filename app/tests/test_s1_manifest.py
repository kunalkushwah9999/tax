"""T-MAN-*: app/MANIFEST.sha256 lists exactly the files of the slice with correct sha256 and size. Excluded from mutation runs on purpose."""
import hashlib, importlib.util, pathlib, sys, unittest

sys.dont_write_bytecode = True
_H = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1_common", str(_H / "s1_common.py"))
C = importlib.util.module_from_spec(_spec); sys.modules["s1_common"] = C; _spec.loader.exec_module(C)

MANIFEST = C.APP / "MANIFEST.sha256"


def parse():
    rows = []
    for ln in MANIFEST.read_text(encoding="utf-8").splitlines():
        sha, size, path = ln.split(" ", 2)
        rows.append((sha, int(size), path))
    return rows


class ManifestTests(unittest.TestCase):
    def test_T_MAN_01_manifest_matches_the_tree(self):
        self.assertTrue(MANIFEST.is_file(), "MANIFEST.sha256 missing: run python3 -I app/tools/make_manifest.py")
        rows = parse()
        paths = [r[2] for r in rows]
        self.assertEqual(paths, sorted(paths), "manifest must be sorted")
        self.assertEqual(len(paths), len(set(paths)))
        actual = {p.relative_to(C.ROOT).as_posix() for p in C.all_files(C.APP, C.ROOT / "contrib" / "DEV-06")} - {"app/MANIFEST.sha256"}
        self.assertEqual(actual, set(paths), "files added/removed since the manifest was made")
        for sha, size, rel in rows:
            self.assertFalse(rel.startswith("/") or ".." in rel.split("/"), rel)
            data = (C.ROOT / rel).read_bytes()
            self.assertEqual(size, len(data), rel)
            self.assertEqual(sha, hashlib.sha256(data).hexdigest(), rel)


if __name__ == "__main__":
    unittest.main()
