"""Generate and check MANIFEST.sha256 for Z3 team/ files (excludes baseline files, stdlib)."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
Z3_FILES = (
    "ADR-014_stack-decision.md",
    "DECISIONS.md",
    "DESIGN.md",
    "DOC_HYGIENE.patch",
    "GAPS.md",
    "SPEC.md",
    "check_mutations.py",
    "make_manifest.py",
    "test_team_docs.py",
    "verify_team_docs.py",
)


def write_manifest(root: Path = HERE) -> int:
    lines = []
    for rel in sorted(Z3_FILES):
        p = root / rel
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{digest}  {rel}")
    (root / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(lines)


def check_manifest(root: Path = HERE) -> tuple[bool, int, list[str]]:
    mpath = root / "MANIFEST.sha256"
    if not mpath.is_file():
        return False, 0, ["missing MANIFEST.sha256"]
    raw = mpath.read_bytes()
    if b"\r" in raw:
        return False, 0, ["MANIFEST.sha256 contains CR bytes"]
    lines = [ln for ln in raw.decode("utf-8").splitlines() if ln]
    listed: dict[str, str] = {}
    issues: list[str] = []
    for idx, ln in enumerate(lines, start=1):
        parts = ln.split("  ")
        if len(parts) != 2 or len(parts[0]) != 64:
            issues.append(f"line {idx}: malformed entry")
            continue
        digest, rel = parts
        if rel in listed:
            issues.append(f"duplicate entry: {rel}")
            continue
        listed[rel] = digest
        fpath = root / rel
        if not fpath.is_file():
            issues.append(f"missing file: {rel}")
        elif hashlib.sha256(fpath.read_bytes()).hexdigest() != digest:
            issues.append(f"sha256 mismatch: {rel}")
    expected_set = set(Z3_FILES)
    for u in sorted(expected_set - set(listed)):
        issues.append(f"unlisted Z3 file: {u}")
    for e in sorted(set(listed) - expected_set):
        issues.append(f"unexpected file in Z3 manifest: {e}")
    if lines != sorted(lines, key=lambda ln: ln.split("  ")[-1]):
        issues.append("manifest entries not sorted")
    return len(issues) == 0, len(listed), issues


def main() -> int:
    ap = argparse.ArgumentParser(description="Write or verify Z3 team/MANIFEST.sha256")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        ok, count, issues = check_manifest(HERE)
        if not ok:
            print("manifest FAIL:", "; ".join(issues))
            return 1
        print(f"manifest OK: {count} file(s)")
        return 0
    count = write_manifest(HERE)
    print(f"manifest wrote {count} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
