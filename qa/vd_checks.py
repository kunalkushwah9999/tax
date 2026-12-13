"""Structural checks for verify_delivery: manifests, namespaces, hand-over files, sealed tree."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from vd_core import Findings

SEAL_DEFAULT = "d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8"
NAME_RE = re.compile(r"^(DEV-0[1-9])_([A-Za-z0-9]+(?:_[A-Za-z0-9]+)*?)_([MS]\d+)_r(\d+)(_PARTIAL)?\.zip$")
DEV_RE = re.compile(r"^(DEV-0[1-9])(?=[_ .-]|$)")
MANIFEST_LINE = re.compile(r"^([0-9a-fA-F]{64})[ \t]+\*?(.+?)\s*$")
SIZE_PATH = re.compile(r"^(\d+)[ \t]+(.+)$")
MAX_UNLISTED_REPORTED = 20


# ---------- manifests ----------

@dataclass
class Entry:
    sha: str
    size: int | None
    path: str
    rest: str
    line: int


def parse_manifest(text: str):
    entries, errors = [], []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = MANIFEST_LINE.match(line)
        if not match:
            errors.append((number, "not '<sha256> [size] <path>'"))
            continue
        rest = match.group(2)
        sized = SIZE_PATH.match(rest)
        if sized:
            entries.append(Entry(match.group(1).lower(), int(sized.group(1)), sized.group(2).strip(), rest, number))
        else:
            entries.append(Entry(match.group(1).lower(), None, rest, rest, number))
    return entries, errors


def _bad_manifest_path(path: str) -> bool:
    return (path.startswith("/") or "\\" in path or ".." in path.split("/")
            or re.match(r"^[A-Za-z]:", path) is not None or "\x00" in path)


def _join(directory: str, path: str) -> str:
    return path if directory in ("", ".") else f"{directory}/{path}"


def check_manifests(root: Path, files: list, findings: Findings, strict: bool = True,
                    skip_prefixes: tuple = ()) -> None:
    """Check every MANIFEST.sha256 both ways. strict=True (zip): every file must be listed.
    strict=False (repo): unlisted files only count inside the folder of a manifest."""
    fileset = {f for f in files if not f.startswith(skip_prefixes)}
    manifests = sorted(f for f in fileset if PurePosixPath(f).name == "MANIFEST.sha256")
    if not manifests:
        if strict:
            findings.add("MANIFEST_MISSING", "", "no MANIFEST.sha256 in the delivery")
        return
    digests: dict = {}

    def sha_of(rel: str) -> str:
        if rel not in digests:
            digests[rel] = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        return digests[rel]

    covered: set = set()
    for manifest in manifests:
        directory = PurePosixPath(manifest).parent.as_posix()
        text = (root / manifest).read_bytes().decode("utf-8", errors="replace")
        entries, errors = parse_manifest(text)
        for number, why in errors:
            findings.add("MANIFEST_PARSE", manifest, why, number)
        for entry in entries:
            if _bad_manifest_path(entry.path) or _bad_manifest_path(entry.rest):
                findings.add("MANIFEST_BAD_PATH", manifest, entry.path[:80], entry.line)
                continue
            variants = [(entry.size, entry.path)] + ([(None, entry.rest)] if entry.size is not None else [])
            candidates = []
            for size, path in variants:
                for rel in (_join(directory, path), path):
                    if rel in fileset and (rel, size) not in candidates:
                        candidates.append((rel, size))
            if not candidates:
                findings.add("MANIFEST_ENTRY_MISSING", manifest, entry.path[:80], entry.line)
                continue
            chosen = next(((rel, size) for rel, size in candidates if sha_of(rel) == entry.sha), None)
            if chosen is None:
                findings.add("MANIFEST_HASH_MISMATCH", candidates[0][0], f"listed in {manifest} line {entry.line}")
                covered.add(candidates[0][0])
                continue
            covered.add(chosen[0])
            actual = (root / chosen[0]).stat().st_size
            if chosen[1] is not None and chosen[1] != actual:
                findings.add("MANIFEST_SIZE_MISMATCH", chosen[0], f"manifest says {chosen[1]}, file is {actual}")

    if strict:
        scope = [f for f in fileset]
    else:
        folders = {PurePosixPath(m).parent.as_posix() for m in manifests}
        scope = [f for f in fileset if any(_inside(f, d) and _nearest(f, folders) == d for d in folders)]
    unlisted = sorted(f for f in scope if f not in covered and PurePosixPath(f).name != "MANIFEST.sha256")
    severity = None if strict else "S3"  # in a zip an unlisted file is a blocker; in a repo it is housekeeping
    for rel in unlisted[:MAX_UNLISTED_REPORTED]:
        findings.add("MANIFEST_UNLISTED", rel, "", severity=severity)
    if len(unlisted) > MAX_UNLISTED_REPORTED:
        findings.add("MANIFEST_UNLISTED", "", f"{len(unlisted) - MAX_UNLISTED_REPORTED} more files not listed", severity=severity)


def _inside(rel: str, directory: str) -> bool:
    return directory in ("", ".") or rel.startswith(directory + "/")


def _nearest(rel: str, folders: set) -> str:
    best = ""
    for folder in folders:
        if _inside(rel, folder) and len(folder) >= len(best):
            best = folder if folder != "." else ""
    return best


# ---------- namespace and hand-over ----------

def dev_from_name(name: str) -> str | None:
    match = DEV_RE.match(name)
    return match.group(1) if match else None


def match_entry(entry: str, path: str) -> bool:
    if entry.endswith("/"):
        return path.startswith(entry)
    if entry.endswith("*"):
        return path.startswith(entry[:-1])
    return path == entry


def check_wrapper(names: list, known_roots: list) -> bool:
    tops = {n.split("/")[0] for n in names}
    return len(tops) == 1 and any("/" in n for n in names) and next(iter(tops)) not in known_roots


def check_namespace(names: list, dev: str | None, config: dict, findings: Findings) -> None:
    legacy = set(config.get("legacy_envelope_files", []))
    protected = config.get("protected", ["taxdesk/", ".git/"])
    developers = config.get("developers", {})
    allowed = developers.get(dev) if dev else None
    unregistered_reported = False
    for name in names:
        lowered = name.lower()
        if lowered == "taxdesk" or lowered.startswith("taxdesk/"):
            findings.add("NS_TAXDESK", name, "taxdesk/ is sealed" + ("" if name.startswith("taxdesk/") else " (case differs)"))
            continue
        if name in legacy:
            findings.add("LEGACY_ENVELOPE", name, "old-format file at the zip root")
            continue
        if any(match_entry(p, name) for p in protected):
            findings.add("NS_OUTSIDE", name, "protected folder")
            continue
        if allowed is not None:
            if not any(match_entry(entry, name) for entry in allowed):
                case_only = any(match_entry(entry.lower(), lowered) for entry in allowed)
                findings.add("NS_OUTSIDE", name, f"not in {dev} namespace" + (" (only the letter case differs)" if case_only else ""))
            continue
        # developer not registered: block what is surely foreign, warn about the rest
        foreign = ["qa/", ".github/", "legacy/", "team/", "rulepacks/_contracts/"] + \
                  [f"contrib/{other}/" for other in developers if other != dev]
        if any(name.startswith(prefix) for prefix in foreign):
            findings.add("NS_OUTSIDE", name, "folder belongs to someone else")
        elif not unregistered_reported:
            findings.add("NS_UNREGISTERED", name, f"{dev or 'unknown developer'} has no registered namespace")
            unregistered_reported = True


def check_handover(zip_name: str, files: list, dev: str | None, findings: Findings) -> None:
    if not dev:
        return
    match = NAME_RE.match(zip_name)
    if not match:
        findings.add("NAME_CONVENTION", zip_name, "expected DEV-0X_<PACK>_<M#>_r<N>[_PARTIAL].zip")
    pack, milestone = (match.group(2), match.group(3)) if match else (None, None)
    wanted = {"REPORT_MISSING": "REPORT", "HANDOFF_MISSING": "HANDOFF"}
    for code, kind in wanted.items():
        if pack:
            path = f"contrib/{dev}/{pack}_{milestone}_{kind}.md"
            if path not in files:
                findings.add(code, path, "expected file is not in the zip")
        elif not any(f.startswith(f"contrib/{dev}/") and f.endswith(f"_{kind}.md") for f in files):
            findings.add(code, f"contrib/{dev}/", f"no *_{kind}.md found")


# ---------- sealed tree ----------

def git_tree_hash(directory: Path, _depth: int = 0) -> str:
    """Git tree object id of a folder, computed without git (files = 100644, executables 100755)."""
    return _tree(directory, 0)[0]


def _tree(directory: Path, depth: int):
    if depth > 100:
        raise ValueError("folder tree too deep")
    items = []
    for child in directory.iterdir():
        name = child.name
        if name == ".git" or name == "__pycache__" or name.endswith((".pyc", ".pyo")):
            continue
        if child.is_symlink():
            data = os.readlink(child).encode()
            items.append((name, b"120000", hashlib.sha1(b"blob %d\0" % len(data) + data).digest()))
        elif child.is_dir():
            digest, count = _tree(child, depth + 1)
            if count:
                items.append((name + "/", b"40000", bytes.fromhex(digest)))
        else:
            data = child.read_bytes()
            executable = os.name == "posix" and child.stat().st_mode & 0o100
            items.append((name, b"100755" if executable else b"100644", hashlib.sha1(b"blob %d\0" % len(data) + data).digest()))
    items.sort(key=lambda item: item[0].encode())
    body = b"".join(mode + b" " + name.rstrip("/").encode() + b"\0" + digest for name, mode, digest in items)
    return hashlib.sha1(b"tree %d\0" % len(body) + body).hexdigest(), len(items)


def _git(repo: Path, *args: str):
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=120,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        return done.returncode, done.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def check_taxdesk(repo: Path, seal: str, findings: Findings) -> str:
    """Compare taxdesk/ with the sealed tree id. Returns how it was checked."""
    if not (repo / "taxdesk").is_dir():
        findings.add("TAXDESK_MISSING", "taxdesk/", "folder not found")
        return "missing"
    if (repo / ".git").exists() and shutil.which("git"):
        code, head = _git(repo, "rev-parse", "HEAD:taxdesk")
        if code != 0:
            findings.add("TAXDESK_MISSING", "taxdesk/", "git cannot find taxdesk in HEAD")
            return "git"
        if head != seal:
            findings.add("TAXDESK_CHANGED", "taxdesk/", f"HEAD:taxdesk is {head[:12]}, sealed tree is {seal[:12]}")
        _, dirty = _git(repo, "status", "--porcelain", "--untracked-files=all", "--", "taxdesk")
        if dirty:
            findings.add("TAXDESK_CHANGED", "taxdesk/", f"{len(dirty.splitlines())} uncommitted change(s) under taxdesk/")
        return "git"
    computed = git_tree_hash(repo / "taxdesk")
    if computed != seal:
        findings.add("TAXDESK_CHANGED", "taxdesk/", f"computed tree {computed[:12]}, sealed tree is {seal[:12]}")
    return "computed"
