"""Writes or verifies MANIFEST.sha256 for RETURN_INPUT_V1 (two spaces, raw bytes, LF)."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import sys

HERE = Path(__file__).resolve().parent
MANIFEST_NAME = "MANIFEST.sha256"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
DRIVE_RE = re.compile(r"^[A-Za-z]:")
READ_CHUNK_BYTES = 65536
IGNORED_DIRS = {"__pycache__", ".git"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}


def _is_symlink(path: Path) -> bool:
    try:
        return stat.S_ISLNK(os.lstat(path).st_mode)
    except OSError:
        return path.is_symlink()


def _collect(root: Path) -> list[str]:
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        cur = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and not _is_symlink(cur / d))
        for fname in sorted(filenames):
            full = cur / fname
            rel = full.relative_to(root).as_posix()
            if rel == MANIFEST_NAME or Path(fname).suffix.lower() in IGNORED_SUFFIXES:
                continue
            if _is_symlink(full):
                raise ValueError(f"symlink refused: {rel}")
            files.append(rel)
    return sorted(files)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(READ_CHUNK_BYTES):
            h.update(chunk)
    return h.hexdigest()


def check_manifest(root: Path = HERE) -> list[str]:
    manifest = root / MANIFEST_NAME
    if _is_symlink(manifest) or not manifest.is_file():
        return [f"missing or symlinked {MANIFEST_NAME}"]
    raw = manifest.read_bytes()
    if b"\r\n" in raw:
        return [f"{MANIFEST_NAME} has CRLF line endings"]
    text = raw.decode("utf-8")
    listed: dict[str, str] = {}
    order: list[str] = []
    problems: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if "  " not in line:
            problems.append(f"line {lineno}: missing two-space separator")
            continue
        digest, rel = line.split("  ", 1)
        if not HEX64_RE.fullmatch(digest):
            problems.append(f"line {lineno}: invalid sha256 hex")
            continue
        if "\\" in rel or rel.startswith("/") or DRIVE_RE.match(rel) or ".." in rel.split("/") or rel == MANIFEST_NAME:
            problems.append(f"line {lineno}: unsafe path {rel!r}")
            continue
        if rel in listed:
            problems.append(f"line {lineno}: duplicate entry {rel}")
            continue
        listed[rel] = digest
        order.append(rel)
    if order != sorted(order):
        problems.append("manifest entries unsorted")
    actual = _collect(root)
    for rel in sorted(set(listed) - set(actual)):
        problems.append(f"missing file: {rel}")
    for rel in sorted(set(actual) - set(listed)):
        problems.append(f"unlisted file: {rel}")
    for rel in sorted(set(actual) & set(listed)):
        if _sha256(root / rel) != listed[rel]:
            problems.append(f"hash mismatch: {rel}")
    return problems


def write_manifest(root: Path = HERE) -> int:
    files = _collect(root)
    lines = [f"{_sha256(root / rel)}  {rel}" for rel in files]
    with open(root / MANIFEST_NAME, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(("\n".join(lines) + "\n") if lines else "")
    return len(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or check RETURN_INPUT_V1 MANIFEST.sha256.")
    parser.add_argument("--check", action="store_true", help="Verify manifest instead of writing")
    args = parser.parse_args(argv)
    if args.check:
        problems = check_manifest(HERE)
        if problems:
            for item in problems:
                print(f"FAIL: {item}")
            return 1
        print("manifest OK")
        return 0
    count = write_manifest(HERE)
    print(f"manifest wrote {count} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
