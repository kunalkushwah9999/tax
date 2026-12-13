"""Builds synthetic deliveries (clean and hostile) for the verify_delivery tests.

Nothing secret-looking is written in this file: tokens, PANs, Aadhaar-like numbers, e-mails and
links are assembled at run time, so GitHub push protection and our own scanner never see them here.
"""
from __future__ import annotations

import hashlib
import io
import json
import stat
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import vd_checks  # noqa: E402
import vd_scan  # noqa: E402

PACK = "rulepacks/DEMO_FY2526"
ZIP_NAME = "DEV-02_DEMO_FY2526_M1_r1.zip"
STAMP = (2026, 12, 12, 0, 0, 0)

NAMESPACES = {
    "developers": {
        "DEV-02": ["rulepacks/DEMO_FY2526/", "contrib/DEV-02/"],
        "DEV-04": ["contrib/DEV-04/"],
    },
    "legacy_envelope_files": ["MANIFEST.sha256", "REPORT.md"],
    "protected": ["taxdesk/", ".git/"],
    "known_roots": ["rulepacks", "contrib", "qa", ".github", "app", "team", "legacy", "taxdesk"],
}

RULES = {"period": "FY2025-26", "parameters": {"rate_percent": {"value": "5.00", "reading": "NEEDS_VERIFICATION"}}}
PACK_JSON = {"pack_id": "DEMO_FY2526", "version": "0.1.0", "status": "DRAFT_UNAPPROVED",
             "claims": {"filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False,
                        "official_utility_verified": False, "public_release_authorized": False}}
VECTORS = [("D01", "0.00", "0.00"), ("D02", "1.00", "0.05"), ("D03", "100.00", "5.00"), ("D04", "0.10", "0.01"),
           ("D05", "0.09", "0.00"), ("D06", "19.99", "1.00"), ("D07", "20.00", "1.00"), ("D08", "1000.00", "50.00"),
           ("D09", "12345.67", "617.28"), ("D10", "999999.99", "50000.00"), ("D11", "1000000.00", "50000.00"),
           ("D12", "-100.00", "-5.00")]

IMPL = '''"""Tiny reference implementation for the DEMO pack (synthetic)."""
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_rules(path=None):
    with open(path or HERE / "rules.json", encoding="utf-8") as handle:
        return json.load(handle, parse_float=Decimal)


def tax(amount, rules=None):
    rules = rules or load_rules()
    rate = Decimal(rules["parameters"]["rate_percent"]["value"])
    value = Decimal(amount) * rate / Decimal("100")
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
'''

TEST = '''import importlib.util
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("reference_impl", HERE / "reference_impl.py")
IMPL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IMPL)


class VectorTests(unittest.TestCase):
    def test_vectors(self):
        vectors = json.loads((HERE / "vectors.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(vectors), 12)
        for vector in vectors:
            with self.subTest(vector["id"]):
                self.assertEqual(IMPL.tax(vector["amount"]), vector["expect"])
'''

MUTATIONS = '''import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRACKED = ["check_mutations.py", "reference_impl.py", "rules.json", "test_pack.py", "vectors.json"]


def suite_passes(folder):
    sys.modules.pop("test_pack", None)
    sys.path.insert(0, str(folder))
    try:
        suite = unittest.defaultTestLoader.loadTestsFromName("test_pack")
        return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite).wasSuccessful()
    finally:
        sys.path.remove(str(folder))
        sys.modules.pop("test_pack", None)


def main():
    survivors = []
    planted = @PLANTED@
    for number in range(planted):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "pack"
            shutil.copytree(HERE, copy, ignore=shutil.ignore_patterns("__pycache__", "mutation_results.json"))
            rules = json.loads((copy / "rules.json").read_text(encoding="utf-8"))
            rules["parameters"]["rate_percent"]["value"] = @RATE@
            (copy / "rules.json").write_text(json.dumps(rules), encoding="utf-8")
            if suite_passes(copy):
                survivors.append(f"M{number + 1:02d}")
    result = {"mutants_planted": planted, "mutants_killed": planted - len(survivors), "survivors": survivors,
              "file_hashes": {name: hashlib.sha256((HERE / name).read_bytes()).hexdigest() for name in TRACKED}}
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "mutation_results.json"
    target.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"mutants planted {planted}, killed {result['mutants_killed']}, survived {survivors}")
    return 0 if not survivors else 1


if __name__ == "__main__":
    sys.exit(main())
'''



def mutation_script(planted: int = 25, survivor: bool = False) -> bytes:
    rate = '"5.00" if number == 0 else f"{6 + number}.00"' if survivor else 'f"{6 + number}.00"'
    return MUTATIONS.replace("@PLANTED@", str(planted)).replace("@RATE@", rate).encode()


