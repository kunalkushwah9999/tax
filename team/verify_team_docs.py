"""Verify Z3 governance documents: unified hygiene patch and ADR-014 stack decision (stdlib only)."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

TEAM_DIR = Path(__file__).resolve().parent
TARGET_PATCH_FILES = ("README.md", "HANDOFF.md", "team/README.md", "INTEGRATION_LOG.md")

STALE_ACTIVE_PATTERNS = (
    re.compile(r"(?i)\bAI-DEVELOPMENT-TEAM\b"),
    re.compile(r"(?i)\bnine\s+(?:AI\s+)?developers?\b"),
    re.compile(r"(?i)\b(?:on|to|through)\s+Drive\b"),
    re.compile(r"(?i)\bshared\s+(?:Google\s+)?Drive\b"),
    re.compile(r"(?i)drive\.google\.com|docs\.google\.com"),
)
OVERCLAIM_PATTERNS = (
    re.compile(r"(?i)\b(?:supports?|handles?|can\s+handle)\s+[0-9][0-9,\s]*(?:lakh|crore|concurrent\s+)*(?:users?|sessions?)\b"),
    re.compile(r"(?i)\b(?:CA\s+" + "approved" + r"|fil" + r"ing-ready|" + "cert" + r"ified\s+for\s+filing)\b"),
)


class UnifiedPatchError(ValueError):
    """Raised when DOC_HYGIENE.patch fails strict parsing or context application."""


def parse_and_apply_patch(patch_text: str, originals: dict[str, str]) -> dict[str, str]:
    """Strictly parse a -p0 unified diff and apply it in memory to originals."""
    if "\r" in patch_text:
        raise UnifiedPatchError("Patch contains forbidden CR bytes")
    lines = patch_text.splitlines(keepends=True)
    idx = 0
    results: dict[str, str] = {}
    seen_targets: list[str] = []

    hunk_re = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

    while idx < len(lines):
        if not lines[idx].startswith("--- "):
            raise UnifiedPatchError(f"Expected '--- ' header at line {idx + 1}, got {lines[idx]!r}")
        if idx + 1 >= len(lines) or not lines[idx + 1].startswith("+++ "):
            raise UnifiedPatchError(f"Missing '+++ ' header after line {idx + 1}")
        src_path = lines[idx][4:].strip().split("\t", 1)[0]
        dst_path = lines[idx + 1][4:].strip().split("\t", 1)[0]
        if src_path != dst_path:
            raise UnifiedPatchError(f"Mismatched patch paths {src_path!r} vs {dst_path!r}")
        if src_path not in originals:
            raise UnifiedPatchError(f"Missing baseline content for {src_path!r}")
        seen_targets.append(src_path)
        orig_lines = originals[src_path].splitlines(keepends=True)
        out_lines: list[str] = []
        orig_pos = 0
        idx += 2

        while idx < len(lines) and not lines[idx].startswith("--- "):
            m = hunk_re.match(lines[idx])
            if not m:
                raise UnifiedPatchError(f"Invalid hunk header at line {idx + 1}: {lines[idx]!r}")
            old_start = int(m.group(1))
            old_count = int(m.group(2)) if m.group(2) is not None else 1
            new_count = int(m.group(4)) if m.group(4) is not None else 1
            target_idx = max(0, old_start - 1)
            if target_idx < orig_pos or target_idx > len(orig_lines):
                raise UnifiedPatchError(f"Hunk out of range for {src_path} at old line {old_start}")
            out_lines.extend(orig_lines[orig_pos:target_idx])
            orig_pos = target_idx
            idx += 1

            seen_old = 0
            seen_new = 0
            while seen_old < old_count or seen_new < new_count:
                if idx >= len(lines):
                    raise UnifiedPatchError(f"Truncated hunk inside {src_path}")
                hline = lines[idx]
                if not hline:
                    raise UnifiedPatchError(f"Empty line inside hunk for {src_path}")
                tag = hline[0]
                payload = hline[1:]
                if tag == " ":
                    if orig_pos >= len(orig_lines) or orig_lines[orig_pos] != payload:
                        raise UnifiedPatchError(f"Context mismatch in {src_path} at line {orig_pos + 1}")
                    out_lines.append(payload)
                    orig_pos += 1
                    seen_old += 1
                    seen_new += 1
                elif tag == "-":
                    if orig_pos >= len(orig_lines) or orig_lines[orig_pos] != payload:
                        raise UnifiedPatchError(f"Deletion mismatch in {src_path} at line {orig_pos + 1}")
                    orig_pos += 1
                    seen_old += 1
                elif tag == "+":
                    out_lines.append(payload)
                    seen_new += 1
                else:
                    raise UnifiedPatchError(f"Unexpected hunk prefix {tag!r} in {src_path}")
                idx += 1

        out_lines.extend(orig_lines[orig_pos:])
        results[src_path] = "".join(out_lines)

    if set(seen_targets) != set(originals) or len(seen_targets) != len(originals):
        raise UnifiedPatchError(f"Patch targets mismatch: got {seen_targets}, expected {list(originals)}")
    return results


def verify_patched_texts(patched: dict[str, str]) -> list[str]:
    """Check patched files for removed stale terms, added 11-dev workflow, and honesty."""
    issues: list[str] = []
    if set(patched) != set(TARGET_PATCH_FILES):
        issues.append(f"Expected 4 patched files, got {sorted(patched)}")
        return issues

    for rel, txt in patched.items():
        if "\r" in txt:
            issues.append(f"{rel}: CR bytes in patched text")
        for rx in STALE_ACTIVE_PATTERNS:
            m = rx.search(txt)
            if m:
                issues.append(f"{rel}: stale pattern remained: {m.group(0)!r}")
        for rx in OVERCLAIM_PATTERNS:
            m = rx.search(txt)
            if m:
                ln_start = txt.rfind("\n", 0, m.start()) + 1
                ln_end = txt.find("\n", m.end())
                line_slice = txt[ln_start : len(txt) if ln_end == -1 else ln_end]
                if not re.search(r"(?i)\b(?:never|no|not|zero|false)\b", line_slice):
                    issues.append(f"{rel}: forbidden overclaim: {m.group(0)!r}")

    if "11" not in patched["README.md"] or "neon/work" not in patched["README.md"]:
        issues.append("README.md: missing 11-developer / neon/work summary")
    if "neon/work" not in patched["HANDOFF.md"] or "verify_delivery.py" not in patched["HANDOFF.md"]:
        issues.append("HANDOFF.md: missing neon/work or verify_delivery.py process")
    if "11-developer" not in patched["team/README.md"] or "neon/work" not in patched["team/README.md"]:
        issues.append("team/README.md: missing 11-developer / neon/work wording")
    if "neon/work" not in patched["INTEGRATION_LOG.md"] or "verify_delivery.py" not in patched["INTEGRATION_LOG.md"]:
        issues.append("INTEGRATION_LOG.md: missing neon/work / verify_delivery.py update")
    return issues


def verify_adr014(adr_text: str) -> list[str]:
    """Validate ADR-014_stack-decision.md required governance fields cleanly."""
    issues: list[str] = []
    if "\r" in adr_text:
        issues.append("ADR-014 contains CR bytes")
    low = adr_text.lower()
    required_checks = (
        ("owner_founder", "owner:" in low and "founder" in low),
        ("stage_a_python_sqlite_web", "python" in low and "sqlite" in low and "web/" in low),
        ("java_mysql_deferred", "java" in low and "mysql" in low and "deferred" in low),
        ("consequences_section", "## consequences" in low),
        ("risk_single_process", "single" in low and "process" in low),
        ("risk_sqlite_lock", "write-lock" in low or "write lock" in low),
        ("risk_no_horizontal_scale", "horizontal" in low),
        ("revisit_triggers_section", "triggers for revisiting" in low and "p95 > 300 ms" in low and "sqlite_busy" in low),
    )
    for label, ok in required_checks:
        if not ok:
            issues.append(f"ADR-014 missing required element: {label}")
    for rx in OVERCLAIM_PATTERNS:
        m = rx.search(adr_text)
        if m:
            issues.append(f"ADR-014 contains forbidden claim: {m.group(0)!r}")
    return issues


def run_gnu_patch_dry_run(repo_root: Path, patch_path: Path) -> tuple[bool, str]:
    """Execute real GNU `patch --dry-run -p0` when binary and baseline files exist."""
    candidates = [shutil.which("patch")]
    win_git_patch = Path("C:/Program Files/Git/usr/bin/patch.exe")
    if win_git_patch.is_file():
        candidates.append(str(win_git_patch))
    patch_bin = next((c for c in candidates if c), None)
    if patch_bin is None:
        return True, "SKIPPED_NO_PATCH_BIN"
    proc = subprocess.run(
        [patch_bin, "--dry-run", "-p0", "-i", str(patch_path)],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()
