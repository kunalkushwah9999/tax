"""WP E07 dependency policy, lock-file, and core stdlib-only checker (Python stdlib only)."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import sys
from typing import Any

POLICY_PATH = Path(__file__).resolve().parent.parent / "dependency_policy.json"
REQ_PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)==([A-Za-z0-9._+\-]+)(.*)$")
HASH_RE = re.compile(r"--hash=sha256:[0-9a-f]{64}\b")
PRE_RE = re.compile(r"(?:^|[-_.])(a|b|rc|alpha|beta|dev|pre)[0-9]*", re.IGNORECASE)
STDLIB_NAMES: frozenset[str] = getattr(sys, "stdlib_module_names", frozenset())


def load_policy(path: Path = POLICY_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def check_requirements_text(text: str, policy: dict[str, Any], *, require_hashes: bool = True) -> list[str]:
    errors: list[str] = []
    allowed = {x.lower() for x in (policy.get("allow") or {}).get("python", [])}
    banned = {x.lower() for x in (policy.get("banned_packages") or [])}
    approved_map = {
        str(p["name"]).lower(): p
        for p in (policy.get("approved_packages") or [])
        if str(p.get("ecosystem", "")).lower() == "python"
    }
    allowed_lic = set(policy.get("allowed_spdx_licenses") or [])

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = REQ_PIN_RE.match(line)
        if not m:
            errors.append(f"line {lineno}: unpinned requirement {line!r}")
            continue
        pkg, ver, tail = m.group(1), m.group(2), m.group(3)
        pl = pkg.lower()
        if pl in banned:
            errors.append(f"line {lineno}: banned package {pkg}")
            continue
        if PRE_RE.search(ver):
            errors.append(f"line {lineno}: pre-release version rejected {pkg}=={ver}")
        if pl not in allowed:
            errors.append(f"line {lineno}: unlisted package {pkg}")
        if require_hashes and not HASH_RE.search(tail):
            errors.append(f"line {lineno}: missing sha256 hash for {pkg}=={ver}")
        meta = approved_map.get(pl)
        if meta is not None:
            if str(meta.get("version")) != ver:
                errors.append(f"line {lineno}: version drift {pkg}=={ver} != policy {meta.get('version')}")
            if str(meta.get("license")) not in allowed_lic:
                errors.append(f"line {lineno}: disallowed SPDX license {meta.get('license')!r} for {pkg}")
            exp_hash = str(meta.get("sha256") or "")
            if exp_hash and f"--hash=sha256:{exp_hash}" not in tail:
                errors.append(f"line {lineno}: hash mismatch for {pkg}=={ver}")
    return errors


def check_package_lock_json(text: str, policy: dict[str, Any], manifest_text: str | None = None) -> list[str]:
    errors: list[str] = []
    try:
        lock = json.loads(text)
    except ValueError as exc:
        return [f"invalid package-lock.json: {exc}"]
    allowed = {x.lower() for x in (policy.get("allow") or {}).get("node", [])}
    banned = {x.lower() for x in (policy.get("banned_packages") or [])}
    allowed_lic = set(policy.get("allowed_spdx_licenses") or [])

    pkgs = lock.get("packages") or {}
    for key, info in sorted(pkgs.items()):
        if key == "" or not isinstance(info, dict):
            continue
        name = key.split("node_modules/")[-1].lower()
        if name in banned:
            errors.append(f"node banned package {name}")
        if name not in allowed:
            errors.append(f"node unlisted package {name}")
        if not str(info.get("integrity") or "").startswith(("sha512-", "sha256-")):
            errors.append(f"node missing integrity hash for {name}")
        lic = info.get("license")
        if lic and str(lic) not in allowed_lic:
            errors.append(f"node disallowed SPDX license {lic!r} for {name}")

    if manifest_text is not None:
        try:
            man = json.loads(manifest_text)
        except ValueError:
            return errors + ["invalid package.json"]
        man_deps = set((man.get("dependencies") or {}).keys()) | set((man.get("devDependencies") or {}).keys())
        root_lock = (pkgs.get("") or {})
        lock_deps = set((root_lock.get("dependencies") or {}).keys()) | set((root_lock.get("devDependencies") or {}).keys())
        if man_deps != lock_deps:
            errors.append(f"package.json/lock drift: {sorted(man_deps ^ lock_deps)}")
    return errors


def check_core_stdlib_only(repo_root: Path, core_roots: list[str]) -> list[str]:
    """AST-scan core folders and fail on any third-party (non-stdlib, non-local) import."""
    errors: list[str] = []
    local_tops = {"rulepacks", "integration", "autoca", "app", "web", "team", "qa", "ops", "docs", "contrib", "tools", "reference_model"}
    for rel_root in core_roots:
        root_dir = repo_root / rel_root
        if not root_dir.is_dir():
            continue
        for py in sorted(root_dir.rglob("*.py")):
            if "__pycache__" in py.parts or "examples" in py.parts:
                continue
            local_siblings = {p.stem for p in py.parent.glob("*.py")} | {p.name for p in py.parent.iterdir() if p.is_dir()}
            # Also collect top-level module names in the pack root directory
            rel_parts = py.relative_to(root_dir).parts
            pack_siblings: set[str] = set()
            if len(rel_parts) >= 2:
                pack_dir = root_dir / rel_parts[0]
                if pack_dir.is_dir():
                    pack_siblings = {p.stem for p in pack_dir.glob("*.py")} | {p.name for p in pack_dir.iterdir() if p.is_dir()}
            try:
                tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            except SyntaxError as exc:
                errors.append(f"{py.relative_to(repo_root)}: syntax error {exc}")
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".", 1)[0]
                        if top not in STDLIB_NAMES and top not in local_tops and top not in local_siblings and top not in pack_siblings:
                            errors.append(f"{py.relative_to(repo_root)}:{node.lineno}: non-stdlib import {top!r}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level > 0 or not node.module:
                        continue
                    top = node.module.split(".", 1)[0]
                    if top not in STDLIB_NAMES and top not in local_tops and top not in local_siblings and top not in pack_siblings:
                        errors.append(f"{py.relative_to(repo_root)}:{node.lineno}: non-stdlib import-from {top!r}")
    return errors


def main() -> int:
    repo_root = POLICY_PATH.parent.parent
    policy = load_policy()
    errs = check_core_stdlib_only(repo_root, list(policy.get("core_stdlib_only_roots") or []))
    if errs:
        for e in errs[:50]:
            print("DEP_FAIL:", e)
        return 1
    print(f"dependency policy OK: 0 third-party imports across {len(policy.get('core_stdlib_only_roots') or [])} core roots")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