KINDS = ("private_key", "aws", "github", "pan", "dummy_pan", "aadhaar_valid", "aadhaar_invalid", "email",
         "phone", "drive_link")


def secret_text(kind: str) -> str:
    if kind == "private_key":
        return "-----BEGIN " + "PRIVATE " + "KEY-----\nMIIsynthetic\n-----END PRIVATE KEY-----\n"
    if kind == "aws":
        return "key = " + "AK" + "IA" + "ABCDEFGHIJKLMNOP\n"
    if kind == "github":
        return "t = " + "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8\n"
    if kind == "pan":
        return "PAN " + "ABC" + "PE" + "1234" + "F\n"
    if kind == "dummy_pan":
        return "PAN ABCDE1234F\n"
    if kind in ("aadhaar_valid", "aadhaar_invalid"):
        base = "23412341234"
        check = vd_scan.verhoeff_digit(base)
        if kind == "aadhaar_invalid":
            check = str((int(check) + 1) % 10)
        number = base + check
        return f"id {number[:4]} {number[4:8]} {number[8:]}\n"
    if kind == "email":
        return "mail " + "someone" + "@" + "gmail" + ".com\n"
    if kind == "phone":
        return "call " + "+91 " + "98765" + " 43210\n"
    if kind == "drive_link":
        return "see https://" + "drive" + ".google" + ".com/file/d/synthetic\n"
    raise ValueError(kind)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean_files() -> dict:
    files = {
        f"{PACK}/pack.json": json.dumps(PACK_JSON, indent=1).encode(),
        f"{PACK}/rules.json": json.dumps(RULES, indent=1).encode(),
        f"{PACK}/reference_impl.py": IMPL.encode(),
        f"{PACK}/test_pack.py": TEST.encode(),
        f"{PACK}/check_mutations.py": mutation_script(),
        f"{PACK}/vectors.json": json.dumps([{"id": i, "amount": a, "expect": e} for i, a, e in VECTORS], indent=1).encode(),
        "contrib/DEV-02/DEMO_FY2526_M1_REPORT.md": b"# DEMO report\n\nSynthetic. Status DRAFT_UNAPPROVED. Claim flags stay false.\n",
        "contrib/DEV-02/DEMO_FY2526_M1_HANDOFF.md": b"# DEMO handoff\n\nNext: nothing.\n",
    }
    return files


def mutation_results(files: dict, inflate: bool, planted: int = 25, survivors: int = 0) -> bytes:
    tracked = ["check_mutations.py", "reference_impl.py", "rules.json", "test_pack.py", "vectors.json"]
    claimed = planted + 1 if inflate else planted
    return json.dumps({"mutants_planted": claimed, "mutants_killed": claimed - survivors,
                       "survivors": [f"M{n + 1:02d}" for n in range(survivors)],
                       "file_hashes": {n: digest(files[f"{PACK}/{n}"]) for n in tracked if f"{PACK}/{n}" in files}},
                      indent=1).encode()


def manifest_text(files: dict, with_size: bool = True) -> bytes:
    lines = []
    for path in sorted(files):
        if path.endswith("MANIFEST.sha256"):
            continue
        size = f" {len(files[path])}" if with_size else ""
        lines.append(f"{digest(files[path])}{size} {path}\n")
    return "".join(lines).encode()


def kind_and_path(args: list):
    if args[0] in KINDS:
        return args[0], args[1] if len(args) > 1 else f"{PACK}/leak.txt"
    return args[1], args[0]


def nested_zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as inner:
        inner.writestr("a.txt", "x")
    return buffer.getvalue()


def entry_info(name: str, mode: int = 0o100644) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=STAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = mode << 16
    return info


def patch_flag(blob: bytes, name: str) -> bytes:
    """Set the 'encrypted' bit in the local and central header of one entry."""
    data = bytearray(blob)
    raw = name.encode()
    for signature, name_at, flag_at in ((b"PK\x03\x04", 30, 6), (b"PK\x01\x02", 46, 8)):
        position = bytes(data).find(signature)
        while position != -1:
            if bytes(data[position + name_at:position + name_at + len(raw)]) == raw:
                data[position + flag_at] |= 0x01
            position = bytes(data).find(signature, position + 4)
    return bytes(data)


