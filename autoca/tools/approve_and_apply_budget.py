"""Approval-gated 99%-automated annual Budget parameter updater (pure Python stdlib).

Workflow:
  1. Stages a validated DRAFT_UNAPPROVED params_<new>.json from --base + --overrides.
     Never modifies prior tax-year parameter files.
  2. Displays the exact field-by-field diff and canonical SHA-256 hash.
  3. Halts until the owner explicitly types ALLOW (or passes --confirm ALLOW).
     If declined, exits cleanly with zero disk writes.
  4. On ALLOW: atomically writes the new params file, optionally rebuilds
     autoca/MANIFEST.sha256, validates the written file, and runs tests.

Never auto-marks APPROVED_FOR_PRODUCTION or fakes practicing CA sign-off.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.tools.budget_update import (  # noqa: E402
    PERIOD_RE,
    canonical_sha256,
    diff_params,
    load_strict_params,
    scaffold_next_period,
    validate_params,
)


def period_to_filename(period: str) -> str:
    m = PERIOD_RE.fullmatch(period.strip())
    if not m:
        raise ValueError(f"Invalid period {period!r} (expected FY20XX-YY or TY20XX-YY)")
    prefix = m.group(1).lower()
    yy_start = m.group(2)[2:]
    yy_end = m.group(3)
    return f"params_{prefix}{yy_start}{yy_end}.json"


def _atomic_write_text(dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, dest)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _parse_overrides_json(raw: str) -> dict[str, Any]:
    def _reject_float(v: str) -> Any:
        raise ValueError(f"JSON float forbidden in overrides: {v!r}")

    obj = json.loads(raw, parse_float=_reject_float)
    if not isinstance(obj, dict):
        raise ValueError("Overrides payload must be a JSON object")
    return obj


def _format_diff_preview(base_period: str, new_period: str, diffs: list[dict[str, Any]], new_sha: str, out_path: Path) -> str:
    lines = [
        "=== ReduceTaxPe Budget Update Preview (NOT APPLIED YET) ===",
        f"Base period   : {base_period} (untouched)",
        f"Target period : {new_period}",
        f"Output file   : {out_path}",
        f"Draft SHA-256 : {new_sha}",
        f"Changed keys  : {len(diffs)}",
        "Status locked : DRAFT_UNAPPROVED (claims.* stay false until practicing CA signs off)",
        "--- Diff ---",
    ]
    for d in diffs[:60]:
        lines.append(f"  {d['field']}: {json.dumps(d['old'])} -> {json.dumps(d['new'])}")
    if len(diffs) > 60:
        lines.append(f"  ... ({len(diffs) - 60} more changes)")
    return "\n".join(lines)


def apply_approved_budget_update(
    *,
    base_path: Path,
    new_period: str,
    out_path: Path,
    overrides: dict[str, Any] | None = None,
    confirm: str | None = None,
    interactive: bool = True,
    ca_ref: str = "",
    rebuild_manifest: bool = True,
    run_tests: bool = True,
    full_tests: bool = False,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    if out_path.resolve() == base_path.resolve():
        raise ValueError("Refusing to overwrite prior tax-year base parameter file")
    base = load_strict_params(base_path)
    nxt = scaffold_next_period(base, new_period=new_period, overrides=overrides)
    if ca_ref.strip():
        clean_ref = re.sub(r"[\r\n\x00]", " ", ca_ref.strip())[:120]
        notes = list(nxt.get("budget_notes") or [])
        notes.append(f"Owner-supplied review ref (unverified by script): {clean_ref}")
        nxt["budget_notes"] = notes
    diffs = diff_params(base, nxt)
    new_sha = canonical_sha256(nxt)
    preview = _format_diff_preview(str(base.get("period")), str(nxt["period"]), diffs, new_sha, out_path)
    print(preview, flush=True)

    approved = False
    if confirm is not None:
        approved = confirm.strip() == "ALLOW"
    elif interactive and sys.stdin.isatty():
        reply = input("\nType ALLOW to write this draft file and run checks (anything else cancels): ").strip()
        approved = reply == "ALLOW"
    if not approved:
        return {
            "ok": False,
            "code": "APPROVAL_REQUIRED_ABORTED",
            "applied": False,
            "out": str(out_path),
            "period": nxt["period"],
            "ruleset_sha256": new_sha,
            "diff_count": len(diffs),
        }

    _atomic_write_text(out_path, json.dumps(nxt, indent=2) + "\n")
    val_res = validate_params(load_strict_params(out_path))
    if not val_res["valid"]:
        raise RuntimeError("Post-write validation failed: " + "; ".join(val_res["errors"]))

    manifest_rebuilt = False
    if rebuild_manifest:
        mm = repo_root / "autoca" / "make_manifest.py"
        if mm.is_file():
            r_mm = subprocess.run([sys.executable, "-I", "-B", str(mm)], cwd=str(repo_root), capture_output=True, text=True, check=False)
            if r_mm.returncode != 0:
                raise RuntimeError(f"make_manifest.py failed: {r_mm.stderr.strip()}")
            manifest_rebuilt = True

    tests_passed = False
    if run_tests:
        pat = "test_*.py" if full_tests else "test_budget_update.py"
        r_t = subprocess.run(
            [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "autoca/tests", "-p", pat, "-q"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        if r_t.returncode != 0:
            raise RuntimeError(f"Verification tests failed:\n{r_t.stdout}\n{r_t.stderr}")
        tests_passed = True

    return {
        "ok": True,
        "code": "APPLIED_DRAFT_AFTER_ALLOW",
        "applied": True,
        "out": str(out_path),
        "period": nxt["period"],
        "status": nxt["status"],
        "ruleset_sha256": canonical_sha256(load_strict_params(out_path)),
        "diff_count": len(diffs),
        "manifest_rebuilt": manifest_rebuilt,
        "tests_passed": tests_passed,
        "production_ready": False,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Approval-gated 99%-automated annual Budget updater")
    ap.add_argument("--base", type=Path, required=True, help="Prior year params_*.json (never modified)")
    ap.add_argument("--period", required=True, help="Target period, e.g. TY2027-28")
    ap.add_argument("--out", type=Path, default=None, help="Output path (defaults to autoca/cpp_engine/params_<period>.json)")
    ap.add_argument("--overrides", type=Path, default=None, help="Optional JSON file of enacted Finance Act overrides")
    ap.add_argument("--overrides-json", default=None, help="Optional inline JSON object of overrides")
    ap.add_argument("--confirm", default=None, help="Pass ALLOW to approve non-interactively; anything else cancels")
    ap.add_argument("--ca-ref", default="", help="Optional CA review reference note (recorded as unverified draft note)")
    ap.add_argument("--skip-manifest", action="store_true")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--full-tests", action="store_true")
    args = ap.parse_args(argv)

    if args.overrides and args.overrides_json:
        raise SystemExit("Pass only one of --overrides or --overrides-json")
    ov: dict[str, Any] | None = None
    if args.overrides:
        ov = load_strict_params(args.overrides)
    elif args.overrides_json:
        ov = _parse_overrides_json(args.overrides_json)

    out_path = args.out if args.out is not None else (REPO_ROOT / "autoca" / "cpp_engine" / period_to_filename(args.period))
    res = apply_approved_budget_update(
        base_path=args.base,
        new_period=args.period,
        out_path=out_path,
        overrides=ov,
        confirm=args.confirm,
        ca_ref=args.ca_ref,
        rebuild_manifest=not args.skip_manifest,
        run_tests=not args.skip_tests,
        full_tests=args.full_tests,
    )
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
