"""Mutation checker for integration/make_manifest.py and integration/scan_repo.py.

Copies integration/ into a temporary folder, verifies the unmutated baseline passes,
applies realistic single-change defects, runs unittest discover on each mutated copy,
and prints "mutants planted: N, killed: K". Exits 0 only if all mutants are killed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent

# (id, rel_file, old, new, description)
MUTANTS: list[tuple[str, str, str, str, str]] = [
    ("M01", "make_manifest.py", 'HEX64_RE = re.compile(r"^[0-9a-f]{64}$")', 'HEX64_RE = re.compile(r"^[0-9a-fA-F]{63,64}$")', "accept 63-char or uppercase hex"),
    ("M02", "make_manifest.py", 'if any(part in ("", ".", "..") for part in parts):', "if False:", "allow .. and dot path segments"),
    ("M03", "make_manifest.py", 'if raw.startswith("/") or DRIVE_RE.match(raw):', "if False:", "allow absolute or drive-prefixed paths"),
    ("M04", "make_manifest.py", 'if raw == MANIFEST_NAME:', "if False:", "allow manifest self-listing"),
    ("M05", "make_manifest.py", 'if b"\\r\\n" in raw_bytes:', "if False:", "ignore CRLF inside manifest"),
    ("M06", "make_manifest.py", 'if "  " not in line:', 'if " " not in line:', "accept single-space manifest separator"),
    ("M07", "make_manifest.py", 'if listed_order != sorted(listed_order):', "if False:", "ignore unsorted manifest entries"),
    ("M08", "make_manifest.py", 'if rel in entries:', "if False:", "allow duplicate manifest entries"),
    ("M09", "make_manifest.py", "if actual_digest != entries[rel]:", "if False:", "skip SHA-256 digest comparison"),
    ("M10", "make_manifest.py", "for rel in sorted(actual_set - listed_set):", "for rel in []:", "ignore unlisted extra files"),
    ("M11", "make_manifest.py", "for rel in sorted(listed_set - actual_set):", "for rel in []:", "ignore missing listed files"),
    ("M12", "make_manifest.py", "if _is_symlink_path(full_file):", "if False:", "allow symlinked files into manifest"),
    ("M13", "make_manifest.py", 'with open(path, "rb") as handle:', 'with open(path, "r", encoding="utf-8") as handle:\n        return hashlib.sha256(handle.read().encode("utf-8")).hexdigest()\n    if False:', "hash in text mode instead of raw bytes"),
    ("M14", "scan_repo.py", "if val not in ALLOWED_PLACEHOLDER_PANS:", "if True:", "flag allowed placeholder PANs too"),
    ("M15", "scan_repo.py", "if val not in ALLOWED_PLACEHOLDER_PANS:", "if False:", "skip non-placeholder PAN reporting"),
    ("M16", "scan_repo.py", "if verhoeff_ok(digits):", "if False:", "disable Verhoeff Aadhaar check"),
    ("M17", "scan_repo.py", "if not is_reserved_email(domain):", "if False:", "allow personal emails"),
    ("M18", "scan_repo.py", "for kind, pattern in TOKEN_RES:", "for kind, pattern in []:", "disable secret token scanning"),
    ("M19", "scan_repo.py", "for m in DRIVE_LINK_RE.finditer(text):", "for m in []:", "disable Drive link check"),
    ("M20", "scan_repo.py", "for m in URL_WITH_TOKEN_RE.finditer(text):", "for m in []:", "disable token-in-URL check"),
    ("M21", "scan_repo.py", "if k in seen:", "if False:", "accept duplicate JSON keys"),
    ("M22", "scan_repo.py", "def const_hook(name: str):", "def const_hook(name: str):\n        return 0\n    if False:", "accept NaN/Infinity JSON constants"),
    ("M23", "scan_repo.py", 'if b"\\r\\n" in data:', "if False:", "ignore CRLF line endings"),
    ("M24", "scan_repo.py", "if len(data) > MAX_FILE_BYTES:", "if len(data) > MAX_FILE_BYTES * 10:", "file size limit 10x"),
    ("M25", "scan_repo.py", "if len(rel) > MAX_PATH_LENGTH:", "if len(rel) > MAX_PATH_LENGTH * 10:", "path length limit 10x"),
    ("M26", "scan_repo.py", 'if " " in rel:', "if False:", "allow spaces in file names"),
    ("M27", "scan_repo.py", "if not _line_has_not_money(lines, lineno):", "if False:", "allow unannotated ': float'"),
    ("M28", "scan_repo.py", "if not isinstance(date_val, str) or not date_val.strip():", "if False:", "allow PRIMARY_TEXT_READ without date_read"),
    ("M29", "scan_repo.py", 'if not ctx["invalid"] and not FORBIDDEN_LIST_RE.search(index.line_text(ln)):', "if False:", "ignore TO-DO/FIX-ME markers"),
    ("M30", "scan_repo.py", 'if re.fullmatch(r"[A-Z][A-Z0-9_]{3,}", v) and v not in ALLOWED_READING_LEVELS:', "if False:", "accept unknown reading_level"),
    ("M31", "scan_repo.py", 'r"""\\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|signing[_-]?key|master[_-]?key|encryption[_-]?key|passphrase|auth[_-]?token|token|client[_-]?secret)\\b["\']?\\s*[:=]\\s*["\']([^"\'\\s]{6,})["\']""",', 'r"""\\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|token|client[_-]?secret)\\b["\']?\\s*[:=]\\s*["\']([^"\'\\s]{8,})["\']""",', "regress G-INT-02 short custom secret regex"),
    ("M32", "scan_repo.py", '                same_line = index.line_text(ln)\n                if not SRI_CONTEXT_RE.search(same_line):', '                same_line = index.line_text(ln - 1) + "\\n" + index.line_text(ln)\n                if not HASH_CONTEXT_RE.search(same_line):', "regress prior-line hash suppression bypass on base64"),
    ("M33", "scan_repo.py", '    if not rel.startswith("rulepacks/"):\n        return False', '    if False:\n        return False', "allow CONTRACT_POLICY outside rulepacks/"),
    ("M34", "scan_repo.py", '        if src_kind in STATUTORY_SOURCE_KINDS:\n            return False', '        if False:\n            return False', "allow CONTRACT_POLICY on statutory sources"),
    ("M35", "scan_repo.py", '    return "duplicate_key" in name or "duplicate_json_key" in name', '    return "dup" in name', "regress blanket dup substring exemption"),
    ("M36", "scan_repo.py", '    if len(parts) < 4 or parts[0] != "rulepacks":\n        return False', '    if False:\n        return False', "allow duplicate keys outside rulepacks/"),
    ("M37", "scan_repo.py", '    if dep_policy is not None:\n        _scan_dependencies(rel, text, dep_policy, report)', '    if False:\n        _scan_dependencies(rel, text, dep_policy, report)', "disable DEPENDENCY_NOT_ALLOWLISTED rule"),
    ("M38", "scan_repo.py", '            if ln in hash_lines:\n                continue', '            if False:\n                continue', "break file_hashes digest context"),
    ("M39", "scan_repo.py", '            if not HASH_CONTEXT_RE.search(same_line) and not MANIFEST_LINE_HEX_RE.search(same_line):', '            if not HASH_CONTEXT_RE.search(same_line):', "break manifest-line hex digest context"),
]


