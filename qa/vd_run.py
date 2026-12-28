"""Run delivered tests and mutation checks for verify_delivery. Standard library only.

Delivered code is not trusted: it runs in a scrubbed environment (no CI secrets), under a
timeout, in its own process group that is killed afterwards, with CPU and file-size limits
on POSIX. Python's own isolation flags are used (-I -B). It still has network and disk
access, so unknown zips belong in CI or a throw-away machine (see qa/DESIGN.md).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from vd_core import Findings, mask

LIMIT_WRAPPER = (
    "import os,sys,resource;"
    "resource.setrlimit(resource.RLIMIT_CPU,(int(sys.argv[1]),int(sys.argv[1])+5));"
    "resource.setrlimit(resource.RLIMIT_FSIZE,(268435456,268435456));"
    "resource.setrlimit(resource.RLIMIT_CORE,(0,0));"
    "os.execv(sys.argv[2],sys.argv[2:])"
)
TAIL_BYTES = 6000
MIN_MUTANTS = 25


@dataclass
class RunResult:
    returncode: int
    timed_out: bool
    output: str
    seconds: float  # not money: elapsed runtime duration


def clean_env(tmp: Path) -> dict:
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(tmp), "TMPDIR": str(tmp), "TEMP": str(tmp),
           "TMP": str(tmp), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "NO_COLOR": "1"}
    if os.name == "nt":
        for key in ("SYSTEMROOT", "SystemDrive", "COMSPEC", "PATHEXT", "WINDIR"):
            if key in os.environ:
                env[key] = os.environ[key]
        env["USERPROFILE"] = str(tmp)
    return env


def _kill_group(proc: subprocess.Popen) -> None:
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    else:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def redact(text: str) -> str:
    """Remove anything that looks like a secret before output reaches a log."""
    from vd_scan import PRIVATE_KEY, TOKENS, JWT
    text = PRIVATE_KEY.sub("[private key removed]", text)
    for _, pattern in TOKENS:
        text = pattern.sub(lambda m: mask(m.group()), text)
    return JWT.sub(lambda m: mask(m.group()), text)


def run_command(command: list, cwd: Path, timeout: int, env: dict) -> RunResult:
    started = time.monotonic()
    full = list(command)
    kwargs: dict = {}
    if os.name == "posix":
        full = [sys.executable, "-I", "-B", "-c", LIMIT_WRAPPER, str(int(timeout) + 10)] + full
        kwargs["start_new_session"] = True
    elif hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    with tempfile.TemporaryFile() as sink:
        proc = subprocess.Popen(full, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=sink,
                                stderr=subprocess.STDOUT, **kwargs)
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            _kill_group(proc)
            proc.wait()
        size = sink.seek(0, os.SEEK_END)
        sink.seek(max(0, size - TAIL_BYTES))
        tail = sink.read().decode("utf-8", errors="replace")
    return RunResult(proc.returncode, timed_out, redact(tail), time.monotonic() - started)


def snapshot(directory: Path) -> dict:
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            result[path.relative_to(directory).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def count_ran(output: str) -> int:
    match = re.search(r"^Ran (\d+) tests?", output, re.MULTILINE)
    return int(match.group(1)) if match else 0


def run_tests(work: Path, rel_dir: str, timeout: int, findings: Findings, tmp: Path) -> dict:
    folder = work / rel_dir
    before = snapshot(folder)
    result = run_command([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test*.py"],
                         folder, timeout, clean_env(tmp))
    ran = count_ran(result.output)
    row = {"dir": rel_dir, "kind": "tests", "returncode": result.returncode, "ran": ran,
           "seconds": round(result.seconds, 2), "timed_out": result.timed_out}
    if result.timed_out:
        findings.add("TESTS_TIMEOUT", rel_dir, f"no result after {timeout} s")
        row["tail"] = result.output[-1500:]
    elif result.returncode != 0:
        if ran == 0 and result.returncode == 5:
            findings.add("TESTS_NONE", rel_dir, "unittest found no tests")
        else:
            findings.add("TESTS_FAILED", rel_dir, f"exit code {result.returncode}, {ran} test(s) ran")
            row["tail"] = result.output[-1500:]
    elif ran == 0:
        findings.add("TESTS_NONE", rel_dir, "exit code 0 but no test ran")
    else:
        findings.add("TESTS_PASSED", rel_dir, f"{ran} test(s)")
    after = snapshot(folder)
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    if changed and not result.timed_out:
        findings.add("TESTS_MODIFIED_FILES", rel_dir, ", ".join(changed[:5]))
    return row


def parse_mutation(data: object):
    """Return (planted, killed, survivors) from the result-file shapes seen so far, or None."""
    if not isinstance(data, dict):
        return None
    sources = [data] + [data[k] for k in ("summary", "totals", "result") if isinstance(data.get(k), dict)]
    for source in sources:
        planted = next((source[k] for k in ("mutants_planted", "planted", "total_mutants") if k in source), None)
        killed = next((source[k] for k in ("mutants_killed", "killed") if k in source), None)
        if isinstance(planted, int) and isinstance(killed, int) and not isinstance(planted, bool):
            survivors = next((source[k] for k in ("survivors", "survived", "mutants_survived") if k in source), None)
            if isinstance(survivors, list):
                survivors = len(survivors)
            if not isinstance(survivors, int):
                survivors = planted - killed
            return planted, killed, survivors
    return None


def parse_mutation_text(output: str):
    match = re.search(r"planted\D{0,12}(\d+)\D{1,24}killed\D{0,12}(\d+)", output, re.IGNORECASE)
    if match:
        planted, killed = int(match.group(1)), int(match.group(2))
        return planted, killed, planted - killed
    return None


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


def mutation_args(source: str, out_json: Path) -> list:
    """Packs call their mutation script differently: --out FILE, a bare FILE argument, or nothing."""
    if "--out" in source:
        return ["--out", str(out_json)]
    if "sys.argv" in source:
        return [str(out_json)]
    return []


def run_mutations(work: Path, rel_dir: str, timeout: int, findings: Findings, tmp: Path) -> dict:
    folder = work / rel_dir
    results_path = folder / "mutation_results.json"
    claimed_data = _load(results_path)
    claimed = parse_mutation(claimed_data)
    results_before = hashlib.sha256(results_path.read_bytes()).hexdigest() if results_path.exists() else None
    out_json = tmp / "mutation_out.json"
    out_json.unlink(missing_ok=True)
    script = (folder / "check_mutations.py").read_text(encoding="utf-8", errors="replace")
    result = run_command([sys.executable, "-I", "-B", "check_mutations.py"] + mutation_args(script, out_json),
                         folder, timeout, clean_env(tmp))
    row = {"dir": rel_dir, "kind": "mutations", "returncode": result.returncode, "seconds": round(result.seconds, 2),
           "timed_out": result.timed_out}
    if result.timed_out:
        findings.add("MUTATION_FAILED", rel_dir, f"mutation check timed out after {timeout} s")
        return row
    actual = parse_mutation(_load(out_json)) if out_json.exists() else None
    if actual is None and results_path.exists() and hashlib.sha256(results_path.read_bytes()).hexdigest() != results_before:
        actual = parse_mutation(_load(results_path))
    if actual is None:
        actual = parse_mutation_text(result.output)
    if actual is None:
        findings.add("MUTATION_UNPARSED", rel_dir, f"exit code {result.returncode}; no planted/killed numbers found")
        row["tail"] = result.output[-800:]
        return row
    planted, killed, survivors = actual
    row.update(planted=planted, killed=killed, survivors=survivors)
    if result.returncode != 0 or survivors:
        findings.add("MUTATION_FAILED", rel_dir, f"exit code {result.returncode}, killed {killed} of {planted}")
    if planted < MIN_MUTANTS:
        findings.add("MUTATION_TOO_FEW", rel_dir, f"{planted} planted, at least {MIN_MUTANTS} needed")
    if claimed is not None:
        row["claimed"] = {"planted": claimed[0], "killed": claimed[1]}
        if claimed[0] > planted or claimed[1] > killed:
            findings.add("MUTATION_CLAIM_INFLATED", rel_dir,
                         f"delivered file claims {claimed[1]}/{claimed[0]}, rerun shows {killed}/{planted}")
    hashes = (claimed_data or {}).get("file_hashes") or (claimed_data or {}).get("file_sha256") or {}
    if isinstance(hashes, dict):
        stale = []
        for name, digest in hashes.items():
            target = folder / name
            if isinstance(name, str) and isinstance(digest, str) and target.is_file() \
                    and ".." not in Path(name).parts and hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                stale.append(name)
        if stale:
            findings.add("MUTATION_STALE", rel_dir, "result was made from other files: " + ", ".join(sorted(stale)[:5]))
    return row
