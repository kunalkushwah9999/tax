#!/usr/bin/env python3
"""L2 mutation check for qa/verify_delivery.py and its vd_*.py modules. Standard library only.

Plants deliberate bugs (one text edit each) in a temporary copy of qa/, runs the tests there and
expects them to fail. A mutant that passes all tests is a SURVIVOR and is listed honestly.

usage: python3 -I -B qa/check_mutations.py [RESULT.json]    (default: qa/mutation_results.json)
       python3 -I -B qa/check_mutations.py --validate        (only check that every edit applies once)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QA = Path(__file__).resolve().parent
SOURCES = ["verify_delivery.py", "vd_core.py", "vd_archive.py", "vd_scan.py", "vd_checks.py", "vd_run.py"]
TIMEOUT = 300
RUNNER = ("import os,sys,unittest;sys.path.insert(0,sys.argv[1]);"
          "suite=unittest.defaultTestLoader.loadTestsFromNames(sys.argv[2:]);"
          "result=unittest.TextTestRunner(stream=open(os.devnull,'w'),failfast=True).run(suite);"
          "sys.exit(0 if result.wasSuccessful() else 1)")

ZV, RV = "test_verify_delivery.ZipVectors.test_", "test_verify_delivery.RepoVectors.test_"
UNITS, HOSTILE, PROPS, SEC = "test_units.", "test_hostile.", "test_properties.", "test_verify_delivery.Security."
CLI = "test_verify_delivery.CommandLine."

# (id, file, [(old, new), ...], what, [targeted tests])
MUTANTS = [
    ("M01", "vd_archive.py", [('    if ".." in parts:', '    if False and ".." in parts:')], "path traversal check disabled", [ZV + "V02"]),
    ("M02", "vd_archive.py", [('normal.startswith("/") or re.match(r"^[A-Za-z]:", normal)', 're.match(r"^[A-Za-z]:", normal)')], "leading slash no longer absolute", [ZV + "V03"]),
    ("M03", "vd_archive.py", [(' or re.match(r"^[A-Za-z]:", normal)', "")], "drive letter no longer absolute", [ZV + "V04"]),
    ("M04", "vd_archive.py", [('    if "\\\\" in raw:', "    if False:")], "backslash names allowed", [UNITS + "NamesAndPaths.test_table"]),
    ("M05", "vd_archive.py", [("            if kind == stat.S_IFLNK:", "            if False:")], "symlinks allowed", [ZV + "V05"]),
    ("M06", "vd_archive.py", [("            elif kind not in (0, stat.S_IFREG, stat.S_IFDIR):", "            elif False:")], "device/pipe entries allowed", [HOSTILE + "MoreArchiveShapes.test_special_file_entry_is_refused"]),
    ("M07", "vd_archive.py", [("            if info.flag_bits & 0x41:", "            if False:")], "encrypted entries allowed", [ZV + "V53"]),
    ("M08", "vd_archive.py", [("            if key in seen:", "            if False:")], "duplicate entries allowed", [ZV + "V13"]),
    ("M09", "vd_archive.py", [('key = raw.replace("\\\\", "/").rstrip("/").lower()', 'key = raw.replace("\\\\", "/").rstrip("/")')], "duplicate check is case sensitive", [ZV + "V13"]),
    ("M10", "vd_archive.py", [("            if not is_dir and suffix in NESTED_EXT:", "            if False:")], "archive extensions allowed", [HOSTILE + "MoreArchiveShapes.test_archive_extensions_are_refused_even_when_the_content_is_plain_text"]),
    ("M11", "vd_archive.py", [("            if magic and not (magic == \"zip\" and suffix in OFFICE_EXT):", "            if False:")], "archive magic bytes ignored", [ZV + "V07"]),
    ("M12", "vd_archive.py", [('not (magic == "zip" and suffix in OFFICE_EXT)', 'not (magic == "zip" and suffix in {".none"})')], "office files refused as nested zips", [HOSTILE + "MoreArchiveShapes.test_office_files_are_scanned_inside_not_refused"]),
    ("M13", "vd_archive.py", [("        if len(infos) > limits.max_files:", "        if len(infos) > limits.max_files * 10:")], "file count limit 10x too high", [ZV + "V08"]),
    ("M14", "vd_archive.py", [("        if declared > limits.max_total_bytes:", "        if declared > limits.max_total_bytes * 1000:"), ("                        if total > limits.max_total_bytes:", "                        if total > limits.max_total_bytes * 1000:")], "both size guards 1000x too high", [ZV + "V09"]),
    ("M15", "vd_archive.py", [("and info.file_size / info.compress_size > limits.ratio):", "and info.file_size / info.compress_size > limits.ratio * 100000):")], "compression ratio note never fires", [HOSTILE + "BadArchives.test_high_compression_ratio_is_a_note_not_a_crash"]),
    ("M16", "vd_archive.py", [('        elif WINDOWS_RESERVED.match(part):', "        elif False:")], "Windows device names allowed", [HOSTILE + "BadArchives.test_hostile_entry_names"]),
    ("M17", "vd_checks.py", [('    unlisted = sorted(f for f in scope if f not in covered and PurePosixPath(f).name != "MANIFEST.sha256")', "    unlisted = []")], "unlisted files not reported", [ZV + "V20"]),
    ("M18", "vd_checks.py", [("if sha_of(rel) == entry.sha), None)", "if True), None)")], "manifest hash never compared", [ZV + "V18"]),
    ("M19", "vd_checks.py", [("            if chosen[1] is not None and chosen[1] != actual:", "            if False:")], "manifest size never compared", [ZV + "V21"]),
    ("M20", "vd_checks.py", [('or ".." in path.split("/")', "")], "'..' allowed in manifest paths", [HOSTILE + "BadFiles.test_each_manifest_path_that_tries_to_escape_is_reported"]),
    ("M21", "vd_checks.py", [('        if lowered == "taxdesk" or lowered.startswith("taxdesk/"):', '        if name.startswith("taxdesk/"):')], "taxdesk guard is case sensitive", [ZV + "V14"]),
    ("M22", "vd_checks.py", [("        if name in legacy:", "        if False:")], "legacy envelope not recognised", [ZV + "V51"]),
    ("M23", "vd_checks.py", [("            if not any(match_entry(entry, name) for entry in allowed):", "            if False:")], "namespace never enforced", [ZV + "V16"]),
    ("M24", "vd_checks.py", [("    return len(tops) == 1 and any(\"/\" in n for n in names) and next(iter(tops)) not in known_roots", "    return False")], "wrapper folder not detected", [ZV + "V41"]),
    ("M25", "vd_checks.py", [("            if path not in files:", "            if False:")], "report/handoff never required", [ZV + "V40"]),
    ("M26", "vd_checks.py", [("    if computed != seal:", "    if False:")], "sealed tree never compared", [RV + "R02"]),
    ("M27", "vd_checks.py", [('    severity = None if strict else "S3"', "    severity = None")], "repo-mode unlisted file is a blocker", [RV + "R06"]),
    ("M28", "vd_checks.py", [("items.sort(key=lambda item: item[0].encode())", 'items.sort(key=lambda item: item[0].rstrip("/").encode())')], "tree hash ignores git's folder ordering", [PROPS + "AlgorithmProperties.test_tree_hash_matches_git_for_random_trees"]),
    ("M29", "vd_scan.py", [('PAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHLJPT]', 'PAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}[A-Z]')], "PAN holder-type letter not checked", [ZV + "V28"]),
    ("M30", "vd_scan.py", [("        if verhoeff_ok(digits):", "        if True:")], "Aadhaar check digit not used", [ZV + "V28"]),
    ("M31", "vd_scan.py", [("        if email_is_synthetic(domain):\n            continue", "        if False:\n            continue")], "reserved e-mail domains flagged", [ZV + "V30"]),
    ("M32", "vd_scan.py", [('DRIVE_LINK = re.compile(r"\\b(?:drive|docs)"', 'DRIVE_LINK = re.compile(r"\\b(?:drive)"')], "Docs links not detected", [UNITS + "Scanners.test_drive"]),
    ("M33", "vd_scan.py", [('"KEY-----")\nTOKENS', '"KEYS-----")\nTOKENS')], "private key block pattern broken", [ZV + "V24"]),
    ("M34", "vd_scan.py", [('IA)[0-9A-Z]{16}\\b")', 'IA)[0-9A-Z]{17}\\b")')], "AWS key length wrong", [ZV + "V25"]),
    ("M35", "vd_scan.py", [("            if key in seen:\n                duplicates.append(key)", "            if False:\n                duplicates.append(key)")], "duplicate JSON keys ignored", [ZV + "V32"]),
    ("M36", "vd_scan.py", [("    def constant(name):\n        nonfinite.append(name)\n        return None", "    def constant(name):\n        return None")], "NaN/Infinity constants not recorded", [HOSTILE + "BadFiles.test_number_forms_in_json"]),
    ("M37", "vd_scan.py", [("            elif isinstance(node, _Float) and money_like(key):", "            elif False:")], "float money never flagged", [ZV + "V34"]),
    ("M38", "vd_scan.py", [('"independentlyapproved", "filingready", ', '"independentlyapproved", ')], "filing_ready not a claim flag", [ZV + "V22"]),
    ("M39", "vd_scan.py", [('BANNED_STATUS = {"APPROVED", ', "BANNED_STATUS = {")], "status APPROVED allowed", [ZV + "V23"]),
    ("M40", "vd_scan.py", [("    return NEGATION.search(context) is not None", "    return False")], "negation never recognised", [ZV + "V44"]),
    ("M41", "vd_scan.py", [("    return NEGATION.search(context) is not None", "    return True")], "everything counts as negated", [ZV + "V43"]),
    ("M42", "vd_scan.py", [("and abs(node.value) >= 1000 and id(node) not in exempt", "and abs(node.value) >= 10**9 and id(node) not in exempt")], "integer legal-literal threshold too high", [UNITS + "Scanners.test_python_rules"]),
    ("M43", "vd_scan.py", [("                if value.is_finite() and value not in ALLOWED_DECIMALS:", "                if False:")], "Decimal literals never flagged", [ZV + "V36"]),
    ("M44", "vd_scan.py", [("            if isinstance(node.value, float):\n                floats.append(node.lineno)", "            if False:\n                floats.append(node.lineno)")], "float literals not flagged", [ZV + "V35"]),
    ("M45", "vd_scan.py", [("                if stdlib is not None and top not in stdlib and top not in local_modules:", "                if False:")], "third-party imports allowed", [ZV + "V42"]),
    ("M46", "vd_scan.py", [("        if PLACEHOLDER.search(value) or len(set(value)) < 3:", "        if False:")], "placeholder secrets flagged", [UNITS + "Scanners.test_assignment_heuristic_skips_placeholders"]),
    ("M47", "vd_scan.py", [("        if seen < MAX_PER_CODE:", "        if True:")], "no cap on findings per file", [HOSTILE + "BadFiles.test_flood_of_findings_is_capped_per_file"]),
    ("M48", "vd_scan.py", [("        if at_signs > MAX_AT_SIGNS:", "        if False:")], "e-mail scan never stops early", [HOSTILE + "BadFiles.test_a_megabyte_of_at_signs_stops_early"]),
    ("M49", "vd_core.py", [("    if totals[S1]:\n        return REJECT", "    if totals[S1] > 99:\n        return REJECT")], "S1 no longer rejects", [ZV + "V02"]),
    ("M50", "vd_core.py", [("    if totals[S2] or totals[S3]:", "    if totals[S3]:")], "S2 no longer needs fixes", [UNITS + "Waivers.test_verdict_rules"]),
    ("M51", "vd_core.py", [("    if not CODES[waiver[\"code\"]][1]:", "    if False:")], "non-waivable codes can be waived", [ZV + "V49"]),
    ("M52", "vd_core.py", [('    if not waiver["path"].strip("*/"):', "    if False:")], "waiver for every path allowed", [UNITS + "Waivers.test_invalid_waivers_are_ignored_and_reported"]),
    ("M53", "vd_core.py", [("    if len(waiver[\"reason\"].strip()) < 10:", "    if False:")], "waiver without a real reason allowed", [UNITS + "Waivers.test_invalid_waivers_are_ignored_and_reported"]),
    ("M54", "vd_core.py", [("            if datetime.date.fromisoformat(str(expires)) < today:", "            if datetime.date.fromisoformat(str(expires)) > today:")], "expiry reversed", [UNITS + "Waivers.test_invalid_waivers_are_ignored_and_reported"]),
    ("M55", "vd_core.py", [('            if needle and needle not in finding.context:\n                continue', '            if False:\n                continue')], "line_contains ignored", [UNITS + "Waivers.test_valid_waiver_applies_only_to_its_path_and_line"]),
    ("M56", "vd_core.py", [("        return [f for f in self if not f.waived]", "        return list(self)")], "waived findings still count", [ZV + "V47"]),
    ("M57", "vd_core.py", [("    if text.isascii() and text.isprintable():\n        return text", "    return text")], "hostile names printed raw", [HOSTILE + "BadArchives.test_hostile_entry_names"]),
    ("M58", "vd_run.py", [("    elif result.returncode != 0:\n        if ran == 0", "    elif False:\n        if ran == 0")], "test failures ignored", [ZV + "V37"]),
    ("M59", "vd_run.py", [("    if result.timed_out:\n        findings.add(\"TESTS_TIMEOUT\"", "    if False:\n        findings.add(\"TESTS_TIMEOUT\"")], "test timeouts ignored", [ZV + "V38"]),
    ("M60", "vd_run.py", [("    return env\n\n\ndef _kill_group", "    return dict(os.environ)\n\n\ndef _kill_group")], "delivered tests see the CI environment", [ZV + "V50"]),
    ("M61", "vd_run.py", [("            os.killpg(proc.pid, signal.SIGKILL)", "            os.kill(proc.pid, signal.SIGKILL)")], "only the parent process is killed", [SEC + "test_timeout_kills_the_whole_process_tree"]),
    ("M62", "vd_run.py", [("        if claimed[0] > planted or claimed[1] > killed:", "        if False:")], "inflated mutation claims accepted", [ZV + "V39"]),
    ("M63", "vd_run.py", [("and hashlib.sha256(target.read_bytes()).hexdigest() != digest:", "and hashlib.sha256(target.read_bytes()).hexdigest() == digest:")], "stale-result check reversed", [ZV + "V01"]),
    ("M64", "vd_run.py", [("    if planted < MIN_MUTANTS:", "    if False:")], "fewer than 25 mutants accepted", [ZV + "V55"]),
    ("M65", "vd_run.py", [("    if result.returncode != 0 or survivors:", "    if False:")], "surviving mutants accepted", [ZV + "V60"]),
    ("M66", "vd_run.py", [("    if changed and not result.timed_out:", "    if False:")], "tests that write into the pack accepted", [SEC + "test_a_delivered_test_that_writes_into_the_pack_is_reported"]),
    ("M67", "verify_delivery.py", [("            if not extracted.safe:\n                findings.add(\"EXEC_BLOCKED\"", "            if False:\n                findings.add(\"EXEC_BLOCKED\"")], "code from an unsafe archive is run", [SEC + "test_unsafe_archive_never_executes_delivered_code"]),
    ("M68", "verify_delivery.py", [("            elif not opts.execute:\n                findings.add(\"EXEC_SKIPPED\"", "            elif False:\n                findings.add(\"EXEC_SKIPPED\"")], "skipped tests do not count", [ZV + "V46"]),
    ("M69", "verify_delivery.py", [("    apply_waivers(findings, opts.waivers)", "    apply_waivers(findings, [])")], "trusted waivers never applied", [ZV + "V47"]),
    ("M70", "verify_delivery.py", [("                        if trusted is None or not trusted.exists() or trusted.read_bytes() != (extracted.root / rel).read_bytes():", "                        if False:")], "changes to the gate's own config not flagged", [ZV + "V56"]),
    ("M71", "verify_delivery.py", [("EXIT = {ACCEPT: 0, ACCEPT_WITH_FIXES: 1, REJECT: 2}", "EXIT = {ACCEPT: 0, ACCEPT_WITH_FIXES: 1, REJECT: 1}")], "REJECT exits like ACCEPT_WITH_FIXES", [CLI + "test_exit_codes_and_five_line_summary"]),
    ("M72", "verify_delivery.py", [('    return 0 if (args.fail_on == "reject" and code == 1) else code', "    return code")], "--fail-on reject ignored", [CLI + "test_exit_codes_and_five_line_summary"]),
    ("M73", "verify_delivery.py", [('        if "pack.json" not in names:', "        if False:")], "pack.json not required", [ZV + "V57"]),
    ("M74", "verify_delivery.py", [('            if not any(vd_scan.classify(f"{root}/{n}")["test"] and n.startswith("test") for n in python_files):', "            if False:")], "pack code without tests accepted", [ZV + "V58"]),
    ("M75", "verify_delivery.py", [('            if "check_mutations.py" not in names:', "            if False:")], "pack without mutation check accepted", [ZV + "V59"]),
    ("M76", "verify_delivery.py", [("            for member in extracted.files:\n                scan_one(", "            for member in []:\n                scan_one(")], "committed zips not scanned inside", [RV + "R04"]),
    ("M77", "verify_delivery.py", [("        if digest in seen:", "        if False:")], "duplicate committed zips not noticed", [RV + "R08"]),
    ("M78", "verify_delivery.py", [("            if rel.lower().startswith(\"taxdesk/\"):\n                continue", "            if False:\n                continue")], "sealed baseline overlaid in the work copy", [SEC + "test_base_repo_is_overlaid_and_taxdesk_is_never_overwritten"]),
    ("M79", "vd_run.py", [('    if "--out" in source:', "    if False:")], "--out style mutation scripts called wrongly", [UNITS + "Runner.test_mutation_script_calling_styles"]),
    ("M80", "vd_scan.py", [(" or any(h in name for h in hints)", "")], "hostile/invalid file names not recognised", [UNITS + "Scanners.test_deliberately_bad_inputs_are_marked_by_folder_or_file_name"]),
    ("M81", "vd_scan.py", [("forbidden\\w*|banned\\w*", "forbidden|banned")], "FORBIDDEN_WORDS-style names not seen as negation", [UNITS + "Scanners.test_claim_wording_and_negation"]),
    ("M82", "vd_scan.py", [('"image/font/pdf not scanned", severity="S4")', '"image/font/pdf not scanned")')], "images are a minor finding instead of a note", [UNITS + "Scanners.test_media_files_are_a_note_other_binaries_a_minor_finding"]),
    ("M83", "vd_scan.py", [("change|replace|todo", "change|todo")], "REPLACE_ME placeholders flagged as secrets", [UNITS + "Scanners.test_assignment_heuristic_skips_placeholders"]),
    ("M84", "vd_scan.py", [("""                report.add("MONEY_FLOAT", f"'{key[:40]}' = {node!r}", severity="S4" if relaxed else None,
                           context=f"'{key[:40]}' = {node!r}")""", """                report.add("MONEY_FLOAT", f"'{key[:40]}' = {node!r}", severity="S4" if relaxed else None)""")], "JSON money findings carry no context for waivers", [UNITS + "Waivers.test_a_json_money_finding_can_be_waived_by_its_value"]),
    ("M85", "verify_delivery.py", [("    except Exception as exc:  # a bug in this tool must never look like a verdict", "    except ZeroDivisionError as exc:")], "a bug in the tool escapes as a traceback (exit 1)", [CLI + "test_a_bug_inside_the_tool_exits_3_never_like_a_verdict"]),
    ("M86", "verify_delivery.py", [("    if sys.version_info < (3, 10):", "    if sys.version_info < (2, 0):")], "old Python not refused", [CLI + "test_old_python_is_a_tool_error"]),
    ("M87", "verify_delivery.py", [('        print(line, file=sys.stderr if args.json_path == "-" else sys.stdout)', "        print(line)")], "summary mixed into JSON on stdout", [CLI + "test_json_to_stdout_is_pure_json"]),
    ("M88", "verify_delivery.py", [('    if opts.execute and not opts.static_only:\n        print("note: delivered', '    if False:\n        print("note: delivered')], "no warning before running delivered code", [CLI + "test_executing_prints_a_no_sandbox_note_and_no_exec_does_not"]),
    ("M89", "vd_scan.py", [("ca[\\s-]+(?:approved|verified|certified))", "ca[\\s-]*(?:approved|verified|certified))")], "joined tokens such as 'caapproved' count as wording", [UNITS + "Scanners.test_claim_wording_and_negation"]),
    ("M90", "vd_scan.py", [('BIDI = re.compile(r"[\\u202a-\\u202e\\u2066-\\u2069]")', 'BIDI = re.compile(r"[\\u202a-\\u202d]")')], "isolate controls (U+2066..2069) not detected", [UNITS + "Scanners.test_hidden_characters"]),
    ("M91", "vd_scan.py", [('        if match.start() == 0 and match.group() == "\\ufeff":\n            continue', '        if False:\n            continue')], "a leading byte-order mark is flagged", [UNITS + "Scanners.test_hidden_characters"]),
    ("M92", "vd_scan.py", [("    if SENSITIVE_NAME.search(rel):", "    if False:")], "credential-like file names ignored", [ZV + "V63"]),
    ("M93", "vd_scan.py", [("example$|sample$|template$|dist$", "example$")], ".env.sample / .env.template flagged", [UNITS + "Scanners.test_credential_like_file_names"]),
    ("M94", "vd_scan.py", [("    if not binary:\n        scan_hidden(text, report, index)", "    if False:\n        scan_hidden(text, report, index)")], "hidden characters never scanned", [ZV + "V61"]),
    ("M95", "vd_archive.py", [('    if head.startswith(b"\\x7fELF"):', '    if False:')], "ELF binaries not recognised", [ZV + "V62"]),
    ("M96", "vd_archive.py", [("            if program or suffix in EXECUTABLE_EXT:", "            if program:")], "executable extensions ignored", [HOSTILE + "MoreArchiveShapes.test_executable_formats_are_recognised_by_content_and_by_name"]),
    ("M97", "vd_archive.py", [('        if offset + 4 <= len(head) and head[offset:offset + 4] == b"PE\\0\\0":', "        if True:")], "any MZ text is treated as a Windows program", [HOSTILE + "MoreArchiveShapes.test_executable_formats_are_recognised_by_content_and_by_name"]),
]


def run(command, cwd, timeout=TIMEOUT):
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                              env={"PATH": os.environ.get("PATH", os.defpath), "LANG": "C.UTF-8"})
        return done.returncode, done.stdout + done.stderr
    except subprocess.TimeoutExpired:
        return -9, "timeout"


def make_copy(destination: Path) -> Path:
    shutil.copytree(QA, destination, ignore=shutil.ignore_patterns("__pycache__", "mutation_results.json", "MANIFEST.sha256", "perf", "defects"))
    return destination


def apply_edits(copy: Path, file: str, edits) -> str:
    path = copy / file
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        if text.count(old) != 1:
            return f"edit applies {text.count(old)} times: {old[:60]!r}"
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    return ""


def full_suite(copy: Path):
    return run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-p", "test*.py", "-f"], copy)


def try_mutant(mutant) -> dict:
    ident, file, edits, what, targets = mutant
    with tempfile.TemporaryDirectory(prefix="vdmut_") as tmp:
        copy = make_copy(Path(tmp) / "qa")
        problem = apply_edits(copy, file, edits)
        row = {"id": ident, "file": file, "what": what}
        if problem:
            return {**row, "status": "INVALID", "by": problem}
        code, output = run([sys.executable, "-I", "-B", "-c", RUNNER, str(copy / "tests"), *targets], copy)
        if code != 0:
            return {**row, "status": "KILLED", "by": "targeted test" + (" (timeout)" if code == -9 else "")}
        code, output = full_suite(copy)
        if code != 0:
            return {**row, "status": "KILLED", "by": "full suite (targeted test did not notice)"}
        return {**row, "status": "SURVIVED", "by": ""}


def main(argv) -> int:
    validate = "--validate" in argv
    paths = [a for a in argv if not a.startswith("--")]
    target = Path(paths[0]) if paths else QA / "mutation_results.json"
    ids = [m[0] for m in MUTANTS]
    assert len(ids) == len(set(ids)), "duplicate mutant ids"
    if validate:
        with tempfile.TemporaryDirectory(prefix="vdmut_") as tmp:
            bad = []
            for ident, file, edits, what, _ in MUTANTS:
                copy = make_copy(Path(tmp) / ident)
                problem = apply_edits(copy, file, edits)
                if problem:
                    bad.append(f"{ident}: {problem}")
        print("\n".join(bad) if bad else f"all {len(MUTANTS)} edits apply exactly once")
        return 1 if bad else 0
    with tempfile.TemporaryDirectory(prefix="vdmut_") as tmp:
        base_code, base_out = full_suite(make_copy(Path(tmp) / "base"))
    ran = re.search(r"Ran (\d+) tests", base_out)
    baseline_tests = int(ran.group(1)) if ran else 0
    if base_code != 0:
        print("baseline suite fails; fix the tests first\n" + base_out[-1500:])
        return 2
    with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 1))) as pool:
        rows = list(pool.map(try_mutant, MUTANTS))
    killed = [r for r in rows if r["status"] == "KILLED"]
    survivors = [r["id"] for r in rows if r["status"] == "SURVIVED"]
    invalid = [r["id"] for r in rows if r["status"] == "INVALID"]
    result = {
        "pack_id": "QA_VERIFY_DELIVERY", "tool": "qa/verify_delivery.py",
        "command": "python3 -I -B qa/check_mutations.py", "python": sys.version.split()[0],
        "baseline_tests_run": baseline_tests, "baseline_failures": 0,
        "mutants_planted": len(MUTANTS) - len(invalid), "mutants_killed": len(killed),
        "survivors": survivors, "invalid_mutants": invalid, "mutants": rows,
        "file_hashes": {name: hashlib.sha256((QA / name).read_bytes()).hexdigest() for name in sorted(SOURCES)},
    }
    target.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(f"baseline: {baseline_tests} tests | mutants planted {result['mutants_planted']}, killed {len(killed)}, "
          f"survived {survivors}, invalid {invalid}")
    for row in rows:
        print(f"  {row['id']} {row['status']:<8} {row['file']:<18} {row['what']}" + (f"  [{row['by']}]" if row["status"] != "KILLED" else ""))
    return 0 if not survivors and not invalid else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
