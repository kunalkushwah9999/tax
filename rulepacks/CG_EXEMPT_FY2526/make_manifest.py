"""Generate or verify MANIFEST.sha256 for CG_EXEMPT_FY2526 (LF, sorted)."""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys

PACK_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = PACK_DIR / "MANIFEST.sha256"
IGNORE_DIRS = {"__pycache__", ".pytest_cache"}
IGNORE_NAMES = {"MANIFEST.sha256"}


def _iter_files() -> list[Path]:
    files: list[Path] = []
    for p in PACK_DIR.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(PACK_DIR)
        if any(part in IGNORE_DIRS for part in rel.parts):
            continue
        if rel.name in IGNORE_NAMES or rel.suffix == ".pyc":
            continue
        files.append(p)
    files.sort(key=lambda x: x.relative_to(PACK_DIR).as_posix())
    return files


def _build_lines() -> list[str]:
    lines: list[str] = []
    for p in _iter_files():
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        rel = p.relative_to(PACK_DIR).as_posix()
        lines.append(f"{digest}  {rel}")
    return lines


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        if not MANIFEST_PATH.is_file():
            print("manifest missing", file=sys.stderr)
            return 1
        recorded = [line for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines() if line]
        current = _build_lines()
        rec_map = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in recorded}
        cur_map = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in current}
        missing = sorted(set(rec_map) - set(cur_map))
        extra = sorted(set(cur_map) - set(rec_map))
        mismatch = sorted(k for k in set(rec_map) & set(cur_map) if rec_map[k] != cur_map[k])
        if missing or extra or mismatch:
            print(f"manifest MISMATCH missing={missing} extra={extra} mismatch={mismatch}", file=sys.stderr)
            return 1
        print(f"manifest OK: {len(current)} file(s)")
        return 0

    lines = _build_lines()
    MANIFEST_PATH.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    print(f"wrote MANIFEST.sha256: {len(lines)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
