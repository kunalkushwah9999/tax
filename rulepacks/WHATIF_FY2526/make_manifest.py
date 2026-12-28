"""Generate or verify MANIFEST.sha256 for WHATIF_FY2526 (LF, 2-space local paths)."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys


PACK_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = PACK_DIR / "MANIFEST.sha256"
IGNORE_NAMES = {"MANIFEST.sha256", ".DS_Store"}


def _collect_entries() -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for path in sorted(PACK_DIR.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if path.name in IGNORE_NAMES:
            continue
        rel = path.relative_to(PACK_DIR).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append((digest, rel))
    rows.sort(key=lambda item: item[1])
    return rows


def write_manifest() -> int:
    rows = _collect_entries()
    content = "".join(f"{digest}  {rel}\n" for digest, rel in rows)
    MANIFEST_PATH.write_bytes(content.encode("utf-8"))
    return len(rows)


def check_manifest() -> tuple[bool, list[str]]:
    if not MANIFEST_PATH.exists():
        return False, ["MANIFEST.sha256 does not exist"]
    raw = MANIFEST_PATH.read_bytes()
    if b"\r" in raw:
        return False, ["MANIFEST.sha256 contains CR bytes"]
    lines = raw.decode("utf-8").splitlines()
    listed: dict[str, str] = {}
    errors: list[str] = []
    for idx, line in enumerate(lines, start=1):
        if "  " not in line:
            errors.append(f"Line {idx}: missing two-space separator")
            continue
        digest, rel = line.split("  ", 1)
        if len(digest) != 64:
            errors.append(f"Line {idx}: invalid sha256 length for {rel}")
        listed[rel] = digest

    actual = {rel: digest for digest, rel in _collect_entries()}
    missing_on_disk = sorted(set(listed.keys()) - set(actual.keys()))
    unlisted_on_disk = sorted(set(actual.keys()) - set(listed.keys()))
    if missing_on_disk:
        errors.append(f"Missing files on disk: {missing_on_disk}")
    if unlisted_on_disk:
        errors.append(f"Unlisted files on disk: {unlisted_on_disk}")
    for rel in sorted(set(listed.keys()) & set(actual.keys())):
        if listed[rel] != actual[rel]:
            errors.append(f"Hash mismatch: {rel}")
    return (len(errors) == 0), errors


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--check" in args:
        ok, errs = check_manifest()
        if ok:
            print(f"MANIFEST OK ({len(MANIFEST_PATH.read_text(encoding='utf-8').splitlines())} files)")
            return 0
        for e in errs:
            print(f"MANIFEST ERROR: {e}")
        return 1
    count = write_manifest()
    print(f"Wrote MANIFEST.sha256 ({count} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
