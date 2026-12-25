"""Read-only rulepack intake gate CLI & library for TaxDesk (Python stdlib only)."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
ICI_0_1_PATH = REPO_ROOT / "rulepacks" / "_contracts" / "ICI_0_1" / "reference_model.py"
COMPUTE_RESULT_PATH = REPO_ROOT / "rulepacks" / "_contracts" / "COMPUTE_RESULT_V1" / "reference_model.py"

REQUIRED_LAYOUT_FILES = (
    "SPEC.md",
    "DESIGN.md",
    "DECISIONS.md",
    "GAPS.md",
    "OPEN_QUESTIONS.md",
    "pack.json",
    "sources.json",
    "reference_model.py",
    "scenarios.json",
    "test_pack.py",
    "check_mutations.py",
    "make_manifest.py",
    "MANIFEST.sha256",
)

ALLOWED_READING_LEVELS = (
    "PRIMARY_TEXT_READ",
    "EXCERPT",
    "SECONDARY_SOURCE",
    "OFFICIAL_SUMMARY_READ",
    "MEMORY_ONLY",
    "NEEDS_VERIFICATION",
)

RE_PACK_ID = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
RE_HEX64 = re.compile(r"^[0-9a-f]{64}$")

BANNED_NETWORK_MODULES = frozenset({
    "urllib",
    "http",
    "requests",
    "httpx",
    "aiohttp",
    "socket",
    "ftplib",
    "smtplib",
    "telnetlib",
    "ssl",
    "poplib",
    "imaplib",
    "xmlrpc",
    "asyncio",
})
BANNED_RUNTIME_PROCESS_MODULES = frozenset({
    "subprocess",
    "multiprocessing",
    "pty",
    "ctypes",
})
BANNED_DYNAMIC_CALLS = frozenset({"eval", "exec", "compile", "__import__"})
BANNED_OS_CALLS = frozenset({"system", "popen", "spawnl", "spawnle", "spawnlp", "spawnv", "spawnve", "spawnvp"})

STANDARD_HOSTILE_INPUTS: tuple[tuple[str, Any], ...] = (
    ("none_top", None),
    ("list_top", []),
    ("str_top", "hostile"),
    ("int_top", 12345),
    ("empty_obj", {}),
    ("float_money", {"period": "FY2025-26", "regime": "NEW", "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": 1.5}], "gross": 1.5}),  # not money
    ("negative_money", {"period": "FY2025-26", "regime": "NEW", "amount": "-1.00", "gross_salary_before_standard_deduction": "-1.00"}),
    ("trailing_newline_money", {"period": "FY2025-26", "regime": "NEW", "amount": "100.00\n"}),
    ("exponent_money", {"period": "FY2025-26", "regime": "NEW", "amount": "1e3"}),
    ("unicode_digits_money", {"period": "FY2025-26", "regime": "NEW", "amount": "\u0967\u0966\u0966.00"}),
    ("unknown_enum_key", {"period": "FY2025-26", "regime": "BOGUS", "__unexpected__": True}),
    ("deep_nesting", (lambda: (d := {}, [d := {"n": d} for _ in range(50)], d)[-1])()),
)


class IntakeError(Exception):
    """Raised when strict JSON parsing rejects hostile floats or duplicate keys."""


def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise IntakeError(f"Duplicate JSON key: {k!r}")
        out[k] = v
    return out


def _reject_float_json(token: str) -> Any:
    raise IntakeError(f"Forbidden JSON float literal: {token!r}")


def _reject_const_json(token: str) -> Any:
    raise IntakeError(f"Forbidden JSON non-finite constant: {token!r}")


def _parse_json_strict(path: Path) -> Any:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise IntakeError(f"UTF-8 BOM forbidden in {path.name}")
    text = raw.decode("utf-8")
    return json.loads(
        text,
        parse_float=_reject_float_json,
        parse_constant=_reject_const_json,
        object_pairs_hook=_no_dup_pairs,
    )


def _walk_false_claims(obj: Any, path: str, violations: list[str]) -> int:
    count = 0
    if isinstance(obj, dict):
        for k, v in obj.items():
            sub_p = f"{path}.{k}"
            if k in ("claims", "claim_flags") and isinstance(v, dict):
                for ck, cv in v.items():
                    count += 1
                    if cv is not False:
                        violations.append(f"{sub_p}.{ck}={cv!r} (must be false)")
            elif isinstance(v, (dict, list)):
                count += _walk_false_claims(v, sub_p, violations)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            count += _walk_false_claims(item, f"{path}[{idx}]", violations)
    return count


def _check_layout(pack_dir: Path) -> tuple[bool, str]:
    missing: list[str] = []
    empty: list[str] = []
    symlinks: list[str] = []
    for rel in REQUIRED_LAYOUT_FILES:
        p = pack_dir / rel
        if p.is_symlink():
            symlinks.append(rel)
        elif not p.is_file():
            missing.append(rel)
        elif p.stat().st_size == 0:
            empty.append(rel)
    for sub in ("examples/valid", "examples/invalid"):
        sd = pack_dir / sub
        if not sd.is_dir():
            missing.append(f"{sub}/")
        else:
            jsons = [f for f in sd.glob("*.json") if f.is_file()]
            if not jsons:
                missing.append(f"{sub}/*.json")
    issues: list[str] = []
    if missing:
        issues.append("missing: " + ", ".join(missing))
    if empty:
        issues.append("empty: " + ", ".join(empty))
    if symlinks:
        issues.append("symlink: " + ", ".join(symlinks))
    if issues:
        return False, "; ".join(issues)
    v_cnt = len(list((pack_dir / "examples" / "valid").glob("*.json")))
    i_cnt = len(list((pack_dir / "examples" / "invalid").glob("*.json")))
    return True, f"all 13 files + examples (valid={v_cnt}, invalid={i_cnt})"


def _check_pack_json(pack_dir: Path) -> tuple[bool, str, dict[str, Any] | None]:
    p = pack_dir / "pack.json"
    if not p.is_file():
        return False, "missing pack.json", None
    try:
        doc = _parse_json_strict(p)
    except Exception as exc:
        return False, f"invalid pack.json: {exc}", None
    if not isinstance(doc, dict):
        return False, "pack.json root must be object", None

    errs: list[str] = []
    pid = doc.get("pack_id") or doc.get("id")
    if not isinstance(pid, str) or not RE_PACK_ID.fullmatch(pid):
        errs.append(f"invalid pack_id/id {pid!r}")
    pver = doc.get("version") or doc.get("pack_version")
    if not isinstance(pver, str) or not pver.strip():
        errs.append("missing version/pack_version")
    if doc.get("status") != "DRAFT_UNAPPROVED":
        errs.append(f"status must be 'DRAFT_UNAPPROVED', got {doc.get('status')!r}")
    if "period" not in doc:
        errs.append("missing period")

    claim_map = doc.get("claims") if isinstance(doc.get("claims"), dict) else doc.get("claim_flags")
    if not isinstance(claim_map, dict) or not claim_map:
        errs.append("missing non-empty claims/claim_flags object")

    violations: list[str] = []
    flag_cnt = _walk_false_claims(doc, "pack", violations)
    if flag_cnt == 0:
        errs.append("no boolean claim flags found")
    if violations:
        errs.append("true/bad claim flags: " + ", ".join(violations))

    if errs:
        return False, "; ".join(errs), doc
    return True, f"id={pid} v={pver} DRAFT_UNAPPROVED claims={flag_cnt} (all false)", doc


def _check_manifest_both_ways(pack_dir: Path, repo_root: Path) -> tuple[bool, str]:
    mpath = pack_dir / "MANIFEST.sha256"
    if not mpath.is_file():
        return False, "missing MANIFEST.sha256"
    raw = mpath.read_bytes()
    if b"\r" in raw:
        return False, "CRLF forbidden in MANIFEST.sha256"
    lines = [ln for ln in raw.decode("utf-8").splitlines() if ln.strip()]
    if not lines:
        return False, "empty MANIFEST.sha256"

    listed_rel_to_pack: set[str] = set()
    std_order: list[str] = []
    problems: list[str] = []
    for idx, ln in enumerate(lines, start=1):
        m2 = ln.split("  ")
        if len(m2) == 2 and RE_HEX64.fullmatch(m2[0]) and not m2[1].startswith(" "):
            digest, rel_str = m2[0], m2[1]
            # Standard format is relative to pack_dir (e.g. examples/valid/V01.json)
            if "\\" in rel_str or rel_str.startswith("/") or ".." in Path(rel_str).parts:
                problems.append(f"line {idx}: unsafe path {rel_str!r}")
                continue
            target = pack_dir / rel_str
            if rel_str in listed_rel_to_pack:
                problems.append(f"duplicate manifest entry {rel_str}")
                continue
            listed_rel_to_pack.add(rel_str)
            std_order.append(rel_str)
            if not target.is_file():
                problems.append(f"missing target: {rel_str}")
            elif hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                problems.append(f"sha256 mismatch: {rel_str}")
            continue

        # Support legacy 3-column repo-relative format ("<sha256> [ ]<size> [ ]<repo_rel>")
        tokens = ln.split()
        if len(tokens) == 3 and RE_HEX64.fullmatch(tokens[0]) and tokens[1].isascii() and tokens[1].isdigit():
            digest, size_str, repo_rel = tokens
            fpath = (repo_root / repo_rel).resolve()
            try:
                rel_pack = fpath.relative_to(pack_dir.resolve()).as_posix()
            except ValueError:
                problems.append(f"line {idx}: path escapes pack dir {repo_rel!r}")
                continue
            if rel_pack in listed_rel_to_pack:
                problems.append(f"duplicate manifest entry {rel_pack}")
                continue
            listed_rel_to_pack.add(rel_pack)
            if not fpath.is_file():
                problems.append(f"missing target: {rel_pack}")
            else:
                b = fpath.read_bytes()
                if len(b) != int(size_str) or hashlib.sha256(b).hexdigest() != digest:
                    problems.append(f"sha256/size mismatch: {rel_pack}")
            continue

        problems.append(f"line {idx}: malformed manifest entry {ln!r}")

    if std_order and std_order != sorted(std_order):
        problems.append("MANIFEST.sha256 entries are not sorted")

    # Reverse check: every file on disk (excluding MANIFEST.sha256 and __pycache__) must be listed
    disk_files: set[str] = set()
    for p in sorted(pack_dir.rglob("*")):
        if "__pycache__" in p.parts or p.name == ".DS_Store":
            continue
        if p.is_symlink():
            problems.append(f"symlink forbidden on disk: {p.relative_to(pack_dir).as_posix()}")
            continue
        if p.is_file():
            rel = p.relative_to(pack_dir).as_posix()
            if rel != "MANIFEST.sha256":
                disk_files.add(rel)

    unlisted = sorted(disk_files - listed_rel_to_pack)
    extra = sorted(listed_rel_to_pack - disk_files)
    if unlisted:
        problems.append(f"unlisted disk files ({len(unlisted)}): {', '.join(unlisted[:5])}")
    if extra:
        problems.append(f"stale manifest entries ({len(extra)}): {', '.join(extra[:5])}")

    if problems:
        return False, "; ".join(problems[:5])
    return True, f"both-ways verified: {len(disk_files)} files == {len(listed_rel_to_pack)} manifest entries"


def _load_sources_map(pack_dir: Path) -> tuple[dict[str, str], list[str]]:
    spath = pack_dir / "sources.json"
    if not spath.is_file():
        return {}, ["missing sources.json"]
    try:
        sdoc = _parse_json_strict(spath)
    except Exception as exc:
        return {}, [f"invalid sources.json: {exc}"]

    src_map: dict[str, str] = {}
    bad: list[str] = []

    def _ingest_list(items: list[Any]) -> None:
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            sid = str(item.get("id") or item.get("source_id") or f"SRC_{idx}")
            rl = item.get("reading_level") or item.get("reading")
            if rl in ALLOWED_READING_LEVELS:
                src_map[sid] = str(rl)
            else:
                bad.append(f"sources[{idx}] bad reading level {rl!r}")

    if isinstance(sdoc, list):
        _ingest_list(sdoc)
    elif isinstance(sdoc, dict):
        container = sdoc.get("sources") if isinstance(sdoc.get("sources"), (dict, list)) else sdoc
        if isinstance(container, dict):
            for sid, item in container.items():
                if not isinstance(item, dict):
                    continue
                rl = item.get("reading_level") or item.get("reading")
                if rl in ALLOWED_READING_LEVELS:
                    src_map[str(sid)] = str(rl)
                else:
                    bad.append(f"sources.{sid} bad reading level {rl!r}")
        elif isinstance(container, list):
            _ingest_list(container)
    return src_map, bad


def _check_citations_and_reading(pack_dir: Path, pack_doc: dict[str, Any] | None) -> tuple[bool, str, dict[str, int]]:
    hist: Counter[str] = Counter({lvl: 0 for lvl in ALLOWED_READING_LEVELS})
    src_map, src_bad = _load_sources_map(pack_dir)
    issues = list(src_bad)
    checked_params = 0

    def _record(lvl: str) -> None:
        hist[lvl] += 1

    # Pattern A: rules.json (list of rule objects or dict with rules/parameters)
    rpath = pack_dir / "rules.json"
    if rpath.is_file():
        try:
            rdoc = _parse_json_strict(rpath)
        except Exception as exc:
            return False, f"invalid rules.json: {exc}", dict(hist)
        rules_list = rdoc if isinstance(rdoc, list) else (rdoc.get("rules") if isinstance(rdoc, dict) and isinstance(rdoc.get("rules"), list) else [])
        for r in rules_list:
            if not isinstance(r, dict):
                continue
            rid = str(r.get("rule_id") or r.get("id") or "rule")
            lb = r.get("legal_basis")
            has_both_acts = False
            if isinstance(lb, dict):
                has_1961 = any(k in lb for k in ("ita_1961", "act_1961", "IT_ACT_1961"))
                has_2025 = any(k in lb for k in ("ita_2025", "act_2025", "IT_ACT_2025"))
                has_both_acts = has_1961 and has_2025
            params_obj = r.get("parameters")
            if isinstance(params_obj, dict) and params_obj:
                for pname, pval in params_obj.items():
                    checked_params += 1
                    p_has_1961 = isinstance(pval, dict) and any(k in pval for k in ("source", "citations", "citation_ita_1961"))
                    p_has_2025 = has_both_acts or (isinstance(pval, dict) and ("citation_ita_2025" in pval or ("citations" in pval and isinstance(pval["citations"], dict) and "IT_ACT_2025" in pval["citations"])))
                    if not (has_both_acts or (p_has_1961 and p_has_2025)):
                        issues.append(f"{rid}.{pname} missing Act 1961/2025 citation")
                    rl = pval.get("reading_level") if isinstance(pval, dict) else None
                    if not rl and isinstance(pval, dict) and isinstance(pval.get("source"), str):
                        rl = src_map.get(pval["source"])
                    if not rl and isinstance(lb, dict) and isinstance(lb.get("ita_1961"), list):
                        for sid in lb["ita_1961"]:
                            if isinstance(sid, str) and sid in src_map:
                                rl = src_map[sid]
                                break
                    if not rl:
                        rl = r.get("reading_level")
                    if rl in ALLOWED_READING_LEVELS:
                        _record(str(rl))
                    else:
                        issues.append(f"{rid}.{pname} missing valid reading_level (resolved={rl!r})")
            elif has_both_acts:
                checked_params += 1
                rl = r.get("reading_level")
                if not rl and isinstance(lb, dict) and isinstance(lb.get("ita_1961"), list):
                    for sid in lb["ita_1961"]:
                        if isinstance(sid, str) and sid in src_map:
                            rl = src_map[sid]
                            break
                if rl in ALLOWED_READING_LEVELS:
                    _record(str(rl))
                else:
                    issues.append(f"{rid} missing reading_level")
        # Also inspect top-level rdoc["parameters"] dict if rules.json is dict-shaped (e.g. ASSEMBLER / LIABILITY styles)
        if isinstance(rdoc, dict) and isinstance(rdoc.get("parameters"), dict) and not rules_list:
            for pname, pval in rdoc["parameters"].items():
                checked_params += 1
                rl = pval.get("reading_level") if isinstance(pval, dict) else None
                if rl in ALLOWED_READING_LEVELS:
                    _record(str(rl))
                else:
                    issues.append(f"rules.parameters.{pname} missing valid reading_level")

    # Pattern B: pack.json legal_parameters (SETOFF style) or parameters.{legal,reading} (DEDVIA style)
    if isinstance(pack_doc, dict):
        lp = pack_doc.get("legal_parameters")
        if isinstance(lp, dict):
            for pname, pval in lp.items():
                checked_params += 1
                cits = pval.get("citations") if isinstance(pval, dict) else None
                if not isinstance(cits, dict) or not any(k in cits for k in ("IT_ACT_1961", "ITA_1961")) or not any(k in cits for k in ("IT_ACT_2025", "ITA_2025")):
                    issues.append(f"pack.legal_parameters.{pname} missing IT_ACT_1961/IT_ACT_2025")
                    continue
                rl = cits.get("IT_ACT_1961", cits.get("ITA_1961", {})).get("reading_level")
                if rl in ALLOWED_READING_LEVELS:
                    _record(str(rl))
                else:
                    issues.append(f"pack.legal_parameters.{pname} invalid reading_level {rl!r}")

        pblock = pack_doc.get("parameters")
        if isinstance(pblock, dict):
            for sub in ("legal", "reading"):
                sec = pblock.get(sub)
                if isinstance(sec, dict):
                    for pname, pval in sec.items():
                        checked_params += 1
                        rl = pval.get("reading_level") if isinstance(pval, dict) else None
                        cits = pval.get("citations") if isinstance(pval, dict) else None
                        if not cits:
                            issues.append(f"pack.parameters.{sub}.{pname} missing citations")
                        if rl in ALLOWED_READING_LEVELS:
                            _record(str(rl))
                        else:
                            issues.append(f"pack.parameters.{sub}.{pname} invalid reading_level {rl!r}")

    if checked_params == 0 and src_map:
        for rl in src_map.values():
            checked_params += 1
            _record(rl)

    if checked_params == 0:
        issues.append("zero cited parameters or sourced readings found")

    if issues:
        return False, "; ".join(issues[:5]), dict(hist)
    return True, f"{checked_params} cited param/reading items verified", dict(hist)


def _check_static_safety(pack_dir: Path) -> tuple[bool, str]:
    issues: list[str] = []
    py_files = sorted(p for p in pack_dir.rglob("*.py") if "__pycache__" not in p.parts)
    for pyf in py_files:
        rel = pyf.relative_to(pack_dir).as_posix()
        is_test_or_tool = pyf.name.startswith("test") or pyf.name in ("check_mutations.py", "make_manifest.py", "contract_probe.py")
        src = pyf.read_text(encoding="utf-8")
        lines = src.splitlines()
        try:
            tree = ast.parse(src, filename=str(pyf))
        except SyntaxError as exc:
            issues.append(f"{rel}: syntax error {exc}")
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in BANNED_NETWORK_MODULES or (not is_test_or_tool and root_mod in BANNED_RUNTIME_PROCESS_MODULES):
                        issues.append(f"{rel}:{node.lineno} forbidden import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root_mod = node.module.split(".")[0]
                if root_mod in BANNED_NETWORK_MODULES or (not is_test_or_tool and root_mod in BANNED_RUNTIME_PROCESS_MODULES):
                    issues.append(f"{rel}:{node.lineno} forbidden import from {node.module}")
            elif isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Name):
                    if fn.id in ("eval", "__import__") or (not is_test_or_tool and fn.id in BANNED_DYNAMIC_CALLS):
                        issues.append(f"{rel}:{node.lineno} forbidden call {fn.id}()")
                    elif fn.id == "float" and not is_test_or_tool:
                        line_txt = lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else ""
                        if "# not money" not in line_txt:
                            issues.append(f"{rel}:{node.lineno} unwaived float() call")
                elif isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                    if fn.value.id == "os" and fn.attr in BANNED_OS_CALLS:
                        issues.append(f"{rel}:{node.lineno} forbidden os.{fn.attr}()")
            elif isinstance(node, ast.Constant) and isinstance(node.value, float):
                line_txt = lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else ""
                if "# not money" not in line_txt:
                    issues.append(f"{rel}:{node.lineno} bare float literal without '# not money'")

    # Check JSON files in pack for bare JSON floats / BOM / duplicate keys
    json_files = [
        p for p in sorted(pack_dir.rglob("*.json"))
        if "__pycache__" not in p.parts and p.parent.name != "invalid" and "invalid" not in p.parts
    ]
    for jf in json_files:
        try:
            _parse_json_strict(jf)
        except Exception as exc:
            issues.append(f"{jf.relative_to(pack_dir).as_posix()}: {exc}")

    if issues:
        return False, "; ".join(issues[:5])
    return True, f"checked {len(py_files)} .py + {len(json_files)} non-invalid .json cleanly"


def _load_isolated_module(mod_name: str, file_path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    old_mod = sys.modules.get(mod_name)
    added_dir = str(file_path.parent)
    inserted = False
    if added_dir not in sys.path:
        sys.path.insert(0, added_dir)
        inserted = True
    try:
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        if inserted and added_dir in sys.path:
            sys.path.remove(added_dir)
        if old_mod is None:
            sys.modules.pop(mod_name, None)
        else:
            sys.modules[mod_name] = old_mod


def _check_run_and_contracts(pack_dir: Path, pack_doc: dict[str, Any] | None) -> tuple[bool, str, bool, str]:
    ref_path = pack_dir / "reference_model.py"
    if not ref_path.is_file():
        return False, "missing reference_model.py", False, "skipped (no reference_model.py)"
    try:
        mod = _load_isolated_module(f"pack_intake_target_{pack_dir.name}", ref_path)
    except Exception as exc:
        return False, f"import error: {exc}", False, "skipped (import failed)"

    run_fn = getattr(mod, "run", None)
    if not callable(run_fn):
        return False, "reference_model.run(doc) missing or not callable", False, "skipped (no run())"

    hostile_issues: list[str] = []
    for hname, hpayload in STANDARD_HOSTILE_INPUTS:
        try:
            out = run_fn(hpayload)
        except Exception as exc:
            hostile_issues.append(f"{hname} raised {type(exc).__name__}")
            continue
        if not isinstance(out, dict):
            hostile_issues.append(f"{hname} returned non-dict")
            continue
        st = out.get("status")
        if st not in ("INPUT_REJECTED", "SCOPE_BLOCKED", "ERROR"):
            hostile_issues.append(f"{hname} yielded status={st!r} (must fail closed)")
        cviol: list[str] = []
        _walk_false_claims(out, f"hostile.{hname}", cviol)
        if cviol:
            hostile_issues.extend(cviol)

    inv_dir = pack_dir / "examples" / "invalid"
    inv_checked = 0
    run_json_fn = getattr(mod, "run_json", None)
    if inv_dir.is_dir():
        for ipath in sorted(inv_dir.glob("*.json"))[:30]:
            inv_checked += 1
            strict_err = ""
            idoc = None
            try:
                idoc = _parse_json_strict(ipath)
            except Exception as exc:
                strict_err = str(exc)

            if strict_err:
                if callable(run_json_fn):
                    try:
                        iout = run_json_fn(ipath.read_bytes())
                    except Exception:
                        continue
                    if isinstance(iout, dict) and iout.get("status") == "CALCULATED_UNAPPROVED":
                        hostile_issues.append(f"invalid/{ipath.name} wrongly CALCULATED_UNAPPROVED (run_json)")
                elif "duplicate" in strict_err.lower():
                    hostile_issues.append(f"invalid/{ipath.name} uses duplicate JSON key text without reference_model.run_json()")
                continue

            try:
                iout = run_fn(idoc)
            except Exception:
                continue
            if isinstance(iout, dict) and iout.get("status") == "CALCULATED_UNAPPROVED":
                hostile_issues.append(f"invalid/{ipath.name} wrongly CALCULATED_UNAPPROVED")

    run_ok = len(hostile_issues) == 0
    run_detail = (
        f"run(doc) passed {len(STANDARD_HOSTILE_INPUTS)} hostile + {inv_checked} invalid fixtures"
        if run_ok
        else "; ".join(hostile_issues[:5])
    )

    # Contract validation on valid examples
    ici_mod = _load_isolated_module("pack_intake_ici01", ICI_0_1_PATH)
    cr_mod = _load_isolated_module("pack_intake_crv1", COMPUTE_RESULT_PATH)
    val_dir = pack_dir / "examples" / "valid"
    contract_issues: list[str] = []
    val_checked = 0
    cr_validated = 0
    ici_validated = 0
    if val_dir.is_dir():
        for vpath in sorted(val_dir.glob("*.json"))[:30]:
            val_checked += 1
            try:
                vdoc = _parse_json_strict(vpath)
                vout = run_fn(vdoc)
            except Exception as exc:
                contract_issues.append(f"{vpath.name}: {exc}")
                continue
            if not isinstance(vout, dict):
                contract_issues.append(f"{vpath.name}: output not dict")
                continue
            cviol: list[str] = []
            _walk_false_claims(vout, f"valid.{vpath.name}", cviol)
            contract_issues.extend(cviol)

            if "compute_result_version" in vout:
                cr_validated += 1
                ok_cr, cr_errs, _ = cr_mod.validate(vout)
                if not ok_cr:
                    contract_issues.append(f"{vpath.name}: COMPUTE_RESULT_V1 invalid: {cr_errs[0]}")
                continue

            if vout.get("status") not in ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"):
                contract_issues.append(f"{vpath.name}: unexpected status={vout.get('status')!r}")
                continue

            # Check whether envelope embeds an ICI 0.1 document or is itself ICI 0.1
            res = vout.get("results")
            cand_ici = res.get("document") if isinstance(res, dict) and isinstance(res.get("document"), dict) else (res if isinstance(res, dict) and "ici_version" in res else None)
            if isinstance(cand_ici, dict) and cand_ici.get("ici_version") in ("0.1", "0.1.0"):
                ici_validated += 1
                f_errs = [f for f in ici_mod.validate(cand_ici) if f["severity"] == "ERROR"]
                if f_errs:
                    contract_issues.append(f"{vpath.name}: ICI_0_1 invalid: {f_errs[0]}")

    if val_checked == 0:
        contract_issues.append("no valid examples checked")
    c_ok = len(contract_issues) == 0
    deps = pack_doc.get("depends_on_contracts", []) if isinstance(pack_doc, dict) else []
    c_detail = (
        f"valid={val_checked}, CR={cr_validated}, ICI01={ici_validated}, deps={deps}, claims=false"
        if c_ok
        else "; ".join(contract_issues[:5])
    )
    return run_ok, run_detail, c_ok, c_detail


def evaluate_pack(pack_dir: Path, *, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run all 7 read-only intake checks against pack_dir and return structured result + table."""
    pdir = pack_dir.resolve()
    if not pdir.is_dir():
        return {
            "pack_dir": str(pdir),
            "overall_ok": False,
            "checks": [{"check": "EXISTS", "ok": False, "detail": "Pack folder does not exist"}],
            "reading_histogram": {k: 0 for k in ALLOWED_READING_LEVELS},
        }

    c_layout_ok, c_layout_detail = _check_layout(pdir)
    c_pack_ok, c_pack_detail, pack_doc = _check_pack_json(pdir)
    c_man_ok, c_man_detail = _check_manifest_both_ways(pdir, repo_root)
    c_cit_ok, c_cit_detail, histogram = _check_citations_and_reading(pdir, pack_doc)
    c_sec_ok, c_sec_detail = _check_static_safety(pdir)
    c_run_ok, c_run_detail, c_ctr_ok, c_ctr_detail = _check_run_and_contracts(pdir, pack_doc)

    checks = [
        {"check": "1_LAYOUT", "ok": c_layout_ok, "detail": c_layout_detail},
        {"check": "2_PACK_JSON_CLAIMS", "ok": c_pack_ok, "detail": c_pack_detail},
        {"check": "3_MANIFEST_BOTH_WAYS", "ok": c_man_ok, "detail": c_man_detail},
        {"check": "4_CITATIONS_READING", "ok": c_cit_ok, "detail": c_cit_detail},
        {"check": "5_NO_FLOAT_OR_NET_EXEC", "ok": c_sec_ok, "detail": c_sec_detail},
        {"check": "6_RUN_HOSTILE_INPUTS", "ok": c_run_ok, "detail": c_run_detail},
        {"check": "7_OUTPUT_CONTRACTS", "ok": c_ctr_ok, "detail": c_ctr_detail},
    ]
    return {
        "pack_dir": pdir.name,
        "overall_ok": all(row["ok"] for row in checks),
        "checks": checks,
        "reading_histogram": histogram,
    }


