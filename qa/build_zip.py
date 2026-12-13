#!/usr/bin/env python3
"""Build a deterministic DEV-09 delivery zip and qa/MANIFEST.sha256. Standard library only.

usage: python3 -I -B qa/build_zip.py --name DEV-09_QA_S2_r1 --out OUTDIR [--root REPO_ROOT]

Takes every file in the DEV-09 namespace under --root. Zips are cumulative: a later slice
contains the earlier ones. Manifest line: "<sha256> <size> <repo-relative path>".
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

NAMESPACE = ("qa", ".github/workflows", "contrib/DEV-09")
MANIFEST = "qa/MANIFEST.sha256"
SKIP_PARTS = {"__pycache__", ".git"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".class", ".zip"}


def files_in_namespace(root: Path) -> list[str]:
    found: list[str] = []
    for prefix in NAMESPACE:
        base = root / prefix
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                raise SystemExit(f"symlink not allowed in a delivery: {rel}")
            if not path.is_file() or rel == MANIFEST:
                continue
            if SKIP_PARTS & set(path.relative_to(root).parts) or path.suffix in SKIP_SUFFIXES:
                continue
            found.append(rel)
    return sorted(found)


def write_manifest(root: Path, files: list[str]) -> None:
    lines = []
    for rel in files:
        data = (root / rel).read_bytes()
        lines.append(f"{hashlib.sha256(data).hexdigest()} {len(data)} {rel}\n")
    (root / MANIFEST).write_bytes("".join(lines).encode("utf-8"))


def write_zip(root: Path, files: list[str], target: Path) -> None:
    with zipfile.ZipFile(target, "w") as archive:
        for rel in sorted(files + [MANIFEST]):
            info = zipfile.ZipInfo(rel, date_time=(2026, 12, 11, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (root / rel).read_bytes())


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", required=True, help="zip name without .zip")
    parser.add_argument("--out", required=True)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    files = files_in_namespace(root)
    write_manifest(root, files)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{args.name}.zip"
    write_zip(root, files, target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print(f"{target.name}: {len(files) + 1} files, {target.stat().st_size} bytes, sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