def _run_suite(integration_copy: Path) -> tuple[bool, str]:
    cmd = [sys.executable, "-I", "-B", "-m", "unittest", "discover", "--failfast", "-s", str(integration_copy / "tests"), "-p", "test*.py"]
    proc = subprocess.run(cmd, cwd=str(integration_copy.parent), capture_output=True, text=True, timeout=60)
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def run_mutations(out_path: Path | None = None) -> int:
    effective = MUTANTS

    with tempfile.TemporaryDirectory(prefix="int_mut_") as td:
        tmp_root = Path(td)
        base_copy = tmp_root / "integration"
        shutil.copytree(INT_DIR, base_copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "MANIFEST.sha256"))
        ok_base, base_out = _run_suite(base_copy)
        if not ok_base:
            print("BASELINE FAILED in temp copy:\n" + base_out)
            return 1

        # Verify every edit matches once before executing mutants
        sources = {
            rel: (base_copy / rel).read_text(encoding="utf-8")
            for rel in ("make_manifest.py", "scan_repo.py")
        }
        invalid: list[str] = []
        for mid, rel, old, new, _ in effective:
            cnt = sources[rel].count(old)
            if cnt != 1 or old == new:
                invalid.append(f"{mid} ({rel}: count={cnt})")
        if invalid:
            print("INVALID MUTANT ANCHORS:", ", ".join(invalid))
            return 1

        killed = 0
        survivors: list[str] = []
        details: list[dict[str, str]] = []
        for idx, (mid, rel, old, new, desc) in enumerate(effective):
            work_root = tmp_root / f"m_{idx}"
            work_copy = work_root / "integration"
            shutil.copytree(base_copy, work_copy)
            target_file = work_copy / rel
            mutated = sources[rel].replace(old, new, 1)
            with open(target_file, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(mutated)
            passed, _ = _run_suite(work_copy)
            status = "SURVIVED" if passed else "KILLED"
            if passed:
                survivors.append(f"{mid} ({desc})")
            else:
                killed += 1
            details.append({"id": mid, "file": rel, "desc": desc, "status": status})

    print(f"mutants planted: {len(effective)}, killed: {killed}")
    if survivors:
        print("SURVIVORS:", ", ".join(survivors))
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"planted": len(effective), "killed": killed, "survivors": survivors, "mutants": details}, fh, indent=2)
    return 0 if not survivors else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run S1.0 mutation checks in a temp directory.")
    parser.add_argument("--out", default=None, help="Optional JSON report path outside repo")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve() if args.out else None
    return run_mutations(out)


if __name__ == "__main__":
    sys.exit(main())
