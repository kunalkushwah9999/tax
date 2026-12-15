"""Generate or verify MANIFEST.sha256 for COMPUTE_RESULT_V1 (stdlib only)."""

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
                raise ValueError(f"Symlink not allowed in pack: {fp}")
            rel = fp.relative_to(root).as_posix()
            rel_paths.append(rel)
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
    """Compute sorted manifest lines for all files inside root."""
    return [f"{_sha256_file(root / rel)}  {rel}" for rel in _iter_files(root)]


def write_manifest(root: Path = PACK_DIR) -> int:
    """Write MANIFEST.sha256 with LF endings and return file count."""
    lines = build_manifest(root)
    out = root / MANIFEST_NAME
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(lines)


def check_manifest(root: Path = PACK_DIR) -> tuple[bool, list[str]]:
    """Verify MANIFEST.sha256 exactly matches files inside root."""
    mpath = root / MANIFEST_NAME
    if not mpath.exists():
        return False, [f"Missing {MANIFEST_NAME}"]
    raw_lines = mpath.read_text(encoding="utf-8").splitlines()
    expected = build_manifest(root)
    if raw_lines != expected:
        exp_set = set(expected)
        got_set = set(raw_lines)
        diffs = [f"extra/mismatch: {x}" for x in sorted(got_set - exp_set)]
        diffs.extend(f"missing/mismatch: {x}" for x in sorted(exp_set - got_set))
        return False, diffs
    return True, []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or verify COMPUTE_RESULT_V1 manifest.")
    parser.add_argument("--check", action="store_true", help="Verify MANIFEST.sha256 without writing.")
    args = parser.parse_args(argv)
    if args.check:
        ok, diffs = check_manifest(PACK_DIR)
        if not ok:
            for d in diffs:
                print(d, file=sys.stderr)
            return 1
        count = len(build_manifest(PACK_DIR))
        print(f"manifest OK: {count} file(s)")
        return 0
    count = write_manifest(PACK_DIR)
    print(f"wrote {MANIFEST_NAME}: {count} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
