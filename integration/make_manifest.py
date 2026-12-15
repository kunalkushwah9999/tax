"""Deterministic SHA-256 manifest builder and verifier (Section 9.3).

Line format: "<64 lowercase hex sha256>  <posix_relative_path>\\n" (two spaces, LF).
Stdlib only, raw-byte hashing ("rb"), refuses symlinks and path escapes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

MANIFEST_NAME = "MANIFEST.sha256"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
DRIVE_RE = re.compile(r"^[A-Za-z]:")
IGNORED_DIRS = {"__pycache__", ".git"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}


def validate_rel_path(raw: str) -> str | None:
    """Return error reason if raw is unsafe/malformed, else None."""
    if not raw:
        return "empty path"
    if "\x00" in raw or "\r" in raw or "\n" in raw:
        return "control character in path"
    if raw != raw.strip():
        return "leading or trailing whitespace in path"
    if "\\" in raw:
        return "backslash not allowed in manifest path"
    if raw.startswith("/") or DRIVE_RE.match(raw):
        return "absolute or drive-prefixed path not allowed"
    parts = raw.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return "empty or dot/parent path segment not allowed"
    if raw == MANIFEST_NAME:
        return "manifest must not list itself"
    return None


def _is_symlink_path(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return path.is_symlink()
    return stat.S_ISLNK(st.st_mode)


def collect_files(target: Path) -> tuple[list[str], list[str]]:
    """Collect sorted POSIX relative file paths under target; return (files, errors)."""
    files: list[str] = []
    errors: list[str] = []
    if _is_symlink_path(target):
        return files, ["target folder itself is a symlink"]
    for dirpath, dirnames, filenames in os.walk(target, topdown=True, followlinks=False):
        current = Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if dname in IGNORED_DIRS:
                continue
            full_dir = current / dname
            if _is_symlink_path(full_dir):
                rel = full_dir.relative_to(target).as_posix()
                errors.append(f"symlink directory refused: {rel}")
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs
        for fname in sorted(filenames):
            full_file = current / fname
            rel = full_file.relative_to(target).as_posix()
            if rel == MANIFEST_NAME or Path(fname).suffix.lower() in IGNORED_SUFFIXES:
                continue
            if _is_symlink_path(full_file):
                errors.append(f"symlink file refused: {rel}")
                continue
            try:
                st = os.lstat(full_file)
            except OSError as exc:
                errors.append(f"cannot stat {rel}: {exc}")
                continue
            if not stat.S_ISREG(st.st_mode):
                errors.append(f"non-regular file refused: {rel}")
                continue
            files.append(rel)
    return sorted(files), errors


def sha256_file(path: Path) -> str:
    """Compute lowercase SHA-256 hex digest over raw bytes."""
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def build_manifest_text(target: Path) -> tuple[str, list[str], list[str]]:
    """Build manifest content; return (content, rel_files, errors)."""
    files, errors = collect_files(target)
    if errors:
        return "", files, errors
    lines = [f"{sha256_file(target / rel)}  {rel}" for rel in files]
    content = ("\n".join(lines) + "\n") if lines else ""
    return content, files, []


def write_manifest(target: Path) -> tuple[bool, int, list[str]]:
    """Write MANIFEST.sha256 in target folder with LF line endings."""
    content, files, errors = build_manifest_text(target)
    if errors:
        return False, 0, errors
    manifest_path = target / MANIFEST_NAME
    if _is_symlink_path(manifest_path):
        return False, 0, [f"refusing to write symlinked {MANIFEST_NAME}"]
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    return True, len(files), []


def check_manifest(target: Path) -> tuple[bool, int, list[str]]:
    """Verify MANIFEST.sha256 in target folder; return (ok, checked_count, problems)."""
    manifest_path = target / MANIFEST_NAME
    problems: list[str] = []
    if _is_symlink_path(manifest_path):
        return False, 0, [f"{MANIFEST_NAME} is a symlink"]
    if not manifest_path.is_file():
        return False, 0, [f"missing {MANIFEST_NAME}"]
    raw_bytes = manifest_path.read_bytes()
    if b"\r\n" in raw_bytes:
        problems.append(f"{MANIFEST_NAME} contains CRLF line endings")
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return False, 0, problems + [f"{MANIFEST_NAME} is not valid UTF-8"]
    if text and not text.endswith("\n"):
        problems.append(f"{MANIFEST_NAME} missing trailing LF")

    entries: dict[str, str] = {}
    listed_order: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line:
            problems.append(f"line {lineno}: empty line in {MANIFEST_NAME}")
            continue
        if "  " not in line:
            problems.append(f"line {lineno}: expected two-space separator '<sha256>  <path>'")
            continue
        digest, rel = line.split("  ", 1)
        if not HEX64_RE.fullmatch(digest):
            problems.append(f"line {lineno}: invalid 64-char lowercase hex digest")
            continue
        bad_path = validate_rel_path(rel)
        if bad_path:
            problems.append(f"line {lineno}: {bad_path} ({rel!r})")
            continue
        if rel in entries:
            problems.append(f"line {lineno}: duplicate entry {rel}")
            continue
        entries[rel] = digest
        listed_order.append(rel)

    if listed_order != sorted(listed_order):
        problems.append(f"{MANIFEST_NAME} entries are not sorted")

    actual_files, fs_errors = collect_files(target)
    problems.extend(fs_errors)
    actual_set = set(actual_files)
    listed_set = set(entries)

    for rel in sorted(listed_set - actual_set):
        problems.append(f"missing listed file: {rel}")
    for rel in sorted(actual_set - listed_set):
        problems.append(f"unlisted file: {rel}")
    for rel in sorted(actual_set & listed_set):
        actual_digest = sha256_file(target / rel)
        if actual_digest != entries[rel]:
            problems.append(f"sha256 mismatch: {rel}")

    return not problems, len(entries), problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or verify MANIFEST.sha256 over raw bytes.")
    parser.add_argument("path", nargs="?", default=None, help="Target directory (default: current directory)")
    parser.add_argument("--dir", dest="dir_flag", default=None, help="Target directory (overrides positional)")
    parser.add_argument("--check", action="store_true", help="Verify MANIFEST.sha256 against files on disk")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON output")
    args = parser.parse_args(argv)

    raw_dir = args.dir_flag if args.dir_flag is not None else (args.path if args.path is not None else ".")
    target = Path(raw_dir).resolve()
    if not target.exists() or not target.is_dir():
        msg = f"error: target directory does not exist: {raw_dir}"
        if args.as_json:
            print(json.dumps({"ok": False, "error": msg}))
        else:
            print(msg, file=sys.stderr)
        return 2

    if args.check:
        ok, count, problems = check_manifest(target)
        payload = {"ok": ok, "mode": "check", "files": count, "problems": problems}
        if args.as_json:
            print(json.dumps(payload, indent=2))
        elif ok:
            print(f"manifest OK: {count} file(s)")
        else:
            print(f"manifest FAIL: {len(problems)} problem(s)")
            for item in problems:
                print(f"  - {item}")
        return 0 if ok else 1

    ok, count, errors = write_manifest(target)
    payload = {"ok": ok, "mode": "write", "files": count, "problems": errors}
    if args.as_json:
        print(json.dumps(payload, indent=2))
    elif ok:
        print(f"manifest wrote {count} file(s)")
    else:
        print(f"manifest write FAIL: {len(errors)} problem(s)")
        for item in errors:
            print(f"  - {item}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
