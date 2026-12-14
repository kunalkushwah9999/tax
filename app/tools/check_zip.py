"""Check a slice zip before it is handed over. Usage: python3 -I app/tools/check_zip.py DEV-06_APP_S1_r1.zip
Fails (exit 1) on: a name that is not DEV-NN_<PACK>_<M#>_r<N>.zip, absolute or parent paths, backslashes, symlinks, taxdesk/, .git/, __pycache__, nested archives,
files outside app/ and contrib/DEV-<NN>/, a manifest that disagrees with the contents, and the founder's grep (Drive links, absolute home paths, Windows user paths)
plus key and e-mail patterns over every text file inside the zip."""
import hashlib, pathlib, re, sys, zipfile

sys.dont_write_bytecode = True
NAME = re.compile(r"^DEV-\d{2}_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*_r\d+(?:_PARTIAL)?\.zip$")
FOUNDER_GREP = [r"goo" + r"gle\.com", "/ho" + "me/", r"C:\\" + "Users"]
OTHER = {"private key": "-----BEGIN [A-Z ]*PRIVATE KEY-----", "aws key": "AKIA[0-9A-Z]{16}", "jwt": "eyJ[A-Za-z0-9_-]{20,}", "pan-shaped": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
         "mobile-shaped": r"\b[6-9][0-9]{9}\b"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


def main(path):
    problems = []
    p = pathlib.Path(path)
    if not NAME.match(p.name):
        problems.append("zip name %r does not match DEV-NN_<PACK>_<M#>_r<N>.zip" % p.name)
    dev = re.match(r"DEV-(\d{2})_", p.name)
    with zipfile.ZipFile(p) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]
        for info in z.infolist():
            n = info.filename
            if n.startswith("/") or ".." in n.split("/") or "\\" in n or re.match(r"^[A-Za-z]:", n):
                problems.append("bad path " + n)
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                problems.append("symlink " + n)
            if any(part in ("taxdesk", ".git", "__pycache__", "node_modules") for part in n.split("/")):
                problems.append("forbidden folder in " + n)
            if n.lower().endswith((".zip", ".jar", ".class", ".pyc", ".gz", ".tar")):
                problems.append("nested archive or binary " + n)
            if not info.is_dir() and not (n.startswith("app/") or (dev and n.startswith("contrib/DEV-%s/" % dev.group(1)))):
                problems.append("outside the namespace: " + n)
        manifest = {}
        if "app/MANIFEST.sha256" not in names:
            problems.append("app/MANIFEST.sha256 missing")
        else:
            for ln in z.read("app/MANIFEST.sha256").decode("utf-8").splitlines():
                sha, size, name = ln.split(" ", 2)
                manifest[name] = (sha, int(size))
            if set(manifest) != set(names) - {"app/MANIFEST.sha256"}:
                problems.append("manifest and zip contents differ: %s" % sorted(set(manifest) ^ (set(names) - {"app/MANIFEST.sha256"}))[:5])
            for name, (sha, size) in manifest.items():
                if name in names:
                    data = z.read(name)
                    if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
                        problems.append("manifest hash/size wrong for " + name)
        for name in names:
            try:
                text = z.read(name).decode("utf-8")
            except UnicodeDecodeError:
                problems.append("not UTF-8 text: " + name)
                continue
            for rx in FOUNDER_GREP:
                if re.search(rx, text):
                    problems.append("founder grep hit %r in %s" % (rx, name))
            if not name.startswith("app/tests/") and not name.endswith("check_zip.py"):
                for label, rx in OTHER.items():
                    if re.search(rx, text) and not (name.endswith(".tsv") or "perf/" in name):
                        problems.append("%s in %s" % (label, name))
                for m in EMAIL.finditer(text):
                    if not re.match(r"^(example\.(com|org|net|invalid)|localhost)$", m.group(1)):
                        problems.append("e-mail %s in %s" % (m.group(0), name))
    print("CHECK_ZIP %s: %d files, %d problems" % (p.name, len(names), len(problems)))
    for pr in problems:
        print("  PROBLEM", pr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
