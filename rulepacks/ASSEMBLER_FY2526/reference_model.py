"""ASSEMBLER_FY2526: ADR-012 TaxDesk FY2025-26 pipeline orchestrator (Python stdlib only).

Status: DRAFT_UNAPPROVED (0/30 golden cases and 0/12 ITR-form cases independently approved).
Pipeline order (ADR-012):
  RETURN_INPUT_V1 -> (SALPERQ_FY2526 -> SALEXEMP_FY2526 + HPOS_FY2526) -> SETOFF_FY2526 -> DEDVIA_FY2526 -> LIABILITY_FY2526 -> COMPUTE_RESULT_V1
Also supports direct ICI_0_1 / ICI_0_1_1 pipeline requests ({ici, ...}) for OpenAPI /compute boundaries.
"""
from __future__ import annotations

import copy
from datetime import date, timedelta
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any, Mapping

PACK_ID = "ASSEMBLER_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
RULEPACKS_DIR = PACK_DIR.parent
REPO_ROOT = RULEPACKS_DIR.parent
RULES_PATH = PACK_DIR / "rules.json"

ZERO = Decimal("0.00")
ZERO_STR = "0.00"
CLAIMS_KEYS = (
    "approved",
    "filing_ready",
    "ca_reviewed",
    "production_ready",
    "independent_ca_approved",
    "measured_scale_claim",
    "official_utility_verified",
    "public_release_authorized",
)
REGIME_ZERO_TEMPLATE = {
    "gross_total_income": ZERO_STR,
    "chapter_via_deductions": ZERO_STR,
    "total_income_before_rounding": ZERO_STR,
    "total_income_rounded": ZERO_STR,
    "slab_tax": ZERO_STR,
    "special_rate_tax": ZERO_STR,
    "rebate_87a": ZERO_STR,
    "marginal_relief": ZERO_STR,
    "tax_after_rebate": ZERO_STR,
    "surcharge": ZERO_STR,
    "cess": ZERO_STR,
    "total_tax": ZERO_STR,
}


class PackInputError(ValueError):
    """Structured fail-closed input rejection error."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


def load_params(rules_path: Path = RULES_PATH) -> dict[str, Any]:
    """Load all policy and period parameters from rules.json."""
    rules = json.loads(rules_path.read_text(encoding="utf-8"), parse_float=Decimal)
    out: dict[str, Any] = {}
    for rule in rules:
        for name, spec in rule["parameters"].items():
            if name in out:
                raise ValueError(f"Duplicate parameter {name!r} in rules.json")
            out[name] = spec["value"]
    return out


PARAMS = load_params()


def _load_isolated(mod_name: str, file_path: Path, *, sys_path_dir: Path | None = None) -> Any:
    """Import a sibling rulepack/contract reference_model once under an isolated module key."""
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    added_path: str | None = None
    if sys_path_dir is not None:
        sp = str(sys_path_dir)
        if sp not in sys.path:
            sys.path.insert(0, sp)
            added_path = sp
    try:
        spec = importlib.util.spec_from_file_location(mod_name, file_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        if added_path is not None and added_path in sys.path:
            sys.path.remove(added_path)


def _mods() -> dict[str, Any]:
    """Lazy-load sibling contract and rulepack modules cleanly."""
    return {
        "return_input": _load_isolated(
            "taxdesk_asm_return_input_v1",
            RULEPACKS_DIR / "_contracts" / "RETURN_INPUT_V1" / "reference_model.py",
        ),
        "ici_0_1": _load_isolated(
            "taxdesk_asm_ici_0_1",
            RULEPACKS_DIR / "_contracts" / "ICI_0_1" / "reference_model.py",
        ),
        "ici_0_1_1": _load_isolated(
            "taxdesk_asm_ici_0_1_1",
            RULEPACKS_DIR / "_contracts" / "ICI_0_1_1" / "reference_model.py",
        ),
        "compute_result": _load_isolated(
            "taxdesk_asm_compute_result_v1",
            RULEPACKS_DIR / "_contracts" / "COMPUTE_RESULT_V1" / "reference_model.py",
        ),
        "pack_manifest": _load_isolated(
            "taxdesk_asm_pack_manifest_v1",
            RULEPACKS_DIR / "_contracts" / "PACK_MANIFEST_V1" / "reference_model.py",
        ),
        "salperq": _load_isolated(
            "taxdesk_asm_salperq_fy2526",
            RULEPACKS_DIR / "SALPERQ_FY2526" / "reference_model.py",
        ),
        "salexemp": _load_isolated(
            "taxdesk_asm_salexemp_fy2526",
            RULEPACKS_DIR / "SALEXEMP_FY2526" / "reference_model.py",
        ),
        "hpos": _load_isolated(
            "taxdesk_asm_hpos_fy2526",
            RULEPACKS_DIR / "HPOS_FY2526" / "reference_model.py",
            sys_path_dir=RULEPACKS_DIR / "HPOS_FY2526",
        ),
        "setoff": _load_isolated(
            "taxdesk_asm_setoff_fy2526",
            RULEPACKS_DIR / "SETOFF_FY2526" / "reference_model.py",
        ),
        "dedvia": _load_isolated(
            "taxdesk_asm_dedvia_fy2526",
            RULEPACKS_DIR / "DEDVIA_FY2526" / "reference_model.py",
        ),
        "liability": _load_isolated(
            "taxdesk_asm_liability_fy2526",
            RULEPACKS_DIR / "LIABILITY_FY2526" / "reference_model.py",
            sys_path_dir=RULEPACKS_DIR / "LIABILITY_FY2526",
        ),
    }


def _false_claims() -> dict[str, bool]:
    return {k: False for k in CLAIMS_KEYS}


def _money_str(val: Decimal) -> str:
    return f"{ZERO if val == ZERO else val:.2f}"


def _reject_float(token: str) -> Any:
    raise PackInputError("INPUT_FLOAT_NOT_ALLOWED", "$", f"Float literal not allowed: {token!r}")


def _reject_const(token: str) -> Any:
    raise PackInputError("INPUT_NONFINITE_NUMBER", "$", f"Non-finite constant not allowed: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise PackInputError("INPUT_DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth_and_nodes(obj: Any, max_depth: int, max_nodes: int) -> None:
    stack: list[tuple[Any, int]] = [(obj, 1)]
    seen = 0
    while stack:
        node, depth = stack.pop()
        seen += 1
        if seen > max_nodes:
            raise PackInputError("INPUT_TOO_LARGE", "$", "Node count exceeds maximum")
        if depth > max_depth:
            raise PackInputError("INPUT_TOO_DEEP", "$", "Nesting depth exceeds maximum")
        if isinstance(node, dict):
            for k, v in node.items():
                if not isinstance(k, str):
                    raise PackInputError("INPUT_TYPE", "$", "Object keys must be strings")
                stack.append((v, depth + 1))
        elif isinstance(node, list):
            for item in node:
                stack.append((item, depth + 1))


def parse_strict_json(raw: str | bytes, cfg: dict[str, Any] | None = None) -> Any:
    """Parse UTF-8 JSON bytes/text strictly (no BOM, no dup keys, no floats/NaN)."""
    c = PARAMS if cfg is None else cfg
    if isinstance(raw, bytes):
        if raw.startswith(b"\xef\xbb\xbf"):
            raise PackInputError("INPUT_BAD_JSON", "$", "UTF-8 BOM is not allowed")
        if len(raw) > c["max_input_bytes"]:
            raise PackInputError("INPUT_TOO_LARGE", "$", "Input exceeds byte limit")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackInputError("INPUT_BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if raw.startswith("\ufeff"):
            raise PackInputError("INPUT_BAD_JSON", "$", "UTF-8 BOM is not allowed")
        if len(raw.encode("utf-8")) > c["max_input_bytes"]:
            raise PackInputError("INPUT_TOO_LARGE", "$", "Input exceeds byte limit")
        text = raw
    else:
        raise PackInputError("INPUT_NOT_OBJECT", "$", "Expected JSON str or bytes")

    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except PackInputError:
        raise
    except Exception as exc:
        raise PackInputError("INPUT_BAD_JSON", "$", str(exc)) from exc
    if not isinstance(parsed, dict):
        raise PackInputError("INPUT_NOT_OBJECT", "$", "Root JSON value must be an object")
    _check_depth_and_nodes(parsed, c["max_json_depth"], c["max_nodes"])
    return parsed


def _canonical_sha256(obj: Any) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _pin_pack_manifest_entry(pack_id: str, pack_ver: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Read live MANIFEST.sha256 digest for a pack directory when present on disk."""
    rel_dir = cfg["pack_relative_dirs"].get(pack_id)
    digest = cfg["sha256_zero_hex"]
    if rel_dir:
        mpath = REPO_ROOT / rel_dir / "MANIFEST.sha256"
        if mpath.is_file():
            digest = hashlib.sha256(mpath.read_bytes()).hexdigest()
    return {"pack_id": pack_id, "pack_version": pack_ver, "manifest_sha256": digest}


