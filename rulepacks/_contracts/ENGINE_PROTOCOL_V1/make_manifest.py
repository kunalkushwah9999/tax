"""Generate or verify MANIFEST.sha256 for ENGINE_PROTOCOL_V1 (stdlib only)."""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
MANIFEST_NAME = "MANIFEST.sha256"
READ_CHUNK_BYTES = 65536
EXCLUDED_DIRS = {"__pycache__", ".git", ".pytest_cache", ".mypy_cache"}
EXCLUDED_FILES = {MANIFEST_NAME, ".DS_Store"}


def _iter_files(root: Path) -> list[str]:
    rel_paths: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        cur = Path(dirpath)
        for name in sorted(filenames):
            if name in EXCLUDED_FILES or name.endswith(".pyc"):
                continue
            fp = cur / name
            if fp.is_symlink():
                raise ValueError(f"Symlink not allowed: {fp}")
            rel_paths.append(fp.relative_to(root).as_posix())
    return sorted(rel_paths)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(READ_CHUNK_BYTES)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path = PACK_DIR) -> list[str]:
    return [f"{_sha256_file(root / rel)}  {rel}" for rel in _iter_files(root)]


def write_manifest(root: Path = PACK_DIR) -> int:
    lines = build_manifest(root)
    (root / MANIFEST_NAME).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(lines)


def check_manifest(root: Path = PACK_DIR) -> tuple[bool, list[str]]:
    mpath = root / MANIFEST_NAME
    if not mpath.exists():
        return False, [f"Missing {MANIFEST_NAME}"]
    raw = mpath.read_text(encoding="utf-8").splitlines()
    exp = build_manifest(root)
    if raw != exp:
        diffs = [f"extra/mismatch: {x}" for x in sorted(set(raw) - set(exp))]
        diffs.extend(f"missing/mismatch: {x}" for x in sorted(set(exp) - set(raw)))
        return False, diffs
    return True, []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or verify ENGINE_PROTOCOL_V1 manifest.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.check:
        ok, diffs = check_manifest(PACK_DIR)
        if not ok:
            for d in diffs:
                print(d, file=sys.stderr)
            return 1
        print(f"manifest OK: {len(build_manifest(PACK_DIR))} file(s)")
        return 0
    print(f"wrote {MANIFEST_NAME}: {write_manifest(PACK_DIR)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
