"""Generate/verify integration/assurance/MANIFEST.sha256 (stdlib only)."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "MANIFEST.sha256"


def build_lines() -> list[str]:
    files = sorted(
        p for p in ROOT.rglob("*")
        if p.is_file() and p != MANIFEST and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
    )
    return [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}" for p in files]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    lines = build_lines()
    expected = "\n".join(lines) + "\n"
    if args.check:
        if not MANIFEST.is_file():
            print("MANIFEST.sha256 missing")
            return 1
        actual = MANIFEST.read_text(encoding="utf-8")
        if actual != expected:
            print("MANIFEST.sha256 mismatch")
            return 1
        print(f"assurance manifest OK: {len(lines)} files")
        return 0
    MANIFEST.write_text(expected, encoding="utf-8", newline="\n")
    print(f"assurance manifest wrote {len(lines)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
