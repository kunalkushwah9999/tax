"""Generate or verify MANIFEST.sha256 for ITRFORM_SELECT_FY2526 (LF, 2-space format)."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys


PACK_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = PACK_DIR / "MANIFEST.sha256"
IGNORE_NAMES = {"MANIFEST.sha256", ".DS_Store"}


def _collect_entries() -> list[tuple[str, str]]:
    """Collect sorted (sha256, posix_relpath) pairs across the rulepack."""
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
    """Write deterministic LF-only MANIFEST.sha256 and return entry count."""
    rows = _collect_entries()
    content = "".join(f"{digest}  {rel}\n" for digest, rel in rows)
    MANIFEST_PATH.write_bytes(content.encode("utf-8"))
    return len(rows)


def check_manifest() -> tuple[bool, list[str]]:
    """Verify MANIFEST.sha256 in both directions against files on disk."""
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
        errors.append(f"Listed in manifest but missing on disk: {missing_on_disk}")
    if unlisted_on_disk:
        errors.append(f"Present on disk but missing from manifest: {unlisted_on_disk}")
    for rel in sorted(set(listed.keys()) & set(actual.keys())):
        if listed[rel] != actual[rel]:
            errors.append(f"Checksum mismatch: {rel}")
    return len(errors) == 0, errors


def main() -> int:
    """CLI entrypoint for writing or verifying MANIFEST.sha256."""
    if "--check" in sys.argv[1:]:
        ok, errs = check_manifest()
        if ok:
            print(f"MANIFEST OK ({len(_collect_entries())} files)")
            return 0
        for e in errs:
            print(f"MANIFEST ERROR: {e}", file=sys.stderr)
        return 1
    count = write_manifest()
    print(f"Wrote MANIFEST.sha256 ({count} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
