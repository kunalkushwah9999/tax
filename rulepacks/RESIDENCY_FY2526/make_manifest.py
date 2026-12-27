"""Generate MANIFEST.sha256 for RESIDENCY_FY2526."""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys

PACK_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = PACK_DIR / "MANIFEST.sha256"


def _entries() -> list[str]:
    out = []
    for p in sorted(PACK_DIR.rglob("*")):
        if not p.is_file() or p.name == "MANIFEST.sha256" or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(PACK_DIR).as_posix()
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        out.append(f"{h}  {rel}")
    return out


def main() -> int:
    lines = _entries()
    if "--check" in sys.argv:
        cur = MANIFEST_PATH.read_text(encoding="utf-8").splitlines() if MANIFEST_PATH.is_file() else []
        if cur != lines:
            print("MANIFEST MISMATCH", file=sys.stderr)
            return 1
        print(f"manifest OK: {len(lines)} file(s)")
        return 0
    MANIFEST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote MANIFEST.sha256: {len(lines)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
