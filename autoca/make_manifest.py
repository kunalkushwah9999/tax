"""SHA-256 manifest builder & strict both-ways verifier for autoca/ (excludes compiled binary & transient DB)."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys

AUTOCA_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = AUTOCA_DIR / "MANIFEST.sha256"
IGNORE_NAMES = {"MANIFEST.sha256", "tax_engine", "tax_engine_asan", ".gitignore"}
IGNORE_PARTS = {"__pycache__", "data"}


def _iter_files() -> list[Path]:
    out: list[Path] = []
    for p in sorted(AUTOCA_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = set(p.relative_to(AUTOCA_DIR).parts)
        if rel_parts & IGNORE_PARTS:
            continue
        if p.name in IGNORE_NAMES or p.suffix in (".pyc", ".db", ".db-wal", ".db-shm"):
            continue
        out.append(p)
    return out


def write_manifest() -> int:
    files = _iter_files()
    lines = []
    for f in files:
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        rel = f.relative_to(AUTOCA_DIR).as_posix()
        lines.append(f"{digest}  {rel}")
    with MANIFEST_PATH.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"manifest wrote {len(files)} file(s)")
    return 0


def check_manifest() -> int:
    if not MANIFEST_PATH.is_file():
        print("manifest FAIL: missing MANIFEST.sha256", file=sys.stderr)
        return 1
    expected: dict[str, str] = {}
    for ln in MANIFEST_PATH.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        digest, rel = ln.split("  ", 1)
        expected[rel] = digest
    actual_files = {p.relative_to(AUTOCA_DIR).as_posix(): p for p in _iter_files()}
    issues: list[str] = []
    for rel, dig in expected.items():
        if rel not in actual_files:
            issues.append(f"missing: {rel}")
        elif hashlib.sha256(actual_files[rel].read_bytes()).hexdigest() != dig:
            issues.append(f"mismatch: {rel}")
    for rel in sorted(set(actual_files) - set(expected)):
        issues.append(f"unlisted: {rel}")
    if issues:
        print("manifest FAIL:\n  " + "\n  ".join(issues), file=sys.stderr)
        return 1
    print(f"manifest OK: {len(expected)} file(s)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    return check_manifest() if args.check else write_manifest()


if __name__ == "__main__":
    raise SystemExit(main())
