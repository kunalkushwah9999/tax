#!/usr/bin/env python3
"""verify_delivery - the mechanical part of the Team Lead's checklist for TaxDesk deliveries.

usage:  python3 qa/verify_delivery.py DEV-01_HPOS_FY2526_M1_r1.zip     # a delivery zip (run BEFORE unzipping)
        python3 qa/verify_delivery.py .                                # a repo folder (what CI does)

Prints a 5-line Hinglish summary and "VERDICT: ACCEPT | ACCEPT_WITH_FIXES | REJECT".
Machine report: --json FILE (default: a temp file, path printed). Paste-ready defect notes: --notes FILE.
Exit code: 0 ACCEPT, 1 ACCEPT_WITH_FIXES, 2 REJECT, 3 tool error (--fail-on reject: 1 becomes 0).

ACCEPT is an engineering gate. It is not CA approval and flips no claim flag.
Standard library only, Python 3.10+. namespaces.json and waivers.json are read from the folder
of this script, never from the delivery.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath

QA_DIR = Path(__file__).resolve().parent
if str(QA_DIR) not in sys.path:
    sys.path.insert(0, str(QA_DIR))

import vd_archive  # noqa: E402
import vd_checks  # noqa: E402
import vd_run  # noqa: E402
import vd_scan  # noqa: E402
from vd_core import (ACCEPT, ACCEPT_WITH_FIXES, CODES, REJECT, Findings, apply_waivers,  # noqa: E402
                     verdict_of)

TOOL_VERSION = "1.0.0"
TRUSTED_CONFIG = ("qa/namespaces.json", "qa/waivers.json")
KNOWN_ROOTS = ["rulepacks", "contrib", "qa", ".github", "app", "team", "legacy", "taxdesk", "incoming-zips"]
SKIP_COPY = shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "incoming-zips", "*.zip")
MAX_SCAN_BYTES = 25 * 1024 * 1024
EXIT = {ACCEPT: 0, ACCEPT_WITH_FIXES: 1, REJECT: 2}


class ToolError(Exception):
    """Problem with the tool's own inputs or configuration (exit code 3)."""


@dataclass
class Options:
    execute: bool = True
    static_only: bool = False
    mutations: bool = True
    timeout: int = 600
    base: Path | None = None
    dev: str | None = None
    seal: str = vd_checks.SEAL_DEFAULT
    include_sealed: bool = False
    namespaces: dict = field(default_factory=lambda: {"developers": {}, "known_roots": KNOWN_ROOTS})
    waivers: list = field(default_factory=list)
    trusted_files: dict = field(default_factory=dict)
    limits: vd_archive.Limits = field(default_factory=vd_archive.Limits)


# ---------- configuration ----------

