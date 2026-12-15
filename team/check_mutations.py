"""Mutation tests for Z3 team/ governance validator and artifacts (>= 20 mutants)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TEAM_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str, str]] = [
    ("M01_allow_cr_in_patch", "verify_team_docs.py", 'if "\\r" in patch_text:', "if False:"),
    ("M02_skip_path_mismatch", "verify_team_docs.py", "if src_path != dst_path:", "if False:"),
    ("M03_skip_context_match", "verify_team_docs.py", "if orig_pos >= len(orig_lines) or orig_lines[orig_pos] != payload:" + chr(10) + "                        raise UnifiedPatchError(f\"Context mismatch in {src_path} at line {orig_pos + 1}\")", "if False:" + chr(10) + "                        pass"),
    ("M04_skip_deletion_match", "verify_team_docs.py", "if orig_pos >= len(orig_lines) or orig_lines[orig_pos] != payload:" + chr(10) + "                        raise UnifiedPatchError(f\"Deletion mismatch in {src_path} at line {orig_pos + 1}\")", "if False:" + chr(10) + "                        pass"),
    ("M05_skip_hunk_regex", "verify_team_docs.py", "if not m:", "if False:"),
    ("M06_skip_missing_target", "verify_team_docs.py", "if set(seen_targets) != set(originals) or len(seen_targets) != len(originals):", "if False:"),
    ("M07_drop_nine_dev_pattern", "verify_team_docs.py", 're.compile(r"(?i)\\bnine\\s+(?:AI\\s+)?developers?\\b"),', 're.compile(r"(?i)\\bfourteen_nonexistent\\b"),'),
    ("M08_drop_on_drive_pattern", "verify_team_docs.py", 're.compile(r"(?i)\\b(?:on|to|through)\\s+Drive\\b"),', 're.compile(r"(?i)\\bnonexistent_drive\\b"),'),
    ("M09_drop_ai_dev_team_pat", "verify_team_docs.py", 're.compile(r"(?i)\\bAI-DEVELOPMENT-TEAM\\b"),', 're.compile(r"(?i)\\bNEVER_MATCH\\b"),'),
    ("M10_drop_shared_drive_pat", "verify_team_docs.py", 're.compile(r"(?i)\\bshared\\s+(?:Google\\s+)?Drive\\b"),', 're.compile(r"(?i)\\bNO_DRIVE\\b"),'),
    ("M11_drop_readme_11_chk", "verify_team_docs.py", 'if "11" not in patched["README.md"] or "neon/work" not in patched["README.md"]:', "if False:"),
    ("M12_drop_handoff_chk", "verify_team_docs.py", 'if "neon/work" not in patched["HANDOFF.md"] or "verify_delivery.py" not in patched["HANDOFF.md"]:', "if False:"),
    ("M13_drop_team_readme_chk", "verify_team_docs.py", 'if "11-developer" not in patched["team/README.md"] or "neon/work" not in patched["team/README.md"]:', "if False:"),
    ("M14_drop_log_chk", "verify_team_docs.py", 'if "neon/work" not in patched["INTEGRATION_LOG.md"] or "verify_delivery.py" not in patched["INTEGRATION_LOG.md"]:', "if False:"),
    ("M15_allow_cr_in_adr", "verify_team_docs.py", 'if "\\r" in adr_text:', "if False:"),
    ("M16_drop_owner_chk", "verify_team_docs.py", '("owner_founder", "owner:" in low and "founder" in low),', '("owner_founder", True),'),
    ("M17_drop_deferred_chk", "verify_team_docs.py", '("java_mysql_deferred", "java" in low and "mysql" in low and "deferred" in low),', '("java_mysql_deferred", True),'),
    ("M18_drop_horizontal_risk", "verify_team_docs.py", '("risk_no_horizontal_scale", "horizontal" in low),', '("risk_no_horizontal_scale", True),'),
    ("M19_drop_triggers_chk", "verify_team_docs.py", '("revisit_triggers_section", "triggers for revisiting" in low and "p95 > 300 ms" in low and "sqlite_busy" in low),', '("revisit_triggers_section", True),'),
    ("M20_drop_adr_overclaim", "verify_team_docs.py", "if m:" + chr(10) + "            issues.append(f\"ADR-014 contains forbidden claim: {m.group(0)!r}\")", "if False:" + chr(10) + "            pass"),
    ("M21_corrupt_adr_owner", "ADR-014_stack-decision.md", "- **Owner:** Founder (Kunal Kushwah)", "- **Owner:** Anonymous"),
    ("M22_corrupt_patch_file", "DOC_HYGIENE.patch", "+++ INTEGRATION_LOG.md", "+++ WRONG_LOG.md"),
]


def main() -> int:
    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        tmp_root = Path(td) / "team"
        shutil.copytree(TEAM_DIR, tmp_root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        # Remove baseline files if copied from repo so mutation test mimics isolated Z3 folder
        for bname in ("README.md", "ADR-011_order-dependent-results.md", "ADR-012_set-off-ownership.md"):
            bp = tmp_root / bname
            if bp.is_file():
                bp.unlink()
        test_copy = tmp_root / "test_team_docs.py"

        for mid, rel_file, old, new in MUTATIONS:
            target = tmp_root / rel_file
            orig = target.read_text(encoding="utf-8")
            assert old in orig, f"{mid}: target snippet not found in {rel_file}"
            target.write_text(orig.replace(old, new, 1), encoding="utf-8", newline="\n")
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", "-B", str(test_copy)],
                    cwd=str(tmp_root),
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                if proc.returncode != 0:
                    killed += 1
                else:
                    survived.append(mid)
            finally:
                target.write_text(orig, encoding="utf-8", newline="\n")

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print("SURVIVED:", ", ".join(survived))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