def build_zip(ops: list, target: Path) -> Path:
    files = clean_files()
    inflate = False
    planted, survivors = 25, 0
    post: list = []
    legacy = False
    for op in ops:
        name, args = op[0], list(op[1:])
        if name == "set":
            files[args[0]] = args[1].encode()
        elif name == "remove":
            files.pop(args[0], None)
        elif name == "nested_zip":
            files[args[0]] = nested_zip_bytes()
        elif name == "many_files":
            for number in range(args[0]):
                files[f"{PACK}/gen/f{number}.txt"] = b"x"
        elif name == "secret":
            kind, path = kind_and_path(args)
            files[path] = files.get(path, b"") + secret_text(kind).encode()
        elif name == "bidi":
            files[f"{PACK}/helper.py"] = ("x = 1  # " + "\u202e" + " hidden\n").encode("utf-8")
        elif name == "elf":
            files[f"{PACK}/tool.bin"] = b"\x7fELF" + b"\x02\x01\x01" + b"\0" * 60
        elif name == "zerowidth":
            files["contrib/DEV-02/DEMO_FY2526_M1_HANDOFF.md"] = ("# DEMO handoff\n\nNext: no" + "\u200b" + "thing.\n").encode("utf-8")
        elif name == "inflate_mutations":
            inflate = True
        elif name == "few_mutants":
            planted = 24
            files[f"{PACK}/check_mutations.py"] = mutation_script(planted=24)
        elif name == "survivor":
            survivors = 1
            files[f"{PACK}/check_mutations.py"] = mutation_script(survivor=True)
        elif name == "legacy_envelope":
            legacy = True
            files["REPORT.md"] = b"# root report (old format)\n"
        else:
            post.append(op)
    files[f"{PACK}/mutation_results.json"] = mutation_results(files, inflate, planted, survivors)
    files[f"{PACK}/MANIFEST.sha256"] = manifest_text(files)
    entries = dict(files)
    raws: list = []
    wrapper = None
    not_a_zip = False
    encrypted: list = []
    for op in post:
        name, args = op[0], list(op[1:])
        if name == "set_unlisted":
            entries[args[0]] = args[1].encode()
        elif name == "tamper":
            entries[args[0]] += b"\n"
        elif name == "drop_after_manifest":
            entries.pop(args[0], None)
        elif name == "bad_size":
            text = entries[f"{PACK}/MANIFEST.sha256"].decode().splitlines()
            entries[f"{PACK}/MANIFEST.sha256"] = "".join(
                (f"{p[0]} {int(p[1]) + 1} {p[2]}\n" if p[2] == args[0] else line + "\n")
                for line in text for p in [line.split(" ", 2)]).encode()
        elif name == "raw":
            raws.append((entry_info(args[0]), b"x\n"))
        elif name == "symlink":
            raws.append((entry_info(args[0], stat.S_IFLNK | 0o777), args[1].encode()))
        elif name == "zeros":
            raws.append((entry_info(args[0]), ("zeros", args[1])))
        elif name == "encrypted":
            raws.append((entry_info(args[0]), b"x\n"))
            encrypted.append(args[0])
        elif name == "wrapper":
            wrapper = args[0]
        elif name == "not_a_zip":
            not_a_zip = True
        else:
            raise ValueError(f"unknown op {name}")
    if legacy:
        entries["MANIFEST.sha256"] = "".join(f"{digest(v)}  {k}\n" for k, v in sorted(entries.items())
                                              if k != "MANIFEST.sha256").encode()
    if not_a_zip:
        target.write_bytes(b"this is not a zip file\n")
        return target
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for path in sorted(entries):
            archive.writestr(entry_info(f"{wrapper}/{path}" if wrapper else path), entries[path])
        for info, payload in raws:
            if isinstance(payload, tuple):
                with archive.open(info, "w", force_zip64=True) as stream:
                    chunk = b"\0" * (1 << 20)
                    for _ in range(payload[1]):
                        stream.write(chunk)
            else:
                archive.writestr(info, payload)
    for name in encrypted:
        target.write_bytes(patch_flag(target.read_bytes(), name))
    return target


def build_repo(ops: list, root: Path) -> str:
    """Create a small repo folder. Returns the seal (tree id of its taxdesk/ before any op)."""
    files = clean_files()
    files[f"{PACK}/mutation_results.json"] = mutation_results(files, False)
    files[f"{PACK}/MANIFEST.sha256"] = manifest_text(files)
    files["README.md"] = b"# demo repo\n"
    files["taxdesk/app.txt"] = b"sealed content\n"
    for path, data in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    seal = vd_checks.git_tree_hash(root / "taxdesk")
    for op in ops:
        name, args = op[0], list(op[1:])
        if name == "write":
            target = root / args[0]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(args[1], encoding="utf-8")
        elif name == "secret":
            kind, path = kind_and_path(args)
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "a", encoding="utf-8") as handle:
                handle.write(secret_text(kind))
        elif name == "zip":
            target = root / args[0]
            target.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(entry_info("rulepacks/DEMO_FY2526/note.md"),
                                 secret_text("private_key") if args[1] == "private_key" else "harmless\n")
        else:
            raise ValueError(f"unknown repo op {name}")
    return seal