def load_config(namespaces_path: Path, waivers_path: Path):
    try:
        namespaces = json.loads(namespaces_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ToolError(f"cannot read {namespaces_path}: {exc}")
    developers = namespaces.get("developers") if isinstance(namespaces, dict) else None
    if not isinstance(developers, dict) or not all(
            isinstance(k, str) and isinstance(v, list) and all(isinstance(x, str) for x in v) for k, v in developers.items()):
        raise ToolError(f"{namespaces_path}: 'developers' must map DEV-0X to a list of path prefixes")
    namespaces.setdefault("known_roots", KNOWN_ROOTS)
    waivers: list = []
    if waivers_path.exists():
        try:
            document = json.loads(waivers_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ToolError(f"cannot read {waivers_path}: {exc}")
        waivers = document.get("waivers", []) if isinstance(document, dict) else []
        if not isinstance(waivers, list):
            raise ToolError(f"{waivers_path}: 'waivers' must be a list")
    return namespaces, waivers


def default_base() -> Path | None:
    parent = QA_DIR.parent
    return parent if (parent / "rulepacks").is_dir() else None


# ---------- helpers ----------

def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def local_module_names(files) -> set:
    names: set = set()
    for rel in files:
        path = PurePosixPath(rel)
        if path.suffix == ".py":
            names.add(path.stem)
        names.update(path.parts[:-1])
    return names


def pack_root(rel: str) -> str | None:
    parts = rel.split("/")
    if parts[0] != "rulepacks" or len(parts) < 3:
        return None
    if parts[1].startswith("_"):
        return "/".join(parts[:3]) if len(parts) >= 4 else None
    return "/".join(parts[:2])


def ancestors(rel: str):
    parts = rel.split("/")[:-1]
    while parts:
        yield "/".join(parts)
        parts.pop()


def has_direct(work: Path, directory: str, pattern: str) -> bool:
    try:
        return any(p.is_file() and fnmatch(p.name, pattern) for p in (work / directory).iterdir())
    except OSError:
        return False


def list_files_walk(root: Path) -> list:
    found = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            found.append((Path(current) / name).relative_to(root).as_posix())
    return sorted(found)


def check_pack_shape(merged: set, delivered: list, findings: Findings) -> None:
    for root in sorted({r for r in (pack_root(f) for f in delivered) if r}):
        depth = root.count("/") + 1
        names = {PurePosixPath(f).name for f in merged if f.startswith(root + "/") and f.count("/") == depth}
        if "pack.json" not in names:
            findings.add("PACK_META_MISSING", root, "no pack.json")
        python_files = [n for n in names if n.endswith(".py")]
        has_code = any(vd_scan.classify(f"{root}/{n}")["pack_code"] for n in python_files)
        if has_code:
            if not any(vd_scan.classify(f"{root}/{n}")["test"] and n.startswith("test") for n in python_files):
                findings.add("TESTS_NONE", root, "pack has code but no test*.py")
            if "check_mutations.py" not in names:
                findings.add("MUTATION_MISSING", root, "no check_mutations.py")


def build_work(base: Path | None, extracted: Path | None, files: list, tmp: Path) -> Path:
    work = tmp / "work"
    if base is not None:
        shutil.copytree(base, work, ignore=SKIP_COPY, symlinks=True, ignore_dangling_symlinks=True)
    else:
        work.mkdir()
    if extracted is not None:
        for rel in files:
            if rel.lower().startswith("taxdesk/"):
                continue  # the sealed baseline is never overlaid, whatever the zip says
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(extracted / rel, target)
    return work


def execute(work: Path, test_dirs: set, mutation_dirs: set, opts: Options, findings: Findings, tmp: Path) -> list:
    rows = []
    for rel_dir in sorted(test_dirs):
        rows.append(vd_run.run_tests(work, rel_dir, opts.timeout, findings, tmp))
    if opts.mutations:
        for rel_dir in sorted(mutation_dirs):
            rows.append(vd_run.run_mutations(work, rel_dir, opts.timeout, findings, tmp))
    return rows


# ---------- zip mode ----------

def verify_zip(zip_path: Path, opts: Options) -> dict:
    findings = Findings()
    rows: list = []
    info = {"mode": "zip", "input": zip_path.name, "files_checked": 0, "executed": False, "exec_note": ""}
    name_dev = vd_checks.dev_from_name(zip_path.name)
    dev = opts.dev or name_dev
    with tempfile.TemporaryDirectory(prefix="vd_") as tmp_name:
        tmp = Path(tmp_name)
        extracted = vd_archive.safe_extract(zip_path, tmp / "unz", findings, opts.limits)
        if extracted is None:
            info["exec_note"] = "archive could not be read"
        else:
            if not dev:
                findings.add("DEV_UNKNOWN", zip_path.name, "name does not start with DEV-0X and --dev was not given")
            elif opts.dev and name_dev and opts.dev != name_dev:
                findings.add("DEV_MISMATCH", zip_path.name, f"--dev {opts.dev} but the name says {name_dev}")
            files = sorted(extracted.files)
            info["files_checked"] = len(files)
            wrapper = vd_checks.check_wrapper(extracted.names, opts.namespaces.get("known_roots", KNOWN_ROOTS))
            if wrapper:
                findings.add("ZIP_WRAPPER_FOLDER", extracted.names[0].split("/")[0], "paths must start at the repo root")
                extracted.safe = False
            else:
                vd_checks.check_namespace(extracted.names, dev, opts.namespaces, findings)
                vd_checks.check_handover(zip_path.name, set(files), dev, findings)
                vd_checks.check_manifests(extracted.root, files, findings, strict=True)
                for rel in TRUSTED_CONFIG:
                    if rel in files:
                        trusted = opts.trusted_files.get(rel)
                        if trusted is None or not trusted.exists() or trusted.read_bytes() != (extracted.root / rel).read_bytes():
                            findings.add("CONFIG_CHANGED", rel, "differs from the trusted copy")
            base_files = list_files_walk(opts.base) if opts.base else []
            local = local_module_names(files + base_files)
            for rel in files:
                scan_one(extracted.root / rel, rel, findings, local, sealed=False)
            check_pack_shape(set(files) | set(base_files), files, findings)
            if not extracted.safe:
                findings.add("EXEC_BLOCKED", "", "archive is unsafe; no delivered code was run")
                info["exec_note"] = "not executed: unsafe archive"
            elif not opts.execute:
                findings.add("EXEC_SKIPPED", "", "--no-exec given")
                info["exec_note"] = "not executed: --no-exec"
            else:
                work = build_work(opts.base, extracted.root, files, tmp)
                test_dirs, mutation_dirs = set(), set()
                for rel in files:
                    for directory in ancestors(rel):
                        if has_direct(work, directory, "test*.py"):
                            test_dirs.add(directory)
                        if has_direct(work, directory, "check_mutations.py"):
                            mutation_dirs.add(directory)
                rows = execute(work, test_dirs, mutation_dirs, opts, findings, tmp)
                info["executed"] = True
                info["exec_note"] = "base repo + delivery" if opts.base else "delivery alone (no base repo)"
    return finish(info, zip_path, findings, rows, opts)


def scan_one(path: Path, rel: str, findings: Findings, local: set, sealed: bool) -> None:
    try:
        size = path.stat().st_size
        if size > MAX_SCAN_BYTES:
            findings.add("SCAN_LIMIT", rel, f"{size} bytes is over the {MAX_SCAN_BYTES} byte scan limit")
            return
        data = path.read_bytes()
    except OSError as exc:
        findings.add("ARCHIVE_UNREADABLE", rel, type(exc).__name__)
        return
    vd_scan.scan_file(rel, data, findings, local, sealed=sealed)


# ---------- repo mode ----------

def list_repo_files(repo: Path, findings: Findings) -> list:
    names: list = []
    if (repo / ".git").exists() and shutil.which("git"):
        done = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                              capture_output=True, timeout=120)
        if done.returncode == 0:
            names = sorted({n.decode("utf-8", errors="replace") for n in done.stdout.split(b"\0") if n})
    if not names:
        names = list_files_walk(repo)
    kept = []
    for rel in names:
        path = repo / rel
        if path.is_symlink():
            findings.add("REPO_SYMLINK", rel, "not followed")
        elif path.is_file():
            kept.append(rel)
    return kept


def verify_repo(repo: Path, opts: Options) -> dict:
    findings = Findings()
    rows: list = []
    info = {"mode": "repo", "input": str(repo.name or repo), "files_checked": 0, "executed": False, "exec_note": ""}
    info["seal_check"] = vd_checks.check_taxdesk(repo, opts.seal, findings)
    files = list_repo_files(repo, findings)
    info["files_checked"] = len(files)
    sealed_prefixes = ("taxdesk/",) if opts.include_sealed is False else ()
    readonly_prefixes = ("legacy/",) + (("taxdesk/",) if opts.include_sealed else ())
    local = local_module_names(files)
    vd_checks.check_manifests(repo, files, findings, strict=False, skip_prefixes=("taxdesk/", "legacy/"))
    archives: dict = {}
    for rel in files:
        if rel.startswith(sealed_prefixes):
            continue
        sealed = rel.startswith(readonly_prefixes)
        if rel.lower().endswith(".zip"):
            archives[rel] = scan_committed_zip(repo / rel, rel, findings, opts)
            continue
        scan_one(repo / rel, rel, findings, local, sealed=sealed)
    seen: dict = {}
    for rel, digest in sorted(archives.items()):
        if digest in seen:
            findings.add("REPO_DUPLICATE_ARCHIVE", rel, f"same bytes as {seen[digest]}")
        seen.setdefault(digest, rel)
    scanned = [f for f in files if not f.startswith(("taxdesk/", "legacy/"))]
    check_pack_shape(set(scanned), scanned, findings)
    if opts.static_only or not opts.execute:
        info["exec_note"] = "static checks only (tests run by qa/run_all_pack_tests.py)" if opts.static_only else "not executed: --no-exec"
        if not opts.static_only:
            findings.add("EXEC_SKIPPED", "", "--no-exec given")
    else:
        with tempfile.TemporaryDirectory(prefix="vd_") as tmp_name:
            tmp = Path(tmp_name)
            work = build_work(repo, None, [], tmp)
            test_dirs = {d for f in scanned for d in ancestors(f)
                         if d.split("/")[0] in ("rulepacks", "contrib", "qa") and has_direct(work, d, "test*.py")}
            mutation_dirs = {d for f in scanned for d in ancestors(f)
                             if d.split("/")[0] in ("rulepacks", "qa") and has_direct(work, d, "check_mutations.py")}
            rows = execute(work, test_dirs, mutation_dirs, opts, findings, tmp)
            info["executed"] = True
            info["exec_note"] = "clean copy of the repo"
    return finish(info, repo, findings, rows, opts)


def scan_committed_zip(path: Path, rel: str, findings: Findings, opts: Options) -> str:
    findings.add("REPO_ARCHIVE", rel, "zip committed to the repo; its content was scanned for leaks")
    with tempfile.TemporaryDirectory(prefix="vd_zip_") as tmp_name:
        extracted = vd_archive.safe_extract(path, Path(tmp_name) / "x", findings, opts.limits, label=rel)
        if extracted is not None:
            for member in extracted.files:
                scan_one(extracted.root / member, f"{rel}!{member}", findings, set(), sealed=True)
    return file_sha256(path)


# ---------- report ----------

def finish(info: dict, source: Path, findings: Findings, rows: list, opts: Options) -> dict:
    apply_waivers(findings, opts.waivers)
    verdict = verdict_of(findings)
    ordered = sorted(findings, key=lambda f: (f.severity, f.code, f.path, f.line or 0))
    report = {
        "tool": "verify_delivery", "version": TOOL_VERSION, "verdict": verdict,
        "input_sha256": file_sha256(source) if source.is_file() else "",
        "developer": opts.dev or vd_checks.dev_from_name(source.name),
        "counts": findings.count(), "waived": sum(1 for f in findings if f.waived),
        "runs": rows, "findings": [f.to_dict() for f in ordered],
        "environment": {"python": platform.python_version(), "platform": platform.platform()},
        "note": "ACCEPT is an engineering gate only. It is not CA approval and flips no claim flag.",
    }
    report.update(info)
    return report


def summary_lines(report: dict) -> list:
    counts = report["counts"]
    tests = [r for r in report["runs"] if r["kind"] == "tests"]
    muts = [r for r in report["runs"] if r["kind"] == "mutations" and "planted" in r]
    if report["runs"]:
        failed = sum(1 for r in tests if r["returncode"] != 0 or r["timed_out"])
        line3 = f"Tests: {sum(r['ran'] for r in tests)} chale, {failed} folder fail"
        if muts:
            line3 += f" | Mutations: {sum(r['killed'] for r in muts)}/{sum(r['planted'] for r in muts)} killed"
    else:
        line3 = f"Tests nahi chale ({report['exec_note'] or 'kuch chalane ko nahi tha'})"
    live = [f for f in report["findings"] if not f.get("waived") and f["severity"] in ("S1", "S2", "S3")]
    first = (live[0] if live else None)
    line4 = f"Sabse pehle: {first['code']} {first['path']} - {first['problem']}"[:200] if first else "Koi blocker ya fix nahi mila."
    verdict = report["verdict"]
    line5 = {REJECT: "Agla kadam: is zip ko repo me unzip MAT karo; --notes se defect notes bana kar developer ko bhejo.",
             ACCEPT_WITH_FIXES: "Agla kadam: merge ho sakta hai, par S2/S3 fixes agle revision me karwao (--notes).",
             ACCEPT: "Agla kadam: merge kar sakte ho. Yaad rahe: ACCEPT sirf engineering gate hai, CA approval nahi."}[verdict]
    return [f"VERDICT: {verdict} - {report['input']} ({report['developer'] or 'developer?'})",
            f"Blocker S1: {counts['S1']} | Major S2: {counts['S2']} | Minor S3: {counts['S3']} | Waived: {report['waived']}",
            line3, line4, line5]


def defect_notes(report: dict, zip_label: str) -> str:
    dev = report["developer"] or "DEV-0X"
    groups: dict = {}
    for finding in report["findings"]:
        if finding.get("waived") or finding["severity"] not in ("S1", "S2", "S3"):
            continue
        groups.setdefault((finding["severity"], finding["code"]), []).append(finding)
    lines = [f"# Defect notes for {dev} - {report['input']} - {datetime.date.today().isoformat()}",
             f"Paste into {dev}'s chat. Tool: verify_delivery {TOOL_VERSION}. Verdict: {report['verdict']}.", ""]
    for number, ((severity, code), items) in enumerate(sorted(groups.items()), 1):
        places: dict = {}
        for item in items:
            if item["path"]:
                places.setdefault(item["path"], []).append(item["line"])
        shown = [path + ("".join(f":{n}" for n in sorted({n for n in lines_ if n})[:3])) for path, lines_ in list(places.items())[:4]]
        where = ", ".join(shown) or "(whole delivery)"
        if len(places) > 4:
            where += f" and {len(places) - 4} more file(s)"
        if len(items) > 1:
            where += f" [{len(items)} hits]"
        expected, check = vd_core_howto(code)
        lines += [f"FOR {dev}: DEF-{number:03d} [{severity}] {code} - {where}",
                  f"  Check yourself: {check}" if check else f"  Check yourself: the founder re-runs the gate on your next zip.",
                  f"  Expected: {expected}.",
                  f"  Actual: {items[0]['problem']}" + (f" ({items[0]['detail']})" if items[0]["detail"] else "") + ".",
                  f"  Fix: {items[0]['fix']}.",
                  f"  Founder re-check: python3 qa/verify_delivery.py {zip_label}", ""]
    if len(lines) == 3:
        lines.append("No S1-S3 defects.")
    return "\n".join(lines) + "\n"


def vd_core_howto(code: str):
    from vd_core import HOWTO
    expected, check = HOWTO.get(code, (f"no {code} finding", ""))
    return expected, check


# ---------- command line ----------

def parse_args(argv: list):
    parser = argparse.ArgumentParser(prog="verify_delivery.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("input", help="a delivery .zip or a repo folder")
    parser.add_argument("--dev", help="developer id, e.g. DEV-01 (default: from the zip name)")
    parser.add_argument("--base", help="repo folder to overlay the zip on before running tests (default: the repo this script is in)")
    parser.add_argument("--no-base", action="store_true", help="run the zip alone")
    parser.add_argument("--no-exec", action="store_true", help="do not run delivered code (verdict can then never be ACCEPT)")
    parser.add_argument("--static-only", action="store_true", help="repo mode: skip tests (run_all_pack_tests.py does them)")
    parser.add_argument("--no-mutations", action="store_true", help="skip check_mutations.py")
    parser.add_argument("--include-sealed", action="store_true", help="repo mode: also scan taxdesk/ for secrets and personal data")
    parser.add_argument("--timeout", type=int, default=600, help="seconds per test or mutation run (default 600)")
    parser.add_argument("--seal", default=vd_checks.SEAL_DEFAULT, help="expected git tree id of taxdesk/")
    parser.add_argument("--json", dest="json_path", help="write the machine report here ('-' = stdout)")
    parser.add_argument("--notes", help="write paste-ready defect notes here")
    parser.add_argument("--namespaces", help="trusted namespaces.json (default: next to this script)")
    parser.add_argument("--waivers", help="trusted waivers.json (default: next to this script)")
    parser.add_argument("--fail-on", choices=("reject", "fix"), default="fix",
                        help="exit non-zero from this verdict up (default fix: ACCEPT_WITH_FIXES exits 1)")
    return parser.parse_args(argv)


def main(argv: list | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        return run_cli(args)
    except ToolError as exc:
        print(f"TOOL ERROR: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
    except Exception as exc:  # a bug in this tool must never look like a verdict
        print(f"TOOL ERROR (bug in verify_delivery): {type(exc).__name__}: {exc}", file=sys.stderr)
    return 3


def run_cli(args) -> int:
    if sys.version_info < (3, 10):
        raise ToolError("Python 3.10 or newer is needed")
    if args.dev and not re.fullmatch(r"DEV-0[1-9]", args.dev):
        raise ToolError("--dev must look like DEV-01 ... DEV-09")
    source = Path(args.input)
    if not source.exists():
        raise ToolError(f"input not found: {source}")
    namespaces_path = Path(args.namespaces) if args.namespaces else QA_DIR / "namespaces.json"
    waivers_path = Path(args.waivers) if args.waivers else QA_DIR / "waivers.json"
    namespaces, waivers = load_config(namespaces_path, waivers_path)
    opts = Options(execute=not args.no_exec, static_only=args.static_only, mutations=not args.no_mutations,
                   timeout=args.timeout, dev=args.dev, seal=args.seal, include_sealed=args.include_sealed,
                   base=None if args.no_base else (Path(args.base) if args.base else default_base()),
                   namespaces=namespaces, waivers=waivers,
                   trusted_files={"qa/namespaces.json": namespaces_path, "qa/waivers.json": waivers_path})
    if opts.execute and not opts.static_only:
        print("note: delivered tests will run on this machine without a sandbox (use --no-exec to skip)", file=sys.stderr)
    report = verify_repo(source.resolve(), opts) if source.is_dir() else verify_zip(source, opts)
    text = json.dumps(report, indent=2, ensure_ascii=True)
    if args.json_path == "-":
        print(text)
    else:
        target = Path(args.json_path) if args.json_path else Path(tempfile.gettempdir()) / f"verify_{os.getpid()}.json"
        target.write_text(text + "\n", encoding="utf-8")
        print(f"machine report: {target}")
    if args.notes:
        Path(args.notes).write_text(defect_notes(report, source.name), encoding="utf-8")
        print(f"defect notes: {args.notes}")
    for line in summary_lines(report):
        print(line, file=sys.stderr if args.json_path == "-" else sys.stdout)
    code = EXIT[report["verdict"]]
    return 0 if (args.fail_on == "reject" and code == 1) else code


if __name__ == "__main__":
    sys.exit(main())
