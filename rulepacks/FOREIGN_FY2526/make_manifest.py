"""Generate MANIFEST.sha256 for FOREIGN_FY2526."""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys

PACK_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = PACK_DIR / "MANIFEST.sha256"


def main() -> int:
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(PACK_DIR).as_posix()}" for p in sorted(PACK_DIR.rglob("*")) if p.is_file() and p.name != "MANIFEST.sha256" and "__pycache__" not in p.parts]
    if "--check" in sys.argv:
        return 0 if (MANIFEST_PATH.is_file() and MANIFEST_PATH.read_text(encoding="utf-8").splitlines() == lines) else 1
    MANIFEST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote MANIFEST.sha256: {len(lines)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