def format_report_table(report: dict[str, Any]) -> str:
    """Render an ASCII intake report table plus reading-level histogram."""
    rows = report["checks"]
    w1 = max([len("CHECK")] + [len(r["check"]) for r in rows])
    w2 = max([len("STATUS"), 4])
    lines = [
        f"PACK INTAKE: {report['pack_dir']} -> {'PASS' if report['overall_ok'] else 'FAIL'}",
        f"{'CHECK'.ljust(w1)} | {'STATUS'.ljust(w2)} | DETAIL",
        f"{'-' * w1}-+-{'-' * w2}-+-{'-' * 40}",
    ]
    for r in rows:
        st = "PASS" if r["ok"] else "FAIL"
        lines.append(f"{r['check'].ljust(w1)} | {st.ljust(w2)} | {r['detail']}")
    hist_parts = [f"{k}={report['reading_histogram'].get(k, 0)}" for k in ALLOWED_READING_LEVELS]
    lines.append("READING-LEVEL HISTOGRAM: " + ", ".join(hist_parts))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only TaxDesk rulepack intake verification gate.")
    parser.add_argument("pack_dir", help="Path to rulepack directory (e.g. rulepacks/SALEXEMP_FY2526)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON summary instead of ASCII table")
    args = parser.parse_args(argv)

    rep = evaluate_pack(Path(args.pack_dir))
    if args.as_json:
        print(json.dumps(rep, indent=2))
    else:
        print(format_report_table(rep))
    return 0 if rep["overall_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
