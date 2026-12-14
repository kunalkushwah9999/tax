#!/usr/bin/env python3
"""make_manifest.py - write or verify docs/security/MANIFEST.sha256.

DEV-07, slice S1.  Python 3 standard library only.
    python3 -I docs/security/tools/make_manifest.py --root . --write
    python3 -I docs/security/tools/make_manifest.py --root . --verify

Line format (decision D07-008: the ICI_0_1 manifest could not be read, so this is a best guess):
    <sha256>  <size_in_bytes>  <path relative to the repo root, forward slashes>
Lines starting with '#' are comments.  The manifest lists every file under the DEV-07 folders
except itself.  --verify also fails on files that exist but are not listed (for example a stray
__pycache__ folder), on symlinks, and on listed files that are missing or changed.
Exit codes: 0 = ok, 1 = mismatch, 2 = usage or input error.
"""

import argparse
import hashlib
import os
import re
import sys

MANIFEST_REL = "docs/security/MANIFEST.sha256"
FOLDERS = ("docs/security", "contrib/DEV-07")
MAX_FILE = 20000000
_LINE_RE = re.compile(r"([0-9a-f]{64})  ([0-9]{1,12})  (\S.*)")


def _safe_rel(rel):
    if not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
        return False
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    if re.match(r"^[A-Za-z]:", rel):
        return False
    return True


def collect(root):
    """Return (rel_paths, problems) for every file under the DEV-07 folders."""
    rels = []
    problems = []
    for folder in FOLDERS:
        base = os.path.join(root, folder)
        if not os.path.isdir(base):
            problems.append("missing folder %s" % folder)
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames.sort()
            for d in list(dirnames):
                if os.path.islink(os.path.join(dirpath, d)):
                    problems.append("symlinked directory %s" % os.path.relpath(os.path.join(dirpath, d), root))
                    dirnames.remove(d)
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, root).replace(os.sep, "/")
                if os.path.islink(full):
                    problems.append("symlink %s" % rel)
                    continue
                if rel == MANIFEST_REL:
                    continue
                rels.append(rel)
    return sorted(rels), problems


def digest(path):
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1 << 16)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_FILE:
                raise ValueError("file larger than %d bytes" % MAX_FILE)
            h.update(chunk)
    return h.hexdigest(), size


def render(root):
    rels, problems = collect(root)
    if problems:
        raise ValueError("; ".join(problems))
    lines = ["# sha256  size_bytes  path (relative to the repo root); DEV-07 S1; the manifest does not list itself"]
    for rel in rels:
        if not _safe_rel(rel):
            raise ValueError("unsafe path %r" % rel)
        sha, size = digest(os.path.join(root, rel))
        lines.append("%s  %d  %s" % (sha, size, rel))
    return "\n".join(lines) + "\n"


def parse(text):
    """Return ({rel: (sha, size)}, problems)."""
    out = {}
    problems = []
    for i, line in enumerate(text.split("\n"), 1):
        if not line.strip() or line.startswith("#"):
            continue
        m = _LINE_RE.fullmatch(line)
        if not m:
            problems.append("line %d is not '<sha256>  <size>  <path>'" % i)
            continue
        rel = m.group(3)
        if not _safe_rel(rel):
            problems.append("line %d has an unsafe path" % i)
            continue
        if rel in out:
            problems.append("line %d repeats %s" % (i, rel))
            continue
        out[rel] = (m.group(1), int(m.group(2)))
    return out, problems


def verify(root):
    """Return a list of problems (empty means the manifest matches the tree)."""
    mpath = os.path.join(root, MANIFEST_REL)
    try:
        with open(mpath, "rb") as f:
            text = f.read(5000000).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return ["manifest %s cannot be read" % MANIFEST_REL]
    listed, problems = parse(text)
    rels, coll_problems = collect(root)
    problems.extend(coll_problems)
    for rel in rels:
        if rel not in listed:
            problems.append("file not in manifest: %s" % rel)
    for rel, (sha, size) in sorted(listed.items()):
        full = os.path.join(root, rel)
        if not os.path.isfile(full) or os.path.islink(full):
            problems.append("listed file is missing: %s" % rel)
            continue
        try:
            got_sha, got_size = digest(full)
        except (OSError, ValueError):
            problems.append("cannot read %s" % rel)
            continue
        if got_size != size:
            problems.append("size differs: %s (manifest %d, now %d)" % (rel, size, got_size))
        elif got_sha != sha:
            problems.append("sha256 differs: %s" % rel)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write or verify the DEV-07 manifest")
    ap.add_argument("--root", default=".", help="repo root (default: current folder)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    if args.write:
        try:
            text = render(root)
        except (OSError, ValueError) as exc:
            print("MF-E-INPUT %s" % exc)
            return 2
        with open(os.path.join(root, MANIFEST_REL), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("manifest written: %d files" % (text.count("\n") - 1))
        return 0
    problems = verify(root)
    for p in problems:
        print("MISMATCH %s" % p)
    print("RESULT: %s (%d problems)" % ("OK" if not problems else "FAIL", len(problems)))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
