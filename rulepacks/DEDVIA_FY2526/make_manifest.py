"""Writes MANIFEST.sha256 for this slice.  Run from anywhere:  python3 -I make_manifest.py
One line per file: "<sha256> <size in bytes> <path relative to the repo root>", sorted by path, UTF-8, LF.
Covers every file of rulepacks/DEDVIA_FY2526/ (except MANIFEST.sha256 itself and __pycache__) plus
contrib/DEV-01/DEDVIA_FY2526_M1_REPORT.md and contrib/DEV-01/DEDVIA_FY2526_M1_HANDOFF.md.
The line format was assumed (the ICI_0_1 template was not readable); change the format string below if the lead's differs.
Recompute after the last edit of any file.
"""
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
EXTRA = ["contrib/DEV-01/DEDVIA_FY2526_M1_REPORT.md", "contrib/DEV-01/DEDVIA_FY2526_M1_HANDOFF.md"]


def collect():
    found = []
    for dirpath, dirnames, filenames in os.walk(HERE):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for name in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, "/")
            if rel != "rulepacks/DEDVIA_FY2526/MANIFEST.sha256" and not name.endswith(".pyc"):
                found.append(rel)
    found.extend(EXTRA)
    return sorted(found)


def main():
    lines = []
    for rel in collect():
        with open(os.path.join(ROOT, rel), "rb") as fh:
            data = fh.read()
        lines.append("%s %d %s" % (hashlib.sha256(data).hexdigest(), len(data), rel))
    with open(os.path.join(HERE, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("manifest: %d files" % len(lines))


if __name__ == "__main__":
    main()
