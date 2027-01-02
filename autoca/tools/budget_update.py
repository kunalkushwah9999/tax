"""Safe, deterministic annual Union Budget / Finance Act parameter automation CLI.

Pure Python stdlib. Never mutates prior tax-year files and never auto-approves
unreviewed tax law for production. Use after the enacted Finance Act primary
text is available, then attach practicing CA sign-off before merging.

Commands:
  validate <params.json>
  diff --old <old.json> --new <new.json>
  scaffold --base <base.json> --period <TY2027-28> --out <out.json> [--overrides <delta.json>]
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

REQUIRED_BLOCKS = (
    "schema_version",
    "period",
    "assessment_year",
    "act",
    "fy_end_date",
    "status",
    "claims",
    "salary",
    "house_property",
    "business",
    "capital_gains",
    "other_sources",
    "deductions",
    "slabs",
)
SLAB_KEYS = ("new", "old_below_60", "old_senior", "old_super_senior")
PERIOD_RE = re.compile(r"^(FY|TY)(20[2-9][0-9])-([0-9]{2})$")
ISO_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
MONEY_STR_RE = re.compile(r"^(?:0|[1-9][0-9]{0,16})\.[0-9]{2}$")


def _reject_float(raw: str) -> Any:
    raise ValueError(f"JSON float forbidden in statutory parameter file: {raw!r} (use exact decimal string or integer bps)")


def load_strict_params(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"), parse_float=_reject_float)
    if not isinstance(data, dict):
        raise ValueError("Top-level parameter file must be a JSON object")
    return data


def canonical_sha256(obj: Any) -> str:
    txt = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()


def _is_nonneg_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def _check_money_str(val: Any, label: str, errors: list[str]) -> Decimal | None:
    if not isinstance(val, str) or not MONEY_STR_RE.fullmatch(val):
        errors.append(f"{label}: expected non-negative decimal string '0.00', got {val!r}")
        return None
    try:
        d = Decimal(val)
    except InvalidOperation:
        errors.append(f"{label}: invalid Decimal {val!r}")
        return None
    if not d.is_finite() or d < 0:
        errors.append(f"{label}: must be finite and >= 0")
        return None
    return d


def _check_bps(val: Any, label: str, errors: list[str]) -> int | None:
    if not _is_nonneg_int(val) or int(val) > 10_000:
        errors.append(f"{label}: expected integer basis points in [0, 10000], got {val!r}")
        return None
    return int(val)


def validate_params(params: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    for k in REQUIRED_BLOCKS:
        if k not in params:
            errors.append(f"missing required top-level key: {k}")
    period = str(params.get("period") or "")
    if not PERIOD_RE.fullmatch(period):
        errors.append(f"period must match FY20XX-YY or TY20XX-YY, got {period!r}")
    for dk in (
        "fy_end_date",
        "default_filing_date",
        "default_due_date_non_audit",
        "default_due_date_non_audit_business",
        "default_due_date_audit",
        "belated_deadline",
        "revised_deadline",
    ):
        dv = params.get(dk)
        if dv is not None:
            if not isinstance(dv, str) or not ISO_DATE_RE.fullmatch(dv):
                errors.append(f"{dk}: expected ISO YYYY-MM-DD, got {dv!r}")
            else:
                try:
                    date.fromisoformat(dv)
                except ValueError:
                    errors.append(f"{dk}: invalid calendar date {dv!r}")

    status = str(params.get("status") or "")
    claims = params.get("claims") if isinstance(params.get("claims"), dict) else {}
    if status == "APPROVED_FOR_PRODUCTION" and claims.get("ca_reviewed") is not True:
        errors.append("status=APPROVED_FOR_PRODUCTION requires claims.ca_reviewed=true")

    slabs = params.get("slabs")
    if isinstance(slabs, dict):
        for sk in SLAB_KEYS:
            tbl = slabs.get(sk)
            if not isinstance(tbl, list) or not tbl:
                errors.append(f"slabs.{sk}: must be a non-empty list")
                continue
            prev_up: Decimal | None = None
            prev_rate = -1
            for i, row in enumerate(tbl):
                if not isinstance(row, dict):
                    errors.append(f"slabs.{sk}[{i}]: must be an object")
                    continue
                up_raw = row.get("up_to")
                is_last = i == len(tbl) - 1
                if is_last:
                    if up_raw is not None:
                        errors.append(f"slabs.{sk}[{i}].up_to: final slab must be null")
                else:
                    up_d = _check_money_str(up_raw, f"slabs.{sk}[{i}].up_to", errors)
                    if up_d is not None:
                        if prev_up is not None and up_d <= prev_up:
                            errors.append(f"slabs.{sk}[{i}].up_to: must strictly increase ({up_d} <= {prev_up})")
                        prev_up = up_d
                rb = _check_bps(row.get("rate_bps"), f"slabs.{sk}[{i}].rate_bps", errors)
                if rb is not None:
                    if rb < prev_rate:
                        errors.append(f"slabs.{sk}[{i}].rate_bps: must be non-decreasing ({rb} < {prev_rate})")
                    prev_rate = rb
        for mk in ("rebate_87a_new_limit", "rebate_87a_new_max", "rebate_87a_old_limit", "rebate_87a_old_max", "rounding_step"):
            if mk in slabs:
                _check_money_str(slabs[mk], f"slabs.{mk}", errors)
        for bk in ("cess_rate_bps", "surcharge_cap_special_bps"):
            if bk in slabs:
                _check_bps(slabs[bk], f"slabs.{bk}", errors)
        sth = slabs.get("surcharge_thresholds")
        if isinstance(sth, list):
            prev_ab: Decimal | None = None
            for i, row in enumerate(sth):
                if not isinstance(row, dict):
                    errors.append(f"slabs.surcharge_thresholds[{i}]: must be an object")
                    continue
                ab = _check_money_str(row.get("above"), f"slabs.surcharge_thresholds[{i}].above", errors)
                if ab is not None:
                    if prev_ab is not None and ab <= prev_ab:
                        errors.append(f"slabs.surcharge_thresholds[{i}].above: must strictly increase")
                    prev_ab = ab
                _check_bps(row.get("rate_new_bps"), f"slabs.surcharge_thresholds[{i}].rate_new_bps", errors)
                _check_bps(row.get("rate_old_bps"), f"slabs.surcharge_thresholds[{i}].rate_old_bps", errors)

    for blk in ("salary", "house_property", "business", "capital_gains", "other_sources", "deductions"):
        obj = params.get(blk)
        if not isinstance(obj, dict):
            continue
        for k, v in obj.items():
            if k in ("reading_level", "cii_notification", "buyback_as_capital_gains"):
                continue
            if k.endswith("_bps"):
                _check_bps(v, f"{blk}.{k}", errors)
            elif k.startswith("cii_") or k.endswith("_num") or k.endswith("_den"):
                if not _is_nonneg_int(v) or int(v) == 0:
                    errors.append(f"{blk}.{k}: expected positive integer, got {v!r}")
            elif isinstance(v, (str, int, bool)):
                if isinstance(v, bool):
                    errors.append(f"{blk}.{k}: unexpected boolean")
                else:
                    _check_money_str(v, f"{blk}.{k}", errors)

    return {
        "valid": len(errors) == 0,
        "period": period,
        "status": status,
        "ruleset_sha256": canonical_sha256(params),
        "error_count": len(errors),
        "errors": errors,
    }


def _bump_iso_year(val: str, years: int) -> str:
    d = date.fromisoformat(val)
    try:
        return d.replace(year=d.year + years).isoformat()
    except ValueError:
        return d.replace(year=d.year + years, day=28).isoformat()


def _deep_merge(dst: dict[str, Any], patch: dict[str, Any]) -> None:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_merge(dst[k], v)
        else:
            dst[k] = deepcopy(v)


def _flatten(obj: Any, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k in sorted(obj.keys()):
            sub = f"{prefix}.{k}" if prefix else k
            out.update(_flatten(obj[k], sub))
    elif isinstance(obj, list):
        out[prefix] = obj
    else:
        out[prefix] = obj
    return out


def diff_params(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    fo = _flatten(old)
    fn = _flatten(new)
    diffs: list[dict[str, Any]] = []
    for k in sorted(set(fo.keys()) | set(fn.keys())):
        if fo.get(k) != fn.get(k):
            diffs.append({"field": k, "old": fo.get(k), "new": fn.get(k)})
    return diffs


def scaffold_next_period(
    base_params: dict[str, Any],
    *,
    new_period: str,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    m_old = PERIOD_RE.fullmatch(str(base_params.get("period") or ""))
    m_new = PERIOD_RE.fullmatch(new_period.strip())
    if not m_old or not m_new:
        raise ValueError(f"Invalid period format (expected FY20XX-YY or TY20XX-YY): {new_period!r}")
    delta_y = int(m_new.group(2)) - int(m_old.group(2))
    if delta_y <= 0:
        raise ValueError(f"New period {new_period} must be strictly later than base {base_params.get('period')}")
    out = deepcopy(base_params)
    out["period"] = new_period.strip()
    start_y = int(m_new.group(2))
    end_yy = m_new.group(3)
    out["assessment_year"] = f"Unified Tax Year {start_y}-{end_yy}" if m_new.group(1) == "TY" else f"AY {start_y + 1}-{int(end_yy) + 1:02d}"
    if _is_nonneg_int(out.get("age_ref_year")):
        out["age_ref_year"] = int(out["age_ref_year"]) + delta_y
    for dk in (
        "default_filing_date",
        "default_due_date_non_audit",
        "default_due_date_non_audit_business",
        "default_due_date_audit",
        "belated_deadline",
        "revised_deadline",
        "fy_end_date",
    ):
        if isinstance(out.get(dk), str) and ISO_DATE_RE.fullmatch(out[dk]):
            out[dk] = _bump_iso_year(out[dk], delta_y)
    if overrides:
        _deep_merge(out, overrides)
    # Mandatory human CA review gate: scaffolded files are ALWAYS unapproved drafts.
    out["status"] = "DRAFT_UNAPPROVED"
    out["claims"] = {
        "approved": False,
        "filing_ready": False,
        "ca_reviewed": False,
        "production_ready": False,
        "independent_ca_approved": False,
        "official_utility_verified": False,
    }
    res = validate_params(out)
    if not res["valid"]:
        raise ValueError("Scaffolded parameter file failed validation: " + "; ".join(res["errors"]))
    return out


def check_upcoming_period(params_dir: Path, *, year: int | None = None) -> dict[str, Any]:
    """Read-only check whether the upcoming Indian Tax Year parameter file is staged."""
    yr = int(date.today().year if year is None else year)
    prefix = "TY" if yr >= 2026 else "FY"
    expected_period = f"{prefix}{yr}-{(yr + 1) % 100:02d}"
    expected_file = f"params_{prefix.lower()}{yr % 100:02d}{(yr + 1) % 100:02d}.json"
    existing_periods: list[str] = []
    if params_dir.is_dir():
        for fp in sorted(params_dir.glob("params_*.json")):
            try:
                p = load_strict_params(fp)
                existing_periods.append(str(p.get("period") or fp.name))
            except ValueError:
                existing_periods.append(f"INVALID:{fp.name}")
    exists = (params_dir / expected_file).is_file()
    base_guess = "params_ty2627.json" if (params_dir / "params_ty2627.json").is_file() else "params_fy2526.json"
    return {
        "check_year": yr,
        "expected_period": expected_period,
        "expected_file": f"autoca/cpp_engine/{expected_file}",
        "exists": exists,
        "alert_needed": not exists,
        "existing_periods": existing_periods,
        "next_command": (
            f"python3 -I -B autoca/tools/approve_and_apply_budget.py "
            f"--base autoca/cpp_engine/{base_guess} --period {expected_period} "
            f"--overrides enacted_budget_overrides.json"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Safe annual Budget parameter scaffold & validator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pv = sub.add_parser("validate", help="Strictly validate a params_*.json file")
    pv.add_argument("path", type=Path)

    pd = sub.add_parser("diff", help="Show statutory parameter diff between two periods")
    pd.add_argument("--old", type=Path, required=True)
    pd.add_argument("--new", type=Path, required=True)

    ps = sub.add_parser("scaffold", help="Generate a new DRAFT_UNAPPROVED period file from prior year")
    ps.add_argument("--base", type=Path, required=True)
    ps.add_argument("--period", required=True)
    ps.add_argument("--out", type=Path, required=True)
    ps.add_argument("--overrides", type=Path, default=None)

    pc = sub.add_parser("check-upcoming", help="Read-only check if upcoming Tax Year params file exists")
    pc.add_argument("--params-dir", type=Path, default=Path("autoca/cpp_engine"))
    pc.add_argument("--year", type=int, default=None)

    args = ap.parse_args(argv)
    if args.cmd == "validate":
        res = validate_params(load_strict_params(args.path))
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.cmd == "diff":
        old = load_strict_params(args.old)
        new = load_strict_params(args.new)
        diffs = diff_params(old, new)
        print(json.dumps({
            "old_period": old.get("period"),
            "new_period": new.get("period"),
            "old_sha256": canonical_sha256(old),
            "new_sha256": canonical_sha256(new),
            "diff_count": len(diffs),
            "differences": diffs,
        }, indent=2))
        return 0
    if args.cmd == "scaffold":
        if args.out.resolve() == args.base.resolve():
            raise SystemExit("Refusing to overwrite base tax-year parameter file")
        base = load_strict_params(args.base)
        ov = load_strict_params(args.overrides) if args.overrides else None
        nxt = scaffold_next_period(base, new_period=args.period, overrides=ov)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(nxt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "ok": True,
            "out": str(args.out),
            "period": nxt["period"],
            "status": nxt["status"],
            "ruleset_sha256": canonical_sha256(nxt),
            "diff_count": len(diff_params(base, nxt)),
        }, indent=2))
        return 0
    if args.cmd == "check-upcoming":
        print(json.dumps(check_upcoming_period(args.params_dir, year=args.year), indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
