"""Generate or verify MANIFEST.sha256 for CG_PROPERTY_FY2526 (stdlib only)."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import sys

CHUNK_BYTES = 65536

PACK_DIR = Path(__file__).resolve().parent
MANIFEST_NAME = "MANIFEST.sha256"
EXCLUDED_DIRS = {"__pycache__", ".git", ".pytest_cache", ".mypy_cache"}
EXCLUDED_FILES = {MANIFEST_NAME, ".DS_Store"}


def _iter_files(root: Path) -> list[str]:
    rels: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        cur = Path(dirpath)
        for name in sorted(filenames):
            if name in EXCLUDED_FILES or name.endswith(".pyc"):
                continue
            fp = cur / name
            if fp.is_symlink():
                raise ValueError(f"Symlink forbidden: {fp}")
            rels.append(fp.relative_to(root).as_posix())
    return sorted(rels)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK_BYTES), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path = PACK_DIR) -> list[str]:
    return [f"{_sha256(root / rel)}  {rel}" for rel in _iter_files(root)]


def write_manifest(root: Path = PACK_DIR) -> int:
    lines = build_manifest(root)
    (root / MANIFEST_NAME).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(lines)


def check_manifest(root: Path = PACK_DIR) -> tuple[bool, list[str]]:
    mp = root / MANIFEST_NAME
    if not mp.exists():
        return False, [f"Missing {MANIFEST_NAME}"]
    raw = mp.read_text(encoding="utf-8").splitlines()
    exp = build_manifest(root)
    if raw != exp:
        diffs = [f"extra/mismatch: {x}" for x in sorted(set(raw) - set(exp))]
        diffs.extend(f"missing/mismatch: {x}" for x in sorted(set(exp) - set(raw)))
        return False, diffs
    return True, []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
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