def _deduplicate_manifest(packs: list[dict[str, Any]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    entries: list[dict[str, Any]] = []
    for p in packs:
        pid = p["pack_id"]
        if pid not in seen:
            seen.add(pid)
            entries.append(_pin_pack_manifest_entry(pid, p["pack_version"], cfg))
    return entries


def _derive_age_category(dob_str: str, period: dict[str, Any], cfg: dict[str, Any]) -> str:
    """Apply preceding-day attainment rule on FY end (e.g. 2026-03-31)."""
    dob = date.fromisoformat(dob_str)
    fy_start = int(period["income_fy"].split("-")[0])
    period_end = date(fy_start + 1, cfg["fy_end_month"], cfg["fy_end_day"])
    ref_day = period_end + timedelta(days=1) if cfg["preceding_day_rule"] else period_end
    age = ref_day.year - dob.year - ((ref_day.month, ref_day.day) < (dob.month, dob.day))
    if age >= cfg["age_super_senior"]:
        return "SUPER_SENIOR"
    if age >= cfg["age_senior"]:
        return "SENIOR"
    return "BELOW_60"


def _regime_placeholder(regime: str, status: str) -> dict[str, Any]:
    out = {"regime": regime, "status": status}
    out.update(REGIME_ZERO_TEMPLATE)
    out["taxes_paid"] = None
    out["net_tax_payable"] = None
    out["refund_due"] = None
    return out


def _apply_settlement(summary: dict[str, Any], taxes_paid_str: str | None) -> None:
    if taxes_paid_str is None:
        summary["taxes_paid"] = None
        summary["net_tax_payable"] = None
        summary["refund_due"] = None
        return
    tot = Decimal(summary["total_tax"])
    paid = Decimal(taxes_paid_str)
    diff = tot - paid
    summary["taxes_paid"] = _money_str(paid)
    if diff >= ZERO:
        summary["net_tax_payable"] = _money_str(diff)
        summary["refund_due"] = ZERO_STR
    else:
        summary["net_tax_payable"] = ZERO_STR
        summary["refund_due"] = _money_str(-diff)


def _comparison_block(
    regime_mode: str,
    filing_timeliness: str,
    inputs_complete: bool,
    by_regime: dict[str, Any],
    scope_blocked: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Construct R16-compliant comparison summary."""
    both_calc = (
        regime_mode == "DUAL"
        and by_regime["NEW"] is not None
        and by_regime["OLD"] is not None
        and by_regime["NEW"]["status"] == "CALCULATED_UNAPPROVED"
        and by_regime["OLD"]["status"] == "CALCULATED_UNAPPROVED"
    )
    if filing_timeliness == "BELATED":
        lines = []
        for reg in ("NEW", "OLD"):
            r = by_regime.get(reg)
            if r is not None and r["status"] == "CALCULATED_UNAPPROVED":
                lines.append(f"{reg} tax liability calculated: Rs {r['total_tax']} (unapproved draft).")
        lines.append("Belated return regime choice and comparison require CA review.")
        return {
            "cheaper_regime": None,
            "difference_rupees": None,
            "recommendation_suppressed": True,
            "suppression_reason": cfg["belated_suppression_code"],
            "summary_lines": lines[:3],
            "disclaimer": cfg["disclaimer_text"],
        }

    if len(scope_blocked) > 0 or (
        (by_regime["NEW"] is not None and by_regime["NEW"]["status"] == "SCOPE_BLOCKED")
        or (by_regime["OLD"] is not None and by_regime["OLD"]["status"] == "SCOPE_BLOCKED")
    ):
        first_reason = scope_blocked[0]["reason"] if scope_blocked else "Scope blocked in milestone M1."
        return {
            "cheaper_regime": None,
            "difference_rupees": None,
            "recommendation_suppressed": True,
            "suppression_reason": cfg["scope_blocked_suppression_code"],
            "summary_lines": [f"Calculation paused: {first_reason}"],
            "disclaimer": cfg["disclaimer_text"],
        }

    if regime_mode != "DUAL" or not both_calc:
        only_reg = "NEW" if regime_mode == "SINGLE_NEW" else "OLD"
        tot = by_regime[only_reg]["total_tax"] if by_regime[only_reg] else ZERO_STR
        return {
            "cheaper_regime": None,
            "difference_rupees": None,
            "recommendation_suppressed": True,
            "suppression_reason": cfg["single_regime_suppression_code"],
            "summary_lines": [f"Single regime {only_reg} total_tax {tot} (unapproved draft)."],
            "disclaimer": cfg["disclaimer_text"],
        }

    if not inputs_complete:
        return {
            "cheaper_regime": None,
            "difference_rupees": None,
            "recommendation_suppressed": True,
            "suppression_reason": cfg["incomplete_suppression_code"],
            "summary_lines": [
                f"Provisional figures: NEW {by_regime['NEW']['total_tax']}, OLD {by_regime['OLD']['total_tax']}.",
                "Deduction inventory is incomplete; definitive regime comparison is suppressed.",
            ],
            "disclaimer": cfg["disclaimer_text"],
        }

    new_tax = Decimal(by_regime["NEW"]["total_tax"])
    old_tax = Decimal(by_regime["OLD"]["total_tax"])
    diff = abs(new_tax - old_tax)
    cheaper = "NEW" if new_tax < old_tax else ("OLD" if old_tax < new_tax else "EQUAL")
    return {
        "cheaper_regime": cheaper,
        "difference_rupees": _money_str(diff),
        "recommendation_suppressed": False,
        "suppression_reason": None,
        "summary_lines": [
            f"NEW total_tax {by_regime['NEW']['total_tax']}; OLD total_tax {by_regime['OLD']['total_tax']} (unapproved draft).",
        ],
        "disclaimer": cfg["disclaimer_text"],
    }


def _scope_block_envelope(pack_id: str, pack_ver: str, blocks: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "pack_id": pack_id,
        "pack_version": pack_ver,
        "status": "SCOPE_BLOCKED",
        "results": None,
        "workings": [],
        "warnings": [],
        "scope_blocked": blocks,
    }


def _check_return_input_scope(ri_doc: dict[str, Any], cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], bool, list[dict[str, Any]]]:
    """Enforce fail-closed scope and completeness gates on validated RETURN_INPUT_V1."""
    blocks: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    inputs_complete = True

    tp = ri_doc["taxpayer"]
    if tp["type"] not in cfg["allowed_taxpayer_types"]:
        blocks.append(
            {
                "code": "NON_INDIVIDUAL_UNSUPPORTED",
                "pack_id": PACK_ID,
                "reason": f"Taxpayer type {tp['type']} is outside M1 scope",
                "detail": {"taxpayer_type": tp["type"]},
            }
        )
    if tp["residency"] not in cfg["allowed_residencies"]:
        blocks.append(
            {
                "code": "RESIDENCY_NOT_SUPPORTED",
                "pack_id": PACK_ID,
                "reason": f"Residency {tp['residency']} is outside M1 starter scope (ROR only)",
                "detail": {"residency": tp["residency"]},
            }
        )

    period = ri_doc["period"]
    if (
        period["act"] != cfg["expected_act"]
        or period["income_fy"] != cfg["expected_fy"]
        or period["assessment_year"] != cfg["expected_ay"]
    ):
        blocks.append(
            {
                "code": "PERIOD_NOT_SUPPORTED",
                "pack_id": PACK_ID,
                "reason": f"Period {period['act']} {period['income_fy']} is outside FY2025-26 M1 scope",
                "detail": {"act": period["act"], "income_fy": period["income_fy"]},
            }
        )

    fs = ri_doc["fact_status"]
    comp = ri_doc["completeness"]
    if comp["income_completeness"] == "UNKNOWN" or any(
        fs[k] == "UNKNOWN" for k in ("salary", "interest", "house_property", "other_sources")
    ):
        blocks.append(
            {
                "code": "INFORMATION_REQUIRED",
                "pack_id": PACK_ID,
                "reason": "Core income completeness or head fact_status is UNKNOWN; never coerced to 0.00",
                "detail": {"income_completeness": comp["income_completeness"]},
            }
        )

    scr = ri_doc["screening"]
    itr1_flags = set(cfg["itr1_ineligible_flags"])
    for flag in cfg["hard_scope_screening_flags"]:
        if scr.get(flag) is True:
            code = "ITR1_INELIGIBLE" if flag == "company_director" else (
                "ITR1_INELIGIBLE_OUT_OF_SCOPE" if flag in itr1_flags else "PRODUCT_SCOPE_UNSUPPORTED"
            )
            reason = (
                f"Screening flag '{flag}' indicates ITR-1 legal exclusion and outside M1 scope"
                if code.startswith("ITR1")
                else f"Screening flag '{flag}' is outside starter M1 calculation scope (no legal ITR-1 ineligibility asserted)"
            )
            blocks.append({"code": code, "pack_id": PACK_ID, "reason": reason, "detail": {"flag": flag}})

    if ri_doc.get("unmodelled_income") is not None:
        ui = ri_doc["unmodelled_income"]
        blocks.append(
            {
                "code": "PRODUCT_SCOPE_UNSUPPORTED",
                "pack_id": PACK_ID,
                "reason": f"Unmodelled income ({ui['type']}) is outside M1 scope; no ITR-1 legal ineligibility asserted",
                "detail": {"type": ui["type"], "amount": ui["amount"]},
            }
        )

    # Check optional modelled screening flags with absent corresponding data
    if scr.get("house_property_income") and len(ri_doc["house_properties"]) == 0:
        blocks.append(
            {
                "code": "INFORMATION_REQUIRED",
                "pack_id": PACK_ID,
                "reason": "Screening flagged house_property_income without house_properties schedule",
                "detail": {"flag": "house_property_income"},
            }
        )
    if scr.get("family_pension") and Decimal(ri_doc["other_sources"]["family_pension"]) == ZERO:
        blocks.append(
            {
                "code": "INFORMATION_REQUIRED",
                "pack_id": PACK_ID,
                "reason": "Screening flagged family_pension with 0.00 amount",
                "detail": {"flag": "family_pension"},
            }
        )

    if not comp["deduction_inventory_complete"] or fs["deductions"] == "UNKNOWN":
        inputs_complete = False
        warnings.append(
            {
                "code": "INCOMPLETE_DEDUCTION_INVENTORY",
                "severity": "WARNING",
                "pack_id": PACK_ID,
                "regime": "BOTH" if ri_doc["regime"] == "BOTH" else ri_doc["regime"],
                "message": "Deduction inventory incomplete; unconfirmed deductions provisionally treated as 0.00 and recommendation suppressed.",
            }
        )

    _emp_type, emp_mixed = _employer_type_for_80ccd2(ri_doc)
    if emp_mixed and any(
        Decimal(emp.get("employer_nps_80ccd2") or ZERO_STR) > ZERO for emp in ri_doc["salary_by_employer"]
    ):
        warnings.append(
            {
                "code": "MIXED_EMPLOYER_TYPES_80CCD2",
                "severity": "WARNING",
                "pack_id": PACK_ID,
                "regime": "OLD",
                "message": "Employers of different types: the lower old-regime s.80CCD(2) limit is applied to all employer NPS contributions; a per-employer split is not modelled.",
            }
        )

    return blocks, inputs_complete, warnings


def _build_salperq_input(
    ri_doc: dict[str, Any],
    sal_perq_override: list[Any] | None,
    salperq_mod: Any,
) -> dict[str, Any]:
    if sal_perq_override is None:
        return salperq_mod.from_return_input(ri_doc)
    ri_base_by_id = {
        emp["id"]: (ZERO_STR if emp.get("gross_salary_before_standard_deduction") is None else emp["gross_salary_before_standard_deduction"])
        for emp in ri_doc["salary_by_employer"]
    }
    rows: list[Any] = []
    for item in copy.deepcopy(sal_perq_override):
        if isinstance(item, dict):
            eid = item.get("id")
            if isinstance(eid, str) and eid not in ri_base_by_id:
                raise PackInputError(
                    "INPUT_CONFLICTING_FIELDS",
                    "$.salary_perquisites",
                    f"Employer {eid!r} missing from return_input.salary_by_employer",
                )
            if "base_salary_before_perquisites" not in item and eid in ri_base_by_id:
                item["base_salary_before_perquisites"] = ri_base_by_id[eid]
        rows.append(item)
    return {
        "period": cfg_period_str(ri_doc),
        "act": ri_doc["period"]["act"],
        "regime": "DUAL" if ri_doc["regime"] == "BOTH" else ri_doc["regime"],
        "perquisites_by_employer": rows,
    }


SALEXEMP_M2_FIELDS = (
    "lta_details",
    "gratuity_details",
    "leave_encashment_details",
    "commuted_pension_details",
    "vrs_details",
    "form16_details",
    "employment_period",
)


def _index_salexemp_override(ri_doc: dict[str, Any], sal_exemp_override: list[Any] | None) -> dict[str, dict[str, Any]]:
    if sal_exemp_override is None:
        return {}
    known_ids = {emp["id"] for emp in ri_doc["salary_by_employer"]}
    out: dict[str, dict[str, Any]] = {}
    allowed = {"id"} | set(SALEXEMP_M2_FIELDS)
    for idx, item in enumerate(copy.deepcopy(sal_exemp_override)):
        path = f"$.salary_exemptions[{idx}]"
        if not isinstance(item, dict):
            raise PackInputError("INPUT_TYPE", path, "salary_exemptions item must be an object")
        eid = item.get("id")
        if not isinstance(eid, str) or not eid:
            raise PackInputError("INPUT_MISSING_FIELD", f"{path}.id", "Missing employer id")
        if eid not in known_ids:
            raise PackInputError("INPUT_CONFLICTING_FIELDS", path, f"Employer {eid!r} missing from return_input.salary_by_employer")
        if eid in out:
            raise PackInputError("INPUT_DUPLICATE_KEY", f"{path}.id", f"Duplicate employer {eid!r}")
        unknown = sorted(k for k in item if k not in allowed)
        if unknown:
            raise PackInputError("INPUT_UNKNOWN_FIELD", f"{path}.{unknown[0]}", f"Unknown salary_exemptions field {unknown[0]!r}")
        out[eid] = {k: v for k, v in item.items() if k != "id" and v is not None}
    return out


def _build_salexemp_input(
    ri_doc: dict[str, Any],
    gross_override_by_emp: Mapping[str, str] | None = None,
    regime_override: str | None = None,
    sal_exemp_by_id: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    rows = []
    for emp in ri_doc["salary_by_employer"]:
        gross_val = (
            gross_override_by_emp[emp["id"]]
            if gross_override_by_emp is not None and emp["id"] in gross_override_by_emp
            else emp["gross_salary_before_standard_deduction"]
        )
        row: dict[str, Any] = {
            "id": emp["id"],
            "gross_salary_before_standard_deduction": gross_val,
        }
        pt = emp.get("professional_tax")
        if pt is not None and Decimal(pt) > ZERO:
            row["professional_tax_paid"] = pt
        hra_r = emp.get("hra_received") or ZERO_STR
        rent_p = emp.get("rent_paid") or ZERO_STR
        basic_da = emp.get("basic_plus_da") or ZERO_STR
        if Decimal(hra_r) > ZERO or Decimal(rent_p) > ZERO:
            row["hra_details"] = {
                "basic_plus_da": basic_da,
                "hra_received": hra_r,
                "rent_paid": rent_p,
                "is_metro": bool(emp.get("metro_city", False)),
            }
        ext = (sal_exemp_by_id or {}).get(emp["id"], {})
        for key in SALEXEMP_M2_FIELDS:
            if key in ext:
                row[key] = copy.deepcopy(ext[key])
        lta = Decimal(emp.get("lta_claimed") or ZERO_STR)
        other_ex = Decimal(emp.get("other_exemptions") or ZERO_STR)
        has_ret_ext = any(k in row for k in ("gratuity_details", "leave_encashment_details", "commuted_pension_details", "vrs_details"))
        if (lta > ZERO and "lta_details" not in row) or (other_ex > ZERO and not has_ret_ext):
            row["has_unmodelled_exemptions_or_perquisites"] = True
        rows.append(row)
    reg_out = regime_override if regime_override is not None else ("DUAL" if ri_doc["regime"] == "BOTH" else ri_doc["regime"])
    return {
        "period": cfg_period_str(ri_doc),
        "act": ri_doc["period"]["act"],
        "regime": reg_out,
        "salary_by_employer": rows,
    }


def _run_salexemp_stage(
    ri_doc: dict[str, Any],
    salperq_by_reg: Mapping[str, dict[str, str]],
    active_regimes: tuple[str, ...],
    regime_mode: str,
    salexemp_mod: Any,
    sal_exemp_by_id: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    if regime_mode != "DUAL" or salperq_by_reg["NEW"] == salperq_by_reg["OLD"]:
        return salexemp_mod.run(_build_salexemp_input(ri_doc, salperq_by_reg[active_regimes[0]], sal_exemp_by_id=sal_exemp_by_id))

    sal_new = salexemp_mod.run(_build_salexemp_input(ri_doc, salperq_by_reg["NEW"], regime_override="NEW", sal_exemp_by_id=sal_exemp_by_id))
    if sal_new["status"] != "CALCULATED_UNAPPROVED":
        return sal_new
    sal_old = salexemp_mod.run(_build_salexemp_input(ri_doc, salperq_by_reg["OLD"], regime_override="OLD", sal_exemp_by_id=sal_exemp_by_id))
    if sal_old["status"] != "CALCULATED_UNAPPROVED":
        return sal_old

    merged_warnings = list(sal_new["warnings"])
    for w in sal_old["warnings"]:
        if w not in merged_warnings:
            merged_warnings.append(w)
    return {
        "pack_id": sal_new["pack_id"],
        "pack_version": sal_new["pack_version"],
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "regime_mode": "DUAL",
            "employer_count": sal_new["results"]["employer_count"],
            "form16_tds_total": sal_new["results"]["form16_tds_total"],
            "by_regime": {
                "NEW": copy.deepcopy(sal_new["results"]["by_regime"]["NEW"]),
                "OLD": copy.deepcopy(sal_old["results"]["by_regime"]["OLD"]),
            },
            "claims": copy.deepcopy(sal_new["results"]["claims"]),
        },
        "workings": list(sal_new["workings"]) + list(sal_old["workings"]),
        "warnings": merged_warnings,
        "scope_blocked": [],
    }


def cfg_period_str(ri_doc: dict[str, Any]) -> str:
    return f"FY{ri_doc['period']['income_fy']}"


def _clean_hp_row(prop: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in prop.items() if v is not None}


def _clean_os_block(os_in: dict[str, Any], unmodelled_category: str | None = None) -> dict[str, Any]:
    out = {
        "interest_savings": os_in["interest_savings"],
        "interest_deposits": os_in["interest_deposits"],
        "interest_refund": os_in["interest_refund"],
        "dividends": os_in["dividends"],
        "family_pension": os_in["family_pension"],
        "gifts_non_relative_total": os_in["gifts_non_relative_total"],
        "winnings": os_in["winnings"],
    }
    if os_in.get("dividend_interest_expense") is not None:
        out["dividend_interest_expense"] = os_in["dividend_interest_expense"]
    if os_in.get("has_unmodelled_receipts") is not None:
        out["has_unmodelled_receipts"] = os_in["has_unmodelled_receipts"]
    if unmodelled_category is not None:
        out["unmodelled_category"] = unmodelled_category
    return out


def _credits_for_ici(credits_in: dict[str, Any]) -> tuple[dict[str, str], str | None]:
    vals = {
        k: (credits_in.get(k) if credits_in.get(k) is not None else ZERO_STR)
        for k in ("tds", "tcs", "advance_tax", "self_assessment_tax")
    }
    if all(credits_in.get(k) is None for k in ("tds", "tcs", "advance_tax", "self_assessment_tax")):
        return vals, None
    total = sum((Decimal(vals[k]) for k in vals), ZERO)
    return vals, _money_str(total)


EMPLOYER_TYPE_GOVT = "CENTRAL_STATE_GOVT"  # enum value of RETURN_INPUT_V1 employer_type


def _employer_type_for_80ccd2(ri_doc: dict[str, Any]) -> tuple[str, bool]:
    """Employer type DEDVIA uses for the s.80CCD(2) rate, plus a 'mixed employer types' flag.

    DEDVIA takes ONE employer_type for the whole return. The higher (govt) rate is used only when
    EVERY employer is CENTRAL_STATE_GOVT. Mixed or unknown types fall back to OTHER (the lower
    old-regime rate, i.e. the higher tax; never an under-estimate of tax). The mixed flag lets the
    caller warn that a per-employer split is not modelled (GAPS G-EMP-1).
    """
    types = [emp.get("employer_type") for emp in ri_doc["salary_by_employer"]]
    govt = [t == EMPLOYER_TYPE_GOVT for t in types]
    if govt and all(govt):
        return EMPLOYER_TYPE_GOVT, False
    return "OTHER", any(govt)


def _auto_chapter_via_from_ri(ri_doc: dict[str, Any], age_cat: str) -> dict[str, Any]:
    """Map scalar deductions, employer NPS 80CCD(2), and 80TTA/80TTB into DEDVIA chapter_via block."""
    raw_ded = ri_doc["deductions"]
    claims: dict[str, Any] = {}

    c80 = raw_ded.get("80C") or ZERO_STR
    if Decimal(c80) > ZERO:
        claims["80C"] = {"items": [{"type": "OTHER_80C", "amount": c80}], "proof": "UNKNOWN"}

    d80 = raw_ded.get("80D") or ZERO_STR
    if Decimal(d80) > ZERO:
        claims["80D"] = {
            "self_family": {
                "premium": d80,
                "premium_cash": ZERO_STR,
                "preventive_checkup": ZERO_STR,
                "medical_expenditure": ZERO_STR,
                "spouse_senior": False,
                "proof": "UNKNOWN",
            }
        }

    ccd1b = raw_ded.get("80CCD_1B") or ZERO_STR
    if Decimal(ccd1b) > ZERO:
        claims["80CCD_1B"] = {"amount": ccd1b, "proof": "UNKNOWN"}

    basic_total = ZERO
    nps2_total = ZERO
    for emp in ri_doc["salary_by_employer"]:
        if emp.get("basic_plus_da"):
            basic_total += Decimal(emp["basic_plus_da"])
        if emp.get("employer_nps_80ccd2"):
            nps2_total += Decimal(emp["employer_nps_80ccd2"])
    emp_type, _mixed = _employer_type_for_80ccd2(ri_doc)

    if nps2_total > ZERO:
        claims["80CCD_2"] = {"amount": _money_str(nps2_total), "proof": "UNKNOWN"}

    # Automatic statutory interest deductions apply only under OLD (SINGLE OLD or DUAL)
    if ri_doc["regime"] in ("OLD", "BOTH"):
        raw_int = ri_doc["interest"]
        sav = Decimal(raw_int.get("eligible_savings") or ZERO_STR)
        fd = Decimal(raw_int.get("eligible_bank_fd") or ZERO_STR)
        if age_cat == "BELOW_60" and sav > ZERO:
            claims["80TTA"] = {"interest_income": _money_str(sav), "proof": "UNKNOWN"}
        elif age_cat in ("SENIOR", "SUPER_SENIOR") and (sav + fd) > ZERO:
            claims["80TTB"] = {"interest_income": _money_str(sav + fd), "proof": "UNKNOWN"}

    return {
        "claims": claims,
        "context": {
            "salary_basic_da": _money_str(basic_total),
            "employer_type": emp_type,
        },
    }


def _to_dedvia_ici(ici_doc: dict[str, Any], chapter_via: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Translate ICI 0.1 post-setoff doc into DEDVIA_FY2526 input shape."""
    tp = ici_doc["taxpayer"]
    mapped_tp = {
        "age_category": tp["age_category"],
        "residency": "RESIDENT" if tp["residency"] in ("ROR", "RNOR") else tp["residency"],
        "kind": tp["type"],
    }

    def _body(blk: dict[str, Any]) -> dict[str, Any]:
        heads = blk["heads"]
        cg_spec = {item["bucket"]: item["amount"] for item in heads["capital_gains"]["special"]}
        os_spec = {item["bucket"]: item["amount"] for item in heads["other_sources"]["special"]}
        return {
            "salary": {"net": heads["salary"]["net"]},
            "house_property": {"net": heads["house_property"]["net"]},
            "business_profession": {
                "net": heads["business_profession"]["net"],
                "speculative_net": heads["business_profession"]["speculative_net"],
            },
            "capital_gains": {
                "STCG_111A": cg_spec.get("STCG_111A", ZERO_STR),
                "LTCG_112A": cg_spec.get("LTCG_112A", ZERO_STR),
                "LTCG_112_NO_INDEX": cg_spec.get("LTCG_112_NO_INDEX", ZERO_STR),
                "LTCG_112_INDEXED_OPTION": cg_spec.get("LTCG_112_INDEXED_OPTION", ZERO_STR),
                "VDA_115BBH": cg_spec.get("VDA_115BBH", ZERO_STR),
            },
            "other_sources": {
                "ordinary": heads["other_sources"]["normal_rate"],
                "special": {"WINNINGS_115BB": os_spec.get("WINNINGS_115BB", ZERO_STR)},
            },
        }

    base: dict[str, Any] = {
        "ici_version": cfg["expected_dedvia_ici_version"],
        "assessment_year": ici_doc["period"]["assessment_year"],
        "taxpayer": mapped_tp,
        "chapter_via": copy.deepcopy(chapter_via),
    }
    if "by_regime" in ici_doc:
        base["document_type"] = "DUAL"
        base["by_regime"] = {r: _body(ici_doc["by_regime"][r]) for r in ("NEW", "OLD")}
    else:
        base["document_type"] = "SINGLE"
        base["regime"] = ici_doc["regime"]
        base.update(_body(ici_doc))
    return base


def _dedvia_to_ici_sections(ded_reg_res: dict[str, Any]) -> tuple[dict[str, str], str]:
    """Build valid ICI 0.1 deductions.by_section map and chapter_via_allowed."""
    by_sec: dict[str, Decimal] = {}
    for line in ded_reg_res["lines"]:
        amt = Decimal(line["allowed"])
        if amt <= ZERO:
            continue
        lid = line["id"]
        if lid in ("80D_SELF_FAMILY", "80D_PARENTS"):
            sec_key = "80D"
        else:
            sec_key = lid
        by_sec[sec_key] = by_sec.get(sec_key, ZERO) + amt
    return {k: _money_str(by_sec[k]) for k in sorted(by_sec)}, ded_reg_res["chapter_via_allowed"]


def _liab_to_regime_summary(regime: str, l_reg: dict[str, Any], taxes_paid_str: str | None) -> dict[str, Any]:
    spec_total = sum((Decimal(item["tax"]) for item in l_reg.get("tax_on_special_rate", [])), ZERO)
    out = {
        "regime": regime,
        "status": "CALCULATED_UNAPPROVED",
        "gross_total_income": l_reg["gross_total_income"],
        "chapter_via_deductions": l_reg["chapter_via_deductions"],
        "total_income_before_rounding": l_reg["total_income_before_rounding"],
        "total_income_rounded": l_reg["total_income_rounded"],
        "slab_tax": l_reg["tax_on_normal_income"],
        "special_rate_tax": _money_str(spec_total),
        "rebate_87a": l_reg["rebate_87a"],
        "marginal_relief": l_reg["marginal_relief"],
        "tax_after_rebate": l_reg["tax_after_rebate"],
        "surcharge": l_reg["surcharge"],
        "cess": l_reg["cess"],
        "total_tax": l_reg["tax_liability_rounded"],
        "taxes_paid": None,
        "net_tax_payable": None,
        "refund_due": None,
    }
    _apply_settlement(out, taxes_paid_str)
    return out


_PARAM_CATALOG_CACHE: dict[Path, dict[str, dict[str, dict[str, Any]]]] = {}
MAX_PARAM_VAL_LEN = 120


def _param_val_str(val: Any) -> str:
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, list):
        return f"{len(val)}_items"
    if isinstance(val, dict):
        return "mapping"
    return str(val)[:MAX_PARAM_VAL_LEN]


def _load_param_catalog(rulepacks_dir: Path | None = None) -> dict[str, dict[str, dict[str, Any]]]:
    """Load cited parameter metadata (id, value, citations, reading_level) from wired packs."""
    base = RULEPACKS_DIR if rulepacks_dir is None else rulepacks_dir
    if base in _PARAM_CATALOG_CACHE:
        return _PARAM_CATALOG_CACHE[base]
    cat: dict[str, dict[str, dict[str, Any]]] = {}

    # 1. SALPERQ_FY2526
    sp_dir = base / "SALPERQ_FY2526"
    sp_pack = json.loads((sp_dir / "pack.json").read_text(encoding="utf-8"), parse_float=Decimal)
    sp_params = json.loads((sp_dir / sp_pack["params_file"]).read_text(encoding="utf-8"), parse_float=Decimal)
    cat["SALPERQ_FY2526"] = {}
    for pk, pv in sp_params.get("parameters", {}).items():
        cat["SALPERQ_FY2526"][pk] = {
            "id": pk,
            "value": _param_val_str(pv.get("value")),
            "citations": [str(pv.get("citation_1961", "UNMAPPED"))],
            "reading_level": str(pv.get("reading_level", "NEEDS_VERIFICATION")),
        }

    # 2. Rules + sources packs: SALEXEMP_FY2526, HPOS_FY2526, LIABILITY_FY2526
    for pid in ("SALEXEMP_FY2526", "HPOS_FY2526", "LIABILITY_FY2526"):
        pdir = base / pid
        rules = json.loads((pdir / "rules.json").read_text(encoding="utf-8"), parse_float=Decimal)
        sources = json.loads((pdir / "sources.json").read_text(encoding="utf-8"), parse_float=Decimal)
        smap = {row["id"]: row for row in sources if isinstance(row, dict) and "id" in row}
        cat[pid] = {}
        for rule in rules:
            lb = rule.get("legal_basis", {}).get("ita_1961", [])
            for pk, pv in (rule.get("parameters") or {}).items():
                src = smap.get(pv.get("source"), {})
                cits = [str(src["citation"])] if src.get("citation") else ([str(x) for x in lb] or ["UNMAPPED"])
                rl = str(src.get("reading") or "NEEDS_VERIFICATION")
                cat[pid][pk] = {
                    "id": pk,
                    "value": _param_val_str(pv.get("value")),
                    "citations": cits,
                    "reading_level": rl,
                }

    # 3. SETOFF_FY2526
    so_pack = json.loads((base / "SETOFF_FY2526" / "pack.json").read_text(encoding="utf-8"), parse_float=Decimal)
    cat["SETOFF_FY2526"] = {}
    for pk, pv in so_pack.get("legal_parameters", {}).items():
        c1961 = pv.get("citations", {}).get("IT_ACT_1961", {})
        cat["SETOFF_FY2526"][pk] = {
            "id": pk,
            "value": _param_val_str(pv.get("value")),
            "citations": [str(c1961.get("ref", "UNMAPPED"))],
            "reading_level": str(c1961.get("reading_level", "NEEDS_VERIFICATION")),
        }

    # 4. DEDVIA_FY2526
    dv_dir = base / "DEDVIA_FY2526"
    dv_pack = json.loads((dv_dir / "pack.json").read_text(encoding="utf-8"), parse_float=Decimal)
    dv_src = json.loads((dv_dir / "sources.json").read_text(encoding="utf-8"), parse_float=Decimal)
    dv_cits = dv_src.get("citations", {})
    cat["DEDVIA_FY2526"] = {}
    for pk, pv in dv_pack.get("parameters", {}).get("legal", {}).items():
        refs = []
        for cid in pv.get("citations", []):
            cent = dv_cits.get(cid, {})
            act1 = cent.get("act_1961", {})
            refs.append(str(act1.get("ref") or cid))
        cat["DEDVIA_FY2526"][pk] = {
            "id": pk,
            "value": _param_val_str(pv.get("value")),
            "citations": refs or ["UNMAPPED"],
            "reading_level": str(pv.get("reading_level", "NEEDS_VERIFICATION")),
        }

    _PARAM_CATALOG_CACHE[base] = cat
    return cat


def _select_step_params(pack_id: str, param_ids: tuple[str, ...], cat: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    pmap = cat.get(pack_id, {})
    return [copy.deepcopy(pmap[pid]) for pid in param_ids if pid in pmap]


def _ici_head_numbers(blk: Mapping[str, Any]) -> tuple[str, str, str, str, str, str, str]:
    h = blk["heads"]
    sal = Decimal(h["salary"]["net"])
    hp = Decimal(h["house_property"]["net"])
    biz = Decimal(h["business_profession"]["net"]) + Decimal(h["business_profession"]["speculative_net"])
    cg_norm = Decimal(h["capital_gains"]["normal_rate"])
    cg_spec = sum((Decimal(x["amount"]) for x in h["capital_gains"].get("special", [])), ZERO)
    os_norm = Decimal(h["other_sources"]["normal_rate"])
    os_spec = sum((Decimal(x["amount"]) for x in h["other_sources"].get("special", [])), ZERO)
    spec_tot = cg_spec + os_spec
    tot = sal + hp + biz + cg_norm + os_norm + spec_tot
    return (
        _money_str(sal),
        _money_str(hp),
        _money_str(biz),
        _money_str(cg_norm),
        _money_str(os_norm),
        _money_str(spec_tot),
        _money_str(tot),
    )


def _flatten_pack_workings(
    packs: list[dict[str, Any]],
    max_items: int,
    *,
    explain_ctx: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ctx = explain_ctx or {}
    cat = _load_param_catalog()
    steps: list[dict[str, Any]] = []
    seq = 1
    for p in packs:
        pid = p["pack_id"]
        if p["status"] != "CALCULATED_UNAPPROVED":
            steps.append(
                {
                    "step_id": f"W-{seq:04d}",
                    "pack_id": pid,
                    "regime": "BOTH",
                    "rule_id": f"R-{pid.split('_')[0]}-GATE",
                    "label": f"{pid} returned {p['status']}",
                    "values": {
                        "status": p["status"],
                        "inputs": {},
                        "outputs": {"status": p["status"]},
                        "parameters": [],
                        "pii_redacted": True,
                    },
                }
            )
            seq += 1
            continue
        if pid == "SALPERQ_FY2526":
            for reg, rdata in p["results"]["by_regime"].items():
                gross_tot = sum(
                    (Decimal(row["gross_salary_before_standard_deduction"]) for row in rdata.get("salary_by_employer", [])),
                    ZERO,
                )
                perq_tot = Decimal(rdata["total_taxable_perquisites"])
                base_tot = ctx.get("salperq_base_total")
                if base_tot is None:
                    base_tot = _money_str(max(ZERO, gross_tot - perq_tot))
                vals: dict[str, Any] = {
                    "total_taxable_perquisites": rdata["total_taxable_perquisites"],
                    "order_dependent": str(bool(rdata["order_dependent"])).lower(),
                    "inputs": {
                        "base_salary_total": str(base_tot),
                    },
                    "outputs": {
                        "total_taxable_perquisites": rdata["total_taxable_perquisites"],
                        "gross_salary_total": _money_str(gross_tot),
                    },
                    "parameters": _select_step_params(
                        "SALPERQ_FY2526",
                        ("fund_excess_threshold", "meal_exempt_per_meal", "gift_exempt_threshold"),
                        cat,
                    ),
                    "pii_redacted": True,
                }
                if "alternative_total" in rdata:
                    vals["alternative_total"] = rdata["alternative_total"]
                steps.append(
                    {
                        "step_id": f"W-{seq:04d}",
                        "pack_id": pid,
                        "regime": reg,
                        "rule_id": "R-PERQ-01..03",
                        "label": f"{reg} taxable perquisites (s.17(2))",
                        "values": vals,
                    }
                )
                seq += 1
        elif pid == "SALEXEMP_FY2526":
            for reg, rdata in p["results"]["by_regime"].items():
                param_keys = (
                    ("standard_deduction_new", "professional_tax_allowed_new", "hra_allowed_new")
                    if reg == "NEW"
                    else ("standard_deduction_old", "professional_tax_cap", "hra_metro_ratio", "gratuity_statutory_ceiling")
                )
                steps.append(
                    {
                        "step_id": f"W-{seq:04d}",
                        "pack_id": pid,
                        "regime": reg,
                        "rule_id": "R-SAL-03..06",
                        "label": f"{reg} salary net after exemptions & standard deduction",
                        "values": {
                            "gross_total": rdata["gross_total"],
                            "hra_exempt": rdata["hra_exempt"],
                            "lta_exempt": rdata.get("lta_exempt", ZERO_STR),
                            "gratuity_exempt": rdata.get("gratuity_exempt", ZERO_STR),
                            "leave_encashment_exempt": rdata.get("leave_encashment_exempt", ZERO_STR),
                            "commuted_pension_exempt": rdata.get("commuted_pension_exempt", ZERO_STR),
                            "vrs_exempt": rdata.get("vrs_exempt", ZERO_STR),
                            "total_s10_exempt": rdata.get("total_s10_exempt", ZERO_STR),
                            "gross_after_exemptions": rdata.get("gross_after_exemptions", rdata["gross_total"]),
                            "standard_deduction": rdata["standard_deduction"],
                            "professional_tax": rdata["professional_tax"],
                            "salary_net": rdata["salary_net"],
                            "inputs": {
                                "gross_total": rdata["gross_total"],
                            },
                            "outputs": {
                                "total_s10_exempt": rdata.get("total_s10_exempt", ZERO_STR),
                                "gross_after_exemptions": rdata.get("gross_after_exemptions", rdata["gross_total"]),
                                "standard_deduction": rdata["standard_deduction"],
                                "professional_tax": rdata["professional_tax"],
                                "salary_net": rdata["salary_net"],
                            },
                            "parameters": _select_step_params("SALEXEMP_FY2526", param_keys, cat),
                            "pii_redacted": True,
                        },
                    }
                )
                seq += 1
        elif pid == "HPOS_FY2526":
            hpos_map = ctx.get("hpos_by_reg")
            if isinstance(hpos_map, Mapping) and hpos_map:
                h_items = [(reg, hpos_map[reg]) for reg in ("NEW", "OLD") if reg in hpos_map]
            else:
                res_hp = p["results"] or {}
                h_items = [(res_hp.get("_regime", "BOTH"), res_hp)]
            for reg, hres in h_items:
                hp = hres["house_property"]
                osr = hres["other_sources"]
                os_spec = sum((Decimal(item["amount"]) for item in osr.get("special", [])), ZERO)
                hp_os_tot = Decimal(hp["aggregation_amount"]) + Decimal(osr["normal_rate"]) + os_spec
                param_keys = (
                    "std_deduction_percent",
                    "sop_interest_cap_enhanced",
                    "loss_setoff_cap",
                    "family_pension_cap_new" if reg == "NEW" else "family_pension_cap_old",
                )
                steps.append(
                    {
                        "step_id": f"W-{seq:04d}",
                        "pack_id": pid,
                        "regime": reg,
                        "rule_id": "R-HPOS-01..19",
                        "label": f"{reg} house property & other sources",
                        "values": {
                            "hp_net": hp["net"],
                            "hp_aggregation": hp["aggregation_amount"],
                            "hp_cf_candidate": hp["loss_carry_forward_candidate"],
                            "hp_lapsed_new": hp["loss_lapsed_new_regime"],
                            "os_normal_rate": osr["normal_rate"],
                            "inputs": {
                                "hp_net": hp["net"],
                                "os_normal_rate": osr["normal_rate"],
                                "os_special_total": _money_str(os_spec),
                            },
                            "outputs": {
                                "hp_aggregation": hp["aggregation_amount"],
                                "os_normal_rate": osr["normal_rate"],
                                "os_special_total": _money_str(os_spec),
                                "hp_and_os_total": _money_str(hp_os_tot),
                            },
                            "parameters": _select_step_params("HPOS_FY2526", param_keys, cat),
                            "pii_redacted": True,
                        },
                    }
                )
                seq += 1
        elif pid == "SETOFF_FY2526":
            doc = p["results"]["document"]
            pre_doc = ctx.get("pre_ici")
            reg_items = [("NEW", doc["by_regime"]["NEW"]), ("OLD", doc["by_regime"]["OLD"])] if "by_regime" in doc else [(doc["regime"], doc)]
            for reg, blk in reg_items:
                pre_blk = blk
                if isinstance(pre_doc, Mapping):
                    pre_blk = pre_doc["by_regime"][reg] if "by_regime" in pre_doc and reg in pre_doc["by_regime"] else pre_doc
                p_sal, p_hp, p_biz, p_cg, p_osn, p_oss, p_tot = _ici_head_numbers(pre_blk)
                q_sal, q_hp, q_biz, q_cg, q_osn, q_oss, q_tot = _ici_head_numbers(blk)
                steps.append(
                    {
                        "step_id": f"W-{seq:04d}",
                        "pack_id": pid,
                        "regime": reg,
                        "rule_id": "R-SETOFF-01",
                        "label": f"{reg} intra/inter-head loss set-off",
                        "values": {
                            "applied": blk["set_off"]["applied"],
                            "carry_forward_out": blk["set_off"]["carry_forward_out"],
                            "inputs": {
                                "salary_net": p_sal,
                                "hp_net": p_hp,
                                "business_net": p_biz,
                                "cg_normal": p_cg,
                                "os_normal": p_osn,
                                "os_special": p_oss,
                                "pre_setoff_total": p_tot,
                            },
                            "outputs": {
                                "post_salary": q_sal,
                                "post_hp": q_hp,
                                "post_business": q_biz,
                                "post_cg_normal": q_cg,
                                "post_os_normal": q_osn,
                                "special_rate_total": q_oss,
                                "post_setoff_gti": q_tot,
                            },
                            "parameters": _select_step_params("SETOFF_FY2526", ("HP_INTER_HEAD_ALLOWED", "HP_INTER_HEAD_CAP"), cat),
                            "pii_redacted": True,
                        },
                    }
                )
                seq += 1
        elif pid == "DEDVIA_FY2526":
            post_ici = ctx.get("post_setoff_ici")
            for reg, blk in p["results"]["by_regime"].items():
                spec_tot = ZERO
                pre_doc = ctx.get("pre_ici")
                if isinstance(pre_doc, Mapping):
                    rb = pre_doc["by_regime"][reg] if "by_regime" in pre_doc and reg in pre_doc["by_regime"] else pre_doc
                    spec_tot = Decimal(_ici_head_numbers(rb)[5])
                gti_val = Decimal(blk["deduction_base"]) + spec_tot
                if isinstance(post_ici, Mapping):
                    rb2 = post_ici["by_regime"][reg] if "by_regime" in post_ici and reg in post_ici["by_regime"] else post_ici
                    gti_val = Decimal(_ici_head_numbers(rb2)[6])
                ti_after = max(ZERO, gti_val - Decimal(blk["chapter_via_allowed"]))
                steps.append(
                    {
                        "step_id": f"W-{seq:04d}",
                        "pack_id": pid,
                        "regime": reg,
                        "rule_id": "R-DED-01..16",
                        "label": f"{reg} Chapter VI-A allowed deductions",
                        "values": {
                            "deduction_base": blk["deduction_base"],
                            "chapter_via_allowed": blk["chapter_via_allowed"],
                            "inputs": {
                                "gti": _money_str(gti_val),
                                "deduction_base": blk["deduction_base"],
                            },
                            "outputs": {
                                "chapter_via_allowed": blk["chapter_via_allowed"],
                                "total_income_after_dedvia": _money_str(ti_after),
                            },
                            "parameters": _select_step_params(
                                "DEDVIA_FY2526",
                                ("L_80C_CAP", "L_80CCD1B_CAP", "L_80CCD2_RATE_NEW_ALL", "L_80D_SELF_FAMILY_BASE", "L_80TTA_CAP", "L_80TTB_CAP"),
                                cat,
                            ),
                            "pii_redacted": True,
                        },
                    }
                )
                seq += 1
        elif pid == "LIABILITY_FY2526":
            res = p["results"] or {}
            for reg in ("NEW", "OLD"):
                if reg in res:
                    r = res[reg]
                    spec_tax = sum((Decimal(x["tax"]) for x in r.get("tax_on_special_rate", [])), ZERO)
                    param_keys = (
                        ("new_regime_slabs", "new_rebate_max", "cess_rate_percent", "total_income_rounding_step", "tax_rounding_step")
                        if reg == "NEW"
                        else ("old_regime_slabs_below_60", "old_rebate_max", "cess_rate_percent", "total_income_rounding_step", "tax_rounding_step")
                    )
                    steps.append(
                        {
                            "step_id": f"W-{seq:04d}",
                            "pack_id": pid,
                            "regime": reg,
                            "rule_id": "R-LIAB-03..09",
                            "label": f"{reg} slab, 87A rebate/relief, cess & total tax",
                            "values": {
                                "total_income_rounded": r["total_income_rounded"],
                                "slab_tax": r["tax_on_normal_income"],
                                "rebate_87a": r["rebate_87a"],
                                "marginal_relief": r["marginal_relief"],
                                "cess": r["cess"],
                                "total_tax": r["tax_liability_rounded"],
                                "inputs": {
                                    "total_income_before_rounding": r["total_income_before_rounding"],
                                    "total_income_rounded": r["total_income_rounded"],
                                },
                                "outputs": {
                                    "slab_tax": r["tax_on_normal_income"],
                                    "special_rate_tax": _money_str(spec_tax),
                                    "rebate_87a": r["rebate_87a"],
                                    "marginal_relief": r["marginal_relief"],
                                    "tax_after_rebate": r["tax_after_rebate"],
                                    "surcharge": r["surcharge"],
                                    "cess": r["cess"],
                                    "total_tax": r["tax_liability_rounded"],
                                },
                                "parameters": _select_step_params("LIABILITY_FY2526", param_keys, cat),
                                "pii_redacted": True,
                            },
                        }
                    )
                    seq += 1
    return steps[:max_items]


def _normalize_scope_blocks(pack_id: str, sb: Any) -> list[dict[str, Any]]:
    if not sb:
        return []
    if isinstance(sb, dict):
        code = str(sb.get("code", "SCOPE_BLOCKED"))
        reasons = sb.get("reasons") or []
        reason = "; ".join(str(r) for r in reasons) if reasons else str(sb.get("reason", code))
        return [{"code": code, "pack_id": pack_id, "reason": reason[:500], "detail": sb}]
    out = []
    for item in sb:
        if isinstance(item, dict):
            code = str(item.get("code", "SCOPE_BLOCKED"))
            reason = str(item.get("reason", item.get("message", code)))[:500]
            out.append({"code": code, "pack_id": str(item.get("pack_id", pack_id)), "reason": reason, "detail": item.get("detail")})
    return out


def _scope_blocks_from_pack(env: dict[str, Any], default_code: str, default_reason: str) -> list[dict[str, Any]]:
    """Extract normalized scope blocks from a pack envelope, promoting INPUT_REJECTED errors."""
    sb = _normalize_scope_blocks(env["pack_id"], env.get("scope_blocked"))
    if sb:
        return sb
    res = env.get("results")
    err = res.get("error") if isinstance(res, dict) else None
    if isinstance(err, dict) and err.get("code"):
        reason = err.get("message") or err.get("message_key") or err["code"]
        return [{"code": str(err["code"])[:64], "pack_id": env["pack_id"], "reason": str(reason)[:500], "detail": err}]
    return [{"code": default_code, "pack_id": env["pack_id"], "reason": default_reason, "detail": None}]


def _normalize_warnings(pack_id: str, warns: list[Any], default_regime: str) -> list[dict[str, Any]]:
    out = []
    for w in warns:
        if not isinstance(w, dict):
            continue
        reg = w.get("regime") or default_regime
        if reg not in ("NEW", "OLD", "BOTH"):
            reg = "BOTH"
        sev = str(w.get("severity", "WARNING")).upper()
        if sev not in ("INFO", "WARNING", "ACTION_REQUIRED"):
            sev = "WARNING" if sev == "WARN" else "INFO"
        msg = str(w.get("message", w.get("code", "Warning")))[:500]
        out.append({"code": str(w.get("code", "WARN"))[:64], "severity": sev, "pack_id": pack_id, "regime": reg, "message": msg})
    return out


def _normalize_pack_for_cr(env: dict[str, Any]) -> dict[str, Any]:
    """Remove internal metadata (_regime) and normalize any rejected pack to SCOPE_BLOCKED for CR-04."""
    clean_res = copy.deepcopy(env.get("results"))
    if isinstance(clean_res, dict) and "_regime" in clean_res:
        clean_res.pop("_regime", None)
    status = env["status"]
    clean_sb = copy.deepcopy(env.get("scope_blocked"))
    if status not in ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"):
        err = clean_res.get("error") if isinstance(clean_res, dict) else None
        status = "SCOPE_BLOCKED"
        clean_res = None
        if not clean_sb:
            clean_sb = [err] if isinstance(err, dict) else [{"code": f"{env['pack_id']}_BLOCKED"}]
    return {
        "pack_id": env["pack_id"],
        "pack_version": env["pack_version"],
        "status": status,
        "results": clean_res,
        "workings": copy.deepcopy(env.get("workings", [])),
        "warnings": copy.deepcopy(env.get("warnings", [])),
        "scope_blocked": clean_sb,
    }


def _evaluate_order_dependent(
    ded_env: dict[str, Any],
    post_setoff_ici: dict[str, Any],
    liab_res_by_reg: dict[str, Any],
    liab_mod: Any,
    cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compute alternative liability under ADR-011 whenever ORDER_DEPENDENT/READING_AMBIGUOUS appears."""
    open_qs: list[dict[str, Any]] = []
    w_by_reg = ded_env.get("workings", {}).get("by_regime", {})
    for reg, wblk in w_by_reg.items():
        if reg not in liab_res_by_reg:
            continue
        alts = wblk.get("alternatives") or []
        alt_total = wblk.get("alternative_total")
        if not alts or alt_total is None:
            continue
        # Run alternative liability in SINGLE mode for reg with chapter_via_allowed = alt_total
        if "by_regime" in post_setoff_ici:
            reg_body = copy.deepcopy(post_setoff_ici["by_regime"][reg])
        else:
            reg_body = {
                "heads": copy.deepcopy(post_setoff_ici["heads"]),
                "set_off": copy.deepcopy(post_setoff_ici["set_off"]),
                "exempt_income_for_rate": copy.deepcopy(post_setoff_ici["exempt_income_for_rate"]),
            }
        alt_ici = {
            "ici_version": cfg["expected_ici_version"],
            "period": copy.deepcopy(post_setoff_ici["period"]),
            "taxpayer": copy.deepcopy(post_setoff_ici["taxpayer"]),
            "regime": reg,
            "heads": reg_body["heads"],
            "set_off": reg_body["set_off"],
            "deductions": {
                "chapter_via_allowed": alt_total,
                "by_section": {"80G": alt_total} if Decimal(alt_total) > ZERO else {},
            },
            "exempt_income_for_rate": reg_body["exempt_income_for_rate"],
            "credits": copy.deepcopy(post_setoff_ici["credits"]),
        }
        alt_liab = liab_mod.run(alt_ici)
        if alt_liab["status"] != "CALCULATED_UNAPPROVED":
            continue
        alt_tax = alt_liab["results"][reg]["tax_liability_rounded"]
        used_tax = liab_res_by_reg[reg]["tax_liability_rounded"]
        for alt in alts:
            open_qs.append(
                {
                    "id": f"OQ-{alt['reading_id']}-{reg}",
                    "question": (
                        f"Statutory ambiguity {alt['name']} ({alt['reading_id']}, {reg}): "
                        f"default Chapter VI-A {alt['default_total']} -> tax {used_tax}; "
                        f"alternative Chapter VI-A {alt_total} -> tax {alt_tax}."
                    )[:500],
                    "reading_used": str(alt["default"]),
                    "alternative_reading": str(alt["alternative"]),
                    "amount_used": used_tax,
                    "alternative_amount": alt_tax,
                    "status": "NEEDS_CA_REVIEW",
                }
            )
    return open_qs[: cfg["max_oq_out"]]


def _evaluate_salperq_order_dependent(
    perq_env: dict[str, Any],
    perq_in: dict[str, Any],
    ri_doc: dict[str, Any],
    sal_exemp_by_id: Mapping[str, Mapping[str, Any]],
    hpos_by_reg: dict[str, dict[str, Any]],
    taxpayer_ici: dict[str, Any],
    credits_ici: dict[str, str],
    ch_via: dict[str, Any],
    liab_res_by_reg: dict[str, Any],
    mods: dict[str, Any],
    cfg: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute alternative tax under ADR-011 whenever SALPERQ emits order_dependent=true."""
    open_qs: list[dict[str, Any]] = []
    warnings_out: list[dict[str, Any]] = []
    blocks_out: list[dict[str, Any]] = []

    res = perq_env.get("results") or {}
    by_reg = res.get("by_regime") or {}
    alt_params = copy.deepcopy(mods["salperq"].PARAMS)
    alt_params["meal_exemption_allowed_new"] = not bool(alt_params["meal_exemption_allowed_new"])
    alt_params["gift_taxable_whole_above_threshold"] = not bool(alt_params["gift_taxable_whole_above_threshold"])
    alt_perq = mods["salperq"].run(perq_in, params=alt_params)
    if alt_perq["status"] != "CALCULATED_UNAPPROVED":
        blocks_out.extend(_scope_blocks_from_pack(alt_perq, "SALPERQ_ALT_BLOCKED", "Alternative SALPERQ reading blocked"))
        return open_qs, warnings_out, blocks_out

    for reg, rdata in by_reg.items():
        if not rdata.get("order_dependent") or reg not in liab_res_by_reg:
            continue
        alt_rows = alt_perq["results"]["by_regime"][reg]["salary_by_employer"]
        alt_gross = {row["id"]: row["gross_salary_before_standard_deduction"] for row in alt_rows}
        alt_sal = mods["salexemp"].run(_build_salexemp_input(ri_doc, alt_gross, regime_override=reg, sal_exemp_by_id=sal_exemp_by_id))
        if alt_sal["status"] != "CALCULATED_UNAPPROVED":
            blocks_out.extend(_scope_blocks_from_pack(alt_sal, "SALEXEMP_ALT_BLOCKED", "Alternative SALEXEMP reading blocked"))
            continue

        hp_res = hpos_by_reg[reg]["house_property"]
        os_res = hpos_by_reg[reg]["other_sources"]
        os_special = [item for item in os_res["special"] if Decimal(item["amount"]) > ZERO]
        alt_pre_ici = {
            "ici_version": cfg["expected_ici_version"],
            "period": copy.deepcopy(ri_doc["period"]),
            "taxpayer": copy.deepcopy(taxpayer_ici),
            "regime": reg,
            "heads": {
                "salary": {"net": alt_sal["results"]["by_regime"][reg]["heads"]["salary"]["net"]},
                "house_property": {"net": hp_res["aggregation_amount"]},
                "business_profession": {"net": ZERO_STR, "speculative_net": ZERO_STR},
                "capital_gains": {"normal_rate": ZERO_STR, "special": []},
                "other_sources": {"normal_rate": os_res["normal_rate"], "special": os_special},
            },
            "set_off": {"applied": {}, "carry_forward_out": {}},
            "deductions": {"chapter_via_allowed": ZERO_STR, "by_section": {}},
            "exempt_income_for_rate": {"agricultural": ri_doc["exempt_income_for_rate"]["agricultural"]},
            "credits": copy.deepcopy(credits_ici),
        }
        alt_setoff = mods["setoff"].run({"ici": alt_pre_ici})
        if alt_setoff["status"] != "CALCULATED_UNAPPROVED":
            blocks_out.extend(_scope_blocks_from_pack(alt_setoff, "SETOFF_ALT_BLOCKED", "Alternative SETOFF reading blocked"))
            continue
        alt_post = copy.deepcopy(alt_setoff["results"]["document"])
        alt_ded = mods["dedvia"].run(_to_dedvia_ici(alt_post, ch_via, cfg))
        if alt_ded["status"] != "CALCULATED_UNAPPROVED":
            blocks_out.extend(_scope_blocks_from_pack(alt_ded, "DEDVIA_ALT_BLOCKED", "Alternative DEDVIA reading blocked"))
            continue
        sec_map, tot_chvia = _dedvia_to_ici_sections(alt_ded["results"]["by_regime"][reg])
        alt_final = copy.deepcopy(alt_post)
        alt_final["deductions"] = {"chapter_via_allowed": tot_chvia, "by_section": sec_map}
        alt_liab = mods["liability"].run(alt_final)
        if alt_liab["status"] != "CALCULATED_UNAPPROVED":
            blocks_out.extend(_scope_blocks_from_pack(alt_liab, "LIABILITY_ALT_BLOCKED", "Alternative LIABILITY reading blocked"))
            continue

        used_perq = rdata["total_taxable_perquisites"]
        alt_perq_tot = rdata["alternative_total"]
        used_tax = liab_res_by_reg[reg]["tax_liability_rounded"]
        alt_tax = alt_liab["results"][reg]["tax_liability_rounded"]
        warnings_out.append(
            {
                "code": "ORDER_DEPENDENT",
                "severity": "WARNING",
                "pack_id": "SALPERQ_FY2526",
                "regime": reg,
                "message": f"{reg} perquisite reading ({used_perq} vs {alt_perq_tot}) changes total tax ({used_tax} vs {alt_tax}).",
            }
        )
        open_qs.append(
            {
                "id": f"OQ-PERQ-{reg}",
                "question": (
                    f"Perquisite valuation reading (SALPERQ_FY2526, {reg}): "
                    f"default taxable perquisites {used_perq} -> tax {used_tax}; "
                    f"alternative {alt_perq_tot} -> tax {alt_tax}."
                )[:500],
                "reading_used": f"perquisites={used_perq}",
                "alternative_reading": f"perquisites={alt_perq_tot}",
                "amount_used": used_tax,
                "alternative_amount": alt_tax,
                "status": "NEEDS_CA_REVIEW",
            }
        )
    return open_qs, warnings_out, blocks_out


_UNMODELLED_OS_CATS = ("OTHER", "WINNINGS_115BBJ_ONLINE_GAMING", "IMMOVABLE_PROPERTY_GIFT")


def _extract_request(
    doc: Any, cfg: dict[str, Any]
) -> tuple[str, dict[str, Any], dict[str, Any] | None, list[Any] | None, list[Any] | None, str | None, str, str | None, bool | None]:
    """Identify request shape cleanly: direct RETURN_INPUT_V1 or wrapper {return_input / ici}."""
    if not isinstance(doc, dict):
        raise PackInputError("INPUT_NOT_OBJECT", "$", "Assembler input must be a JSON object")
    if "return_input_version" in doc:
        return "return_input", doc, None, None, None, None, cfg["default_as_of_date"], None, None
    allowed_wrapper = {
        "return_input",
        "salary_perquisites",
        "salary_exemptions",
        "other_sources_unmodelled_category",
        "chapter_via",
        "as_of",
        "ici",
        "filing_timeliness",
        "inputs_complete",
    }
    unknown = sorted(k for k in doc if k not in allowed_wrapper)
    if unknown:
        raise PackInputError("INPUT_UNKNOWN_FIELD", f"$.{unknown[0]}", f"Unknown assembler field {unknown[0]!r}")
    as_of = doc.get("as_of", cfg["default_as_of_date"])
    if (
        not isinstance(as_of, str)
        or len(as_of) != 10
        or not as_of.isascii()
        or as_of[4] != "-"
        or as_of[7] != "-"
    ):
        raise PackInputError("INPUT_TYPE", "$.as_of", "as_of must be YYYY-MM-DD")
    try:
        date.fromisoformat(as_of)
    except ValueError as exc:
        raise PackInputError("INPUT_TYPE", "$.as_of", f"Invalid as_of date: {exc}") from exc
    if "return_input" in doc and "ici" in doc:
        raise PackInputError("INPUT_CONFLICTING_FIELDS", "$", "Cannot provide both return_input and ici")
    if "return_input" in doc:
        cv = doc.get("chapter_via")
        if cv is not None and not isinstance(cv, dict):
            raise PackInputError("INPUT_TYPE", "$.chapter_via", "chapter_via must be an object")
        sp = doc.get("salary_perquisites")
        if sp is not None and not isinstance(sp, list):
            raise PackInputError("INPUT_TYPE", "$.salary_perquisites", "salary_perquisites must be a list")
        sx = doc.get("salary_exemptions")
        if sx is not None and not isinstance(sx, list):
            raise PackInputError("INPUT_TYPE", "$.salary_exemptions", "salary_exemptions must be a list")
        os_uc = doc.get("other_sources_unmodelled_category")
        if os_uc is not None:
            if not isinstance(os_uc, str):
                raise PackInputError("INPUT_TYPE", "$.other_sources_unmodelled_category", "other_sources_unmodelled_category must be a string")
            if os_uc not in _UNMODELLED_OS_CATS:
                raise PackInputError("INPUT_ENUM", "$.other_sources_unmodelled_category", "Invalid other_sources_unmodelled_category")
        return "return_input", doc["return_input"], cv, sp, sx, os_uc, as_of, None, None
    if "ici" in doc:
        if "salary_perquisites" in doc:
            raise PackInputError("INPUT_CONFLICTING_FIELDS", "$.salary_perquisites", "Cannot provide salary_perquisites with direct ici")
        if "salary_exemptions" in doc:
            raise PackInputError("INPUT_CONFLICTING_FIELDS", "$.salary_exemptions", "Cannot provide salary_exemptions with direct ici")
        if "other_sources_unmodelled_category" in doc:
            raise PackInputError("INPUT_CONFLICTING_FIELDS", "$.other_sources_unmodelled_category", "Cannot provide other_sources_unmodelled_category with direct ici")
        cv = doc.get("chapter_via")
        if cv is not None and not isinstance(cv, dict):
            raise PackInputError("INPUT_TYPE", "$.chapter_via", "chapter_via must be an object")
        return "ici", doc["ici"], cv, None, None, None, as_of, doc.get("filing_timeliness"), doc.get("inputs_complete")
    raise PackInputError("INPUT_MISSING_FIELD", "$", "Expected return_input_version, return_input, or ici")


def _assemble_return_input(
    ri_doc_raw: dict[str, Any],
    chapter_via_override: dict[str, Any] | None,
    sal_perq_override: list[Any] | None,
    sal_exemp_override: list[Any] | None,
    os_unmodelled_cat: str | None,
    as_of: str,
    mods: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Run full ADR-012 pipeline from RETURN_INPUT_V1 into COMPUTE_RESULT_V1."""
    ri_mod = mods["return_input"]
    findings = ri_mod.validate(copy.deepcopy(ri_doc_raw))
    errors = [f for f in findings if f["severity"] == "ERROR"]
    if errors:
        first = errors[0]
        raise PackInputError(first["code"], first["field"], first["message"])

    ri_doc = copy.deepcopy(ri_doc_raw)
    sal_exemp_by_id = _index_salexemp_override(ri_doc, sal_exemp_override)
    sha_obj: dict[str, Any] = {"return_input": ri_doc, "chapter_via": chapter_via_override, "as_of": as_of}
    if sal_perq_override is not None:
        sha_obj["salary_perquisites"] = sal_perq_override
    if sal_exemp_override is not None:
        sha_obj["salary_exemptions"] = sal_exemp_override
    if os_unmodelled_cat is not None:
        sha_obj["other_sources_unmodelled_category"] = os_unmodelled_cat
    input_sha256 = _canonical_sha256(sha_obj)
    reg_pref = ri_doc["regime"]
    regime_mode = "DUAL" if reg_pref == "BOTH" else f"SINGLE_{reg_pref}"
    active_regimes = ("NEW", "OLD") if reg_pref == "BOTH" else (reg_pref,)
    f_type = ri_doc["filing"]["return_type"]
    filing_timeliness = "ON_TIME" if f_type == "ORIGINAL" else f_type
    if filing_timeliness not in ("ON_TIME", "BELATED", "REVISED", "UNKNOWN"):
        filing_timeliness = "UNKNOWN"

    blocks, inputs_complete, all_warnings = _check_return_input_scope(ri_doc, cfg)
    credits_ici, taxes_paid_str = _credits_for_ici(ri_doc["credits"])
    by_regime: dict[str, Any] = {
        "NEW": _regime_placeholder("NEW", "SCOPE_BLOCKED") if "NEW" in active_regimes else None,
        "OLD": _regime_placeholder("OLD", "SCOPE_BLOCKED") if "OLD" in active_regimes else None,
    }

    if blocks:
        env = _scope_block_envelope(PACK_ID, PACK_VERSION, blocks)
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=[env],
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=blocks,
            mods=mods,
            cfg=cfg,
        )

    executed_packs: list[dict[str, Any]] = []
    # Stage 1a0: SALPERQ_FY2526 (s.17(2) perquisites feeding SALEXEMP)
    perq_in = _build_salperq_input(ri_doc, sal_perq_override, mods["salperq"])
    salperq_base_total = _money_str(
        sum((Decimal(row.get("base_salary_before_perquisites", ZERO_STR)) for row in perq_in.get("perquisites_by_employer", []) if isinstance(row, dict)), ZERO)
    )
    perq_env = mods["salperq"].run(perq_in)
    executed_packs.append(perq_env)
    all_warnings.extend(_normalize_warnings(perq_env["pack_id"], perq_env["warnings"], "BOTH" if reg_pref == "BOTH" else reg_pref))
    if perq_env["status"] != "CALCULATED_UNAPPROVED":
        sb = _scope_blocks_from_pack(perq_env, "SALPERQ_BLOCKED", "Blocked by SALPERQ_FY2526")
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=executed_packs,
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=sb,
            mods=mods,
            cfg=cfg,
        )
    salperq_by_reg = {
        reg: {row["id"]: row["gross_salary_before_standard_deduction"] for row in perq_env["results"]["by_regime"][reg]["salary_by_employer"]}
        for reg in active_regimes
    }

    # Stage 1a: SALEXEMP_FY2526
    sal_env = _run_salexemp_stage(ri_doc, salperq_by_reg, active_regimes, regime_mode, mods["salexemp"], sal_exemp_by_id=sal_exemp_by_id)
    executed_packs.append(sal_env)
    if sal_env["status"] != "CALCULATED_UNAPPROVED":
        sb = _scope_blocks_from_pack(sal_env, "SALEXEMP_BLOCKED", "Blocked by SALEXEMP_FY2526")
        all_warnings.extend(_normalize_warnings(sal_env["pack_id"], sal_env["warnings"], "BOTH" if reg_pref == "BOTH" else reg_pref))
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=executed_packs,
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=sb,
            mods=mods,
            cfg=cfg,
        )
    all_warnings.extend(_normalize_warnings(sal_env["pack_id"], sal_env["warnings"], "BOTH" if reg_pref == "BOTH" else reg_pref))

    # Stage 1b: HPOS_FY2526 per active regime
    hpos_by_reg: dict[str, dict[str, Any]] = {}
    last_hpos_env: dict[str, Any] | None = None
    hp_clean = [_clean_hp_row(p) for p in ri_doc["house_properties"]]
    os_clean = _clean_os_block(ri_doc["other_sources"], unmodelled_category=os_unmodelled_cat)
    for reg in active_regimes:
        hpos_in = {
            "period": ri_doc["period"],
            "regime": reg,
            "as_of": as_of,
            "house_properties": hp_clean,
            "other_sources": os_clean,
        }
        h_env = mods["hpos"].run(hpos_in)
        last_hpos_env = copy.deepcopy(h_env)
        if last_hpos_env.get("results") is not None:
            last_hpos_env["results"]["_regime"] = reg
        all_warnings.extend(_normalize_warnings(h_env["pack_id"], h_env["warnings"], reg))
        if h_env["status"] != "CALCULATED_UNAPPROVED":
            executed_packs.append(last_hpos_env)
            sb = _scope_blocks_from_pack(h_env, "HPOS_BLOCKED", f"Blocked by HPOS_FY2526 ({reg})")
            return _finalize_cr(
                status="SCOPE_BLOCKED",
                regime_mode=regime_mode,
                filing_timeliness=filing_timeliness,
                inputs_complete=inputs_complete,
                input_sha256=input_sha256,
                packs=executed_packs,
                by_regime=by_regime,
                warnings=all_warnings,
                open_questions=[],
                scope_blocked=sb,
                mods=mods,
                cfg=cfg,
            )
        hpos_by_reg[reg] = h_env["results"]
    if last_hpos_env is not None:
        executed_packs.append(last_hpos_env)

    # Assemble pre-setoff ICI 0.1 doc
    age_cat = _derive_age_category(ri_doc["taxpayer"]["dob"], ri_doc["period"], cfg)
    taxpayer_ici = {
        "type": ri_doc["taxpayer"]["type"],
        "residency": ri_doc["taxpayer"]["residency"],
        "dob": ri_doc["taxpayer"]["dob"],
        "age_category": age_cat,
    }

    def _head_block(reg: str) -> dict[str, Any]:
        sal_net = sal_env["results"]["by_regime"][reg]["heads"]["salary"]["net"]
        hp_res = hpos_by_reg[reg]["house_property"]
        os_res = hpos_by_reg[reg]["other_sources"]
        os_special = [item for item in os_res["special"] if Decimal(item["amount"]) > ZERO]
        return {
            "heads": {
                "salary": {"net": sal_net},
                "house_property": {"net": hp_res["aggregation_amount"]},
                "business_profession": {"net": ZERO_STR, "speculative_net": ZERO_STR},
                "capital_gains": {"normal_rate": ZERO_STR, "special": []},
                "other_sources": {"normal_rate": os_res["normal_rate"], "special": os_special},
            },
            "set_off": {"applied": {}, "carry_forward_out": {}},
            "deductions": {"chapter_via_allowed": ZERO_STR, "by_section": {}},
            "exempt_income_for_rate": {"agricultural": ri_doc["exempt_income_for_rate"]["agricultural"]},
        }

    pre_ici: dict[str, Any] = {
        "ici_version": cfg["expected_ici_version"],
        "period": ri_doc["period"],
        "taxpayer": taxpayer_ici,
        "credits": credits_ici,
    }
    if regime_mode == "DUAL":
        pre_ici["by_regime"] = {reg: _head_block(reg) for reg in ("NEW", "OLD")}
    else:
        pre_ici["regime"] = reg_pref
        pre_ici.update(_head_block(reg_pref))

    explain_ctx: dict[str, Any] = {
        "salperq_base_total": salperq_base_total,
        "hpos_by_reg": copy.deepcopy(hpos_by_reg),
        "pre_ici": copy.deepcopy(pre_ici),
    }

    # Stage 2: SETOFF_FY2526
    setoff_env = mods["setoff"].run({"ici": pre_ici})
    executed_packs.append(setoff_env)
    all_warnings.extend(_normalize_warnings(setoff_env["pack_id"], setoff_env["warnings"], "BOTH" if reg_pref == "BOTH" else reg_pref))
    if setoff_env["status"] != "CALCULATED_UNAPPROVED":
        sb = _scope_blocks_from_pack(setoff_env, "SETOFF_BLOCKED", "Blocked by SETOFF_FY2526")
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=executed_packs,
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=sb,
            mods=mods,
            cfg=cfg,
            explain_ctx=explain_ctx,
        )
    post_setoff_ici = copy.deepcopy(setoff_env["results"]["document"])
    explain_ctx["post_setoff_ici"] = copy.deepcopy(post_setoff_ici)

    # Stage 3: DEDVIA_FY2526
    ch_via = copy.deepcopy(chapter_via_override) if chapter_via_override is not None else _auto_chapter_via_from_ri(ri_doc, age_cat)
    ded_in = _to_dedvia_ici(post_setoff_ici, ch_via, cfg)
    ded_env = mods["dedvia"].run(ded_in)
    executed_packs.append(ded_env)
    all_warnings.extend(_normalize_warnings(ded_env["pack_id"], ded_env["warnings"], "BOTH" if reg_pref == "BOTH" else reg_pref))
    if ded_env["status"] != "CALCULATED_UNAPPROVED":
        sb = _scope_blocks_from_pack(ded_env, "DEDVIA_BLOCKED", "Blocked by DEDVIA_FY2526")
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=executed_packs,
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=sb,
            mods=mods,
            cfg=cfg,
            explain_ctx=explain_ctx,
        )

    final_ici = copy.deepcopy(post_setoff_ici)
    if regime_mode == "DUAL":
        for reg in ("NEW", "OLD"):
            sec_map, tot_chvia = _dedvia_to_ici_sections(ded_env["results"]["by_regime"][reg])
            final_ici["by_regime"][reg]["deductions"] = {"chapter_via_allowed": tot_chvia, "by_section": sec_map}
    else:
        sec_map, tot_chvia = _dedvia_to_ici_sections(ded_env["results"]["by_regime"][reg_pref])
        final_ici["deductions"] = {"chapter_via_allowed": tot_chvia, "by_section": sec_map}

    # Stage 4: LIABILITY_FY2526
    return _finish_with_liability(
        final_ici=final_ici,
        post_setoff_ici=post_setoff_ici,
        ded_env=ded_env,
        perq_ctx={
            "perq_env": perq_env,
            "perq_in": perq_in,
            "ri_doc": ri_doc,
            "sal_exemp_by_id": sal_exemp_by_id,
            "hpos_by_reg": hpos_by_reg,
            "taxpayer_ici": taxpayer_ici,
            "credits_ici": credits_ici,
            "ch_via": ch_via,
        },
        taxes_paid_str=taxes_paid_str,
        executed_packs=executed_packs,
        all_warnings=all_warnings,
        regime_mode=regime_mode,
        active_regimes=active_regimes,
        filing_timeliness=filing_timeliness,
        inputs_complete=inputs_complete,
        input_sha256=input_sha256,
        by_regime=by_regime,
        mods=mods,
        cfg=cfg,
        explain_ctx=explain_ctx,
    )


def _assemble_ici(
    ici_doc_raw: dict[str, Any],
    chapter_via_override: dict[str, Any] | None,
    filing_timeliness_arg: str | None,
    inputs_complete_arg: bool | None,
    mods: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Execute SETOFF -> [optional DEDVIA] -> LIABILITY pipeline starting from ICI 0.1 or 0.1.1."""
    if not isinstance(ici_doc_raw, dict):
        raise PackInputError("INPUT_NOT_OBJECT", "$.ici", "ici must be an object")
    ici_ver = ici_doc_raw.get("ici_version")
    filing_timeliness = filing_timeliness_arg or "ON_TIME"
    if filing_timeliness not in ("ON_TIME", "BELATED", "REVISED", "UNKNOWN"):
        raise PackInputError("INPUT_ENUM", "$.filing_timeliness", "Invalid filing_timeliness")
    inputs_complete = True if inputs_complete_arg is None else bool(inputs_complete_arg)

    if ici_ver == "0.1.1":
        fc = ici_doc_raw.get("filing_context") or {}
        if fc.get("return_type") == "BELATED" and filing_timeliness_arg is None:
            filing_timeliness = "BELATED"
        elif fc.get("return_type") in ("ORIGINAL", "REVISED") and filing_timeliness_arg is None:
            filing_timeliness = "ON_TIME" if fc["return_type"] == "ORIGINAL" else "REVISED"
        try:
            ici_doc = mods["ici_0_1_1"].downgrade_to_0_1(ici_doc_raw)
        except Exception as exc:
            blocks = [{"code": getattr(exc, "code", "LOSSY_DOWNGRADE"), "pack_id": "ICI_0_1_1", "reason": str(exc)[:500], "detail": None}]
            reg_pref = "BOTH" if "by_regime" in ici_doc_raw else ici_doc_raw.get("regime", "NEW")
            reg_mode = "DUAL" if reg_pref == "BOTH" else f"SINGLE_{reg_pref}"
            active = ("NEW", "OLD") if reg_pref == "BOTH" else (reg_pref,)
            by_r = {r: (_regime_placeholder(r, "SCOPE_BLOCKED") if r in active else None) for r in ("NEW", "OLD")}
            return _finalize_cr(
                status="SCOPE_BLOCKED",
                regime_mode=reg_mode,
                filing_timeliness=filing_timeliness,
                inputs_complete=inputs_complete,
                input_sha256=_canonical_sha256(ici_doc_raw),
                packs=[_scope_block_envelope("ASSEMBLER_FY2526", PACK_VERSION, blocks)],
                by_regime=by_r,
                warnings=[],
                open_questions=[],
                scope_blocked=blocks,
                mods=mods,
                cfg=cfg,
            )
    else:
        ici_doc = copy.deepcopy(ici_doc_raw)

    findings = mods["ici_0_1"].validate(ici_doc)
    errs = [f for f in findings if f["severity"] == "ERROR"]
    if errs:
        first = errs[0]
        raise PackInputError(first["code"], f"$.ici.{first['field']}", first["message"])

    input_sha256 = _canonical_sha256(ici_doc_raw)
    regime_mode = "DUAL" if "by_regime" in ici_doc else f"SINGLE_{ici_doc['regime']}"
    active_regimes = ("NEW", "OLD") if regime_mode == "DUAL" else (ici_doc["regime"],)
    by_regime: dict[str, Any] = {
        "NEW": _regime_placeholder("NEW", "SCOPE_BLOCKED") if "NEW" in active_regimes else None,
        "OLD": _regime_placeholder("OLD", "SCOPE_BLOCKED") if "OLD" in active_regimes else None,
    }
    cred = ici_doc["credits"]
    taxes_paid_str = _money_str(sum((Decimal(cred[k]) for k in ("tds", "tcs", "advance_tax", "self_assessment_tax")), ZERO))

    setoff_env = mods["setoff"].run({"ici": ici_doc})
    executed_packs: list[dict[str, Any]] = [setoff_env]
    all_warnings = _normalize_warnings(setoff_env["pack_id"], setoff_env["warnings"], "BOTH" if regime_mode == "DUAL" else active_regimes[0])
    if setoff_env["status"] != "CALCULATED_UNAPPROVED":
        sb = _scope_blocks_from_pack(setoff_env, "SETOFF_BLOCKED", "Blocked by SETOFF_FY2526")
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=executed_packs,
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=sb,
            mods=mods,
            cfg=cfg,
        )

    post_setoff_ici = copy.deepcopy(setoff_env["results"]["document"])
    ded_env: dict[str, Any] | None = None
    final_ici = copy.deepcopy(post_setoff_ici)
    if chapter_via_override is not None:
        ded_in = _to_dedvia_ici(post_setoff_ici, chapter_via_override, cfg)
        ded_env = mods["dedvia"].run(ded_in)
        executed_packs.append(ded_env)
        all_warnings.extend(_normalize_warnings(ded_env["pack_id"], ded_env["warnings"], "BOTH" if regime_mode == "DUAL" else active_regimes[0]))
        if ded_env["status"] != "CALCULATED_UNAPPROVED":
            sb = _scope_blocks_from_pack(ded_env, "DEDVIA_BLOCKED", "Blocked by DEDVIA_FY2526")
            return _finalize_cr(
                status="SCOPE_BLOCKED",
                regime_mode=regime_mode,
                filing_timeliness=filing_timeliness,
                inputs_complete=inputs_complete,
                input_sha256=input_sha256,
                packs=executed_packs,
                by_regime=by_regime,
                warnings=all_warnings,
                open_questions=[],
                scope_blocked=sb,
                mods=mods,
                cfg=cfg,
            )
        if regime_mode == "DUAL":
            for reg in ("NEW", "OLD"):
                sec_map, tot_chvia = _dedvia_to_ici_sections(ded_env["results"]["by_regime"][reg])
                final_ici["by_regime"][reg]["deductions"] = {"chapter_via_allowed": tot_chvia, "by_section": sec_map}
        else:
            sec_map, tot_chvia = _dedvia_to_ici_sections(ded_env["results"]["by_regime"][active_regimes[0]])
            final_ici["deductions"] = {"chapter_via_allowed": tot_chvia, "by_section": sec_map}

    return _finish_with_liability(
        final_ici=final_ici,
        post_setoff_ici=post_setoff_ici,
        ded_env=ded_env,
        perq_ctx=None,
        taxes_paid_str=taxes_paid_str,
        executed_packs=executed_packs,
        all_warnings=all_warnings,
        regime_mode=regime_mode,
        active_regimes=active_regimes,
        filing_timeliness=filing_timeliness,
        inputs_complete=inputs_complete,
        input_sha256=input_sha256,
        by_regime=by_regime,
        mods=mods,
        cfg=cfg,
        explain_ctx={"pre_ici": copy.deepcopy(ici_doc), "post_setoff_ici": copy.deepcopy(post_setoff_ici)},
    )


def _finish_with_liability(
    *,
    final_ici: dict[str, Any],
    post_setoff_ici: dict[str, Any],
    ded_env: dict[str, Any] | None,
    perq_ctx: dict[str, Any] | None,
    taxes_paid_str: str | None,
    executed_packs: list[dict[str, Any]],
    all_warnings: list[dict[str, Any]],
    regime_mode: str,
    active_regimes: tuple[str, ...],
    filing_timeliness: str,
    inputs_complete: bool,
    input_sha256: str,
    by_regime: dict[str, Any],
    mods: dict[str, Any],
    cfg: dict[str, Any],
    explain_ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run LIABILITY_FY2526 and assemble canonical COMPUTE_RESULT_V1 output."""
    ici_chk = mods["ici_0_1"].validate(final_ici)
    ici_errs = [f for f in ici_chk if f["severity"] == "ERROR"]
    if ici_errs:
        blocks = [{"code": ici_errs[0]["code"], "pack_id": "ICI_0_1", "reason": ici_errs[0]["message"][:500], "detail": ici_errs[0]}]
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=executed_packs,
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=blocks,
            mods=mods,
            cfg=cfg,
            explain_ctx=explain_ctx,
        )

    liab_mod = mods["liability"]
    liab_env = liab_mod.run(final_ici)
    executed_packs.append(liab_env)
    all_warnings.extend(_normalize_warnings(liab_env["pack_id"], liab_env["warnings"], "BOTH" if regime_mode == "DUAL" else active_regimes[0]))
    if liab_env["status"] != "CALCULATED_UNAPPROVED":
        sb = _scope_blocks_from_pack(liab_env, "LIABILITY_BLOCKED", "Blocked by LIABILITY_FY2526")
        return _finalize_cr(
            status="SCOPE_BLOCKED",
            regime_mode=regime_mode,
            filing_timeliness=filing_timeliness,
            inputs_complete=inputs_complete,
            input_sha256=input_sha256,
            packs=executed_packs,
            by_regime=by_regime,
            warnings=all_warnings,
            open_questions=[],
            scope_blocked=sb,
            mods=mods,
            cfg=cfg,
            explain_ctx=explain_ctx,
        )

    l_res = liab_env["results"]
    liab_by_reg: dict[str, Any] = {}
    for reg in active_regimes:
        if reg in l_res:
            by_regime[reg] = _liab_to_regime_summary(reg, l_res[reg], taxes_paid_str)
            liab_by_reg[reg] = l_res[reg]

    open_qs: list[dict[str, Any]] = []
    if perq_ctx is not None:
        p_res = perq_ctx["perq_env"].get("results") or {}
        if any(bool(rb.get("order_dependent")) for rb in (p_res.get("by_regime") or {}).values()):
            pq_oqs, pq_warns, pq_blocks = _evaluate_salperq_order_dependent(
                perq_ctx["perq_env"],
                perq_ctx["perq_in"],
                perq_ctx["ri_doc"],
                perq_ctx["sal_exemp_by_id"],
                perq_ctx["hpos_by_reg"],
                perq_ctx["taxpayer_ici"],
                perq_ctx["credits_ici"],
                perq_ctx["ch_via"],
                liab_by_reg,
                mods,
                cfg,
            )
            if pq_blocks:
                return _finalize_cr(
                    status="SCOPE_BLOCKED",
                    regime_mode=regime_mode,
                    filing_timeliness=filing_timeliness,
                    inputs_complete=inputs_complete,
                    input_sha256=input_sha256,
                    packs=executed_packs,
                    by_regime=by_regime,
                    warnings=all_warnings,
                    open_questions=[],
                    scope_blocked=pq_blocks,
                    mods=mods,
                    cfg=cfg,
                    explain_ctx=explain_ctx,
                )
            all_warnings.extend(pq_warns)
            open_qs.extend(pq_oqs)
    if ded_env is not None and any(w["code"] in ("ORDER_DEPENDENT", "READING_AMBIGUOUS") and w.get("pack_id") == "DEDVIA_FY2526" for w in all_warnings):
        open_qs.extend(_evaluate_order_dependent(ded_env, post_setoff_ici, liab_by_reg, liab_mod, cfg))

    return _finalize_cr(
        status="CALCULATED_UNAPPROVED",
        regime_mode=regime_mode,
        filing_timeliness=filing_timeliness,
        inputs_complete=inputs_complete,
        input_sha256=input_sha256,
        packs=executed_packs,
        by_regime=by_regime,
        warnings=all_warnings,
        open_questions=open_qs,
        scope_blocked=[],
        mods=mods,
        cfg=cfg,
        explain_ctx=explain_ctx,
    )


def _finalize_cr(
    *,
    status: str,
    regime_mode: str,
    filing_timeliness: str,
    inputs_complete: bool,
    input_sha256: str,
    packs: list[dict[str, Any]],
    by_regime: dict[str, Any],
    warnings: list[dict[str, Any]],
    open_questions: list[dict[str, Any]],
    scope_blocked: list[dict[str, Any]],
    mods: dict[str, Any],
    cfg: dict[str, Any],
    explain_ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    cr_packs = [_normalize_pack_for_cr(p) for p in packs]
    cr_manifest = _deduplicate_manifest(cr_packs, cfg)
    comp = _comparison_block(regime_mode, filing_timeliness, inputs_complete, by_regime, scope_blocked, cfg)
    cr_doc: dict[str, Any] = {
        "compute_result_version": cfg["cr_version"],
        "period": cfg["expected_cr_period"],
        "assessment_year": cfg["expected_cr_ay"],
        "status": status,
        "regime_mode": regime_mode,
        "filing_timeliness": filing_timeliness,
        "inputs_complete": inputs_complete,
        "input_sha256": input_sha256,
        "claims": _false_claims(),
        "pack_manifest": cr_manifest,
        "packs": cr_packs,
        "by_regime": by_regime,
        "comparison": comp,
        "workings": _flatten_pack_workings(packs, cfg["max_workings_out"], explain_ctx=explain_ctx),
        "warnings": warnings[: cfg["max_warnings_out"]],
        "open_questions": open_questions[: cfg["max_oq_out"]],
        "scope_blocked": scope_blocked[: cfg["max_sb_out"]],
    }
    ok, errs, _ = mods["compute_result"].validate(cr_doc)
    if not ok:
        first = errs[0]
        raise PackInputError("CR_CONTRACT_INTERNAL", first["path"], f"{first['code']}: {first['message']}")
    return cr_doc


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute the ADR-012 pipeline returning validated COMPUTE_RESULT_V1 or INPUT_REJECTED envelope."""
    cfg = PARAMS if params is None else params
    mods = _mods()
    try:
        kind, payload, ch_via, sal_perq, sal_exemp, os_ucat, as_of, ft_arg, ic_arg = _extract_request(doc, cfg)
        if kind == "return_input":
            return _assemble_return_input(payload, ch_via, sal_perq, sal_exemp, os_ucat, as_of, mods, cfg)
        return _assemble_ici(payload, ch_via, ft_arg, ic_arg, mods, cfg)
    except PackInputError as exc:
        return {
            "pack_id": PACK_ID,
            "pack_version": PACK_VERSION,
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": exc.code, "path": exc.path, "message": exc.message}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON text/bytes and execute the ADR-012 pipeline."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except PackInputError as exc:
        return {
            "pack_id": PACK_ID,
            "pack_version": PACK_VERSION,
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": exc.code, "path": exc.path, "message": exc.message}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed, params=cfg)


def run_golden_case(case: Mapping[str, Any], *, as_of: str | None = None, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Convert one taxdesk/golden_cases_v0.json entry via RETURN_INPUT_V1 and evaluate via ASSEMBLER_FY2526."""
    cfg = PARAMS if params is None else params
    mods = _mods()
    ri_doc = mods["return_input"].from_golden_case(case)
    return run({"return_input": ri_doc, "as_of": as_of or cfg["default_as_of_date"]}, params=cfg)


def to_openapi_envelope(cr_doc: dict[str, Any], *, run_id: str | None = None, duration_ms: int | None = None) -> dict[str, Any]:
    """Project a COMPUTE_RESULT_V1 document to OpenAPI ComputeResult with an ASSEMBLER summary pack."""
    mods = _mods()
    projected = mods["compute_result"].to_openapi_compute_result(cr_doc, run_id=run_id, duration_ms=duration_ms)
    # Include an ASSEMBLER summary envelope inside OpenAPI packs[] if capacity permits so consumers see by_regime/comparison
    if len(projected["packs"]) < 20:
        projected["packs"].append(
            {
                "pack_id": PACK_ID,
                "pack_version": PACK_VERSION,
                "status": cr_doc["status"],
                "results": {
                    "regime_mode": cr_doc["regime_mode"],
                    "filing_timeliness": cr_doc["filing_timeliness"],
                    "inputs_complete": cr_doc["inputs_complete"],
                    "by_regime": cr_doc["by_regime"],
                    "comparison": cr_doc["comparison"],
                    "open_questions": cr_doc["open_questions"],
                    "pack_manifest": cr_doc["pack_manifest"],
                },
                "workings": cr_doc["workings"],
                "warnings": cr_doc["warnings"],
                "scope_blocked": cr_doc["scope_blocked"],
            }
        )
    return projected
