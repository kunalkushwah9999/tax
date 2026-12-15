"""Writers and checkers for MANIFEST.sha256 of rulepacks/DEDVIA_FY2526/.

Run:
  python3 -I make_manifest.py          # write MANIFEST.sha256
  python3 -I make_manifest.py --check  # verify MANIFEST.sha256
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
EXTRA = []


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


def check():
    mpath = os.path.join(HERE, "MANIFEST.sha256")
    if not os.path.exists(mpath):
        print("manifest missing:", mpath)
        return 1
    listed = {}
    with open(mpath, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                parts = line.rstrip("\n").split(" ", 2)
                if len(parts) != 3:
                    print("malformed manifest line:", line)
                    return 1
                digest, size, rel = parts
                listed[rel] = (digest, int(size))
    actual = collect()
    if sorted(listed) != actual:
        missing = sorted(set(actual) - set(listed))
        extra = sorted(set(listed) - set(actual))
        print("manifest file mismatch; missing=%s extra=%s" % (missing, extra))
        return 1
    for rel in actual:
        with open(os.path.join(ROOT, rel), "rb") as fh:
            data = fh.read()
        want_digest, want_size = listed[rel]
        if len(data) != want_size or hashlib.sha256(data).hexdigest() != want_digest:
            print("manifest hash/size mismatch:", rel)
            return 1
    print("manifest OK: %d file(s)" % len(actual))
    return 0


def main(argv=None):
    args = argv if argv is not None else sys.argv[1:]
    if "--check" in args:
        return check()
    lines = []
    for rel in collect():
        with open(os.path.join(ROOT, rel), "rb") as fh:
            data = fh.read()
        lines.append("%s %d %s" % (hashlib.sha256(data).hexdigest(), len(data), rel))
    with open(os.path.join(HERE, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("manifest: %d files" % len(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
