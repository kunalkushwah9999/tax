"""Write or check app/MANIFEST.sha256: one line per file of the slice (everything under app/ and contrib/DEV-06/ except the manifest itself),
`<sha256> <size> <path>`, sorted by path, paths relative to the repo root. Usage: python3 -I app/tools/make_manifest.py [--check]
Format note: the exact ICI_0_1 manifest format could not be read (repo unreachable); this is the stated rule "sha256 + size of every file"."""
import hashlib, pathlib, sys

sys.dont_write_bytecode = True
APP = pathlib.Path(__file__).resolve().parent.parent
ROOT = APP.parent
MANIFEST = APP / "MANIFEST.sha256"


def lines():
    out = []
    for base in (APP, ROOT / "contrib" / "DEV-06"):
        for p in sorted(base.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts or p == MANIFEST:
                continue
            if p.is_symlink():
                raise SystemExit("symlink not allowed: %s" % p)
            data = p.read_bytes()
            out.append("%s %d %s" % (hashlib.sha256(data).hexdigest(), len(data), p.relative_to(ROOT).as_posix()))
    return sorted(out, key=lambda ln: ln.split(" ", 2)[2])


if __name__ == "__main__":
    text = "\n".join(lines()) + "\n"
    if "--check" in sys.argv:
        ok = MANIFEST.is_file() and MANIFEST.read_text(encoding="utf-8") == text
        print("manifest OK" if ok else "manifest STALE or missing")
        sys.exit(0 if ok else 1)
    MANIFEST.write_text(text, encoding="utf-8")
    print("manifest written: %d files" % text.count("\n"))
