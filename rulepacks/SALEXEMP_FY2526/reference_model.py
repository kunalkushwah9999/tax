"""SALEXEMP_FY2526 salary head computation model (Python stdlib only)."""

from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

PACK_DIR = Path(__file__).resolve().parent
RULES_PATH = PACK_DIR / "rules.json"

CENT = Decimal("0.01")
ZERO = Decimal("0.00")

RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")

TOP_REQUIRED = ("period", "act", "regime", "salary_by_employer")
EMP_REQUIRED = ("id", "gross_salary_before_standard_deduction")
EMP_OPTIONAL = ("professional_tax_paid", "hra_details", "has_unmodelled_exemptions_or_perquisites")
HRA_REQUIRED = ("basic_plus_da", "hra_received", "rent_paid", "is_metro")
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


class PackInputError(ValueError):
    """Raised when strict JSON parsing or input schema/domain validation fails."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


def load_params(rules_path: Path = RULES_PATH) -> dict[str, Any]:
    """Load parameters from rules.json once cleanly."""
    rules = json.loads(rules_path.read_text(encoding="utf-8"), parse_float=Decimal)
    return {name: spec["value"] for rule in rules for name, spec in rule["parameters"].items()}


PARAMS = load_params()


def _q(val: Decimal) -> Decimal:
    out = val.quantize(CENT, rounding=ROUND_HALF_UP)
    return ZERO if out == ZERO else out


def _fmt(val: Decimal) -> str:
    return format(_q(val), "f")


def _reject_float(token: str) -> Any:
    raise PackInputError("BAD_NUMBER", "$", f"Float literal not allowed: {token!r}")


def _reject_const(token: str) -> Any:
    raise PackInputError("BAD_NUMBER", "$", f"Non-finite constant not allowed: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise PackInputError("DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth(obj: Any, path: str, depth: int, max_depth: int) -> None:
    if depth > max_depth:
        raise PackInputError("BAD_JSON", path, f"Depth exceeds {max_depth}")
    if isinstance(obj, (bool, int, str)) or obj is None:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise PackInputError("BAD_JSON", path, "Keys must be strings")
            _check_depth(v, f"{path}.{k}", depth + 1, max_depth)
        return
    if isinstance(obj, list):
        for i, item in enumerate(obj):
            _check_depth(item, f"{path}[{i}]", depth + 1, max_depth)
        return
    raise PackInputError("BAD_TYPE", path, f"Unsupported value type {type(obj).__name__}")


def parse_strict_json(raw: str | bytes, cfg: dict[str, Any] | None = None) -> Any:
    """Parse strict UTF-8 JSON without BOM, floats, NaN, duplicates, or excessive depth."""
    p = PARAMS if cfg is None else cfg
    if isinstance(raw, bytes):
        if len(raw) > p["max_json_bytes"]:
            raise PackInputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackInputError("BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > p["max_json_bytes"]:
            raise PackInputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        text = raw
    else:
        raise PackInputError("BAD_TYPE", "$", "Expected JSON str or bytes")
    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except PackInputError:
        raise
    except json.JSONDecodeError as exc:
        raise PackInputError("BAD_JSON", "$", f"Malformed JSON: {exc.msg}") from exc
    _check_depth(parsed, "$", 1, p["max_json_depth"])
    return parsed


def _check_keys(node: Any, req: tuple[str, ...], opt: tuple[str, ...], path: str) -> None:
    if not isinstance(node, dict):
        raise PackInputError("BAD_TYPE", path, "Expected object")
    allowed = set(req) | set(opt)
    for k in req:
        if k not in node:
            raise PackInputError("MISSING_FIELD", f"{path}.{k}", f"Missing {k!r}")
    for k in sorted(node):
        if k not in allowed:
            raise PackInputError("UNKNOWN_FIELD", f"{path}.{k}", f"Unknown field {k!r}")


def _parse_money(val: Any, path: str) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, str) or not RE_MONEY.fullmatch(val):
        raise PackInputError("BAD_MONEY", path, "Money must be unsigned 2-decimal ASCII string")
    return Decimal(val)


def _compute_hra_old(hra: dict[str, Any], gross: Decimal, ep: str, cfg: dict[str, Any]) -> Decimal:
    basic = _parse_money(hra["basic_plus_da"], f"{ep}.hra_details.basic_plus_da")
    recv = _parse_money(hra["hra_received"], f"{ep}.hra_details.hra_received")
    rent = _parse_money(hra["rent_paid"], f"{ep}.hra_details.rent_paid")
    if not isinstance(hra["is_metro"], bool):
        raise PackInputError("BAD_TYPE", f"{ep}.hra_details.is_metro", "is_metro must be boolean")
    if recv > gross:
        raise PackInputError("HRA_EXCEEDS_GROSS_SALARY", f"{ep}.hra_details.hra_received", "HRA received exceeds gross")
    if recv == ZERO or rent == ZERO or basic == ZERO:
        return ZERO
    floor = _q(Decimal(cfg["hra_rent_floor_ratio"]) * basic)
    excess_rent = max(ZERO, rent - floor)
    pct = Decimal(cfg["hra_metro_ratio"] if hra["is_metro"] else cfg["hra_non_metro_ratio"])
    pct_cap = _q(pct * basic)
    return _q(min(recv, excess_rent, pct_cap))


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute salary head net income under requested regime(s)."""
    cfg = PARAMS if params is None else params
    if not isinstance(doc, dict):
        raise PackInputError("BAD_TYPE", "$", "Input must be an object")
    _check_depth(doc, "$", 1, cfg["max_json_depth"])
    _check_keys(doc, TOP_REQUIRED, (), "$")

    if doc["period"] != cfg["supported_period"]:
        raise PackInputError("PERIOD_NOT_SUPPORTED", "$.period", f"Expected {cfg['supported_period']!r}")
    if doc["act"] != cfg["supported_act"]:
        raise PackInputError("ACT_NOT_SUPPORTED", "$.act", f"Expected {cfg['supported_act']!r}")

    reg_req = doc["regime"]
    if reg_req == "DUAL":
        regimes = tuple(cfg["regimes"])
    elif reg_req in cfg["regimes"]:
        regimes = (reg_req,)
    else:
        raise PackInputError("BAD_REGIME", "$.regime", "Regime must be NEW, OLD, or DUAL")

    emps = doc["salary_by_employer"]
    if not isinstance(emps, list) or len(emps) > cfg["max_employers"]:
        raise PackInputError("ARRAY_BOUNDS", "$.salary_by_employer", "salary_by_employer must be bounded list")

    parsed_emps: list[dict[str, Any]] = []
    seen_emp_ids: set[str] = set()
    blocked_reasons: list[dict[str, Any]] = []

    for idx, emp in enumerate(emps):
        ep = f"$.salary_by_employer[{idx}]"
        _check_keys(emp, EMP_REQUIRED, EMP_OPTIONAL, ep)
        eid = emp["id"]
        if not isinstance(eid, str) or not eid or len(eid) > cfg["max_id_len"] or not RE_ID.fullmatch(eid):
            raise PackInputError("BAD_EMPLOYER_ID", f"{ep}.id", "Invalid employer id")
        if eid in seen_emp_ids:
            raise PackInputError("DUPLICATE_EMPLOYER_ID", f"{ep}.id", f"Duplicate employer id {eid!r}")
        seen_emp_ids.add(eid)

        gross = _parse_money(emp["gross_salary_before_standard_deduction"], f"{ep}.gross_salary_before_standard_deduction")
        pt = _parse_money(emp["professional_tax_paid"], f"{ep}.professional_tax_paid") if "professional_tax_paid" in emp else ZERO

        unmod = emp.get("has_unmodelled_exemptions_or_perquisites", False)
        if not isinstance(unmod, bool):
            raise PackInputError("BAD_TYPE", f"{ep}.has_unmodelled_exemptions_or_perquisites", "Expected boolean")
        if unmod:
            blocked_reasons.append({"employer_id": eid, "code": "PERQUISITE_OR_EXEMPTION_NOT_MODELLED"})

        hra_old = ZERO
        if "hra_details" in emp and emp["hra_details"] is not None:
            _check_keys(emp["hra_details"], HRA_REQUIRED, (), f"{ep}.hra_details")
            hra_old = _compute_hra_old(emp["hra_details"], gross, ep, cfg)

        parsed_emps.append({"id": eid, "gross": gross, "pt": pt, "hra_old": hra_old})

    claims = {k: False for k in CLAIMS_KEYS}
    if blocked_reasons:
        return {
            "pack_id": "SALEXEMP_FY2526",
            "pack_version": "0.1.0",
            "status": "SCOPE_BLOCKED",
            "results": None,
            "workings": [{"step": "SAL-00", "rule_id": "R-SAL-02", "text": "Unmodelled perquisites or exemptions", "values": {"blocked_count": str(len(blocked_reasons))}}],
            "warnings": [],
            "scope_blocked": {"code": "PERQUISITE_OR_EXEMPTION_NOT_MODELLED", "reasons": blocked_reasons, "claims": claims},
        }

    total_gross = sum((e["gross"] for e in parsed_emps), ZERO)
    total_hra_old = sum((e["hra_old"] for e in parsed_emps), ZERO)
    total_pt_paid = sum((e["pt"] for e in parsed_emps), ZERO)

    by_regime: dict[str, Any] = {}
    workings: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for reg in regimes:
        if reg == "NEW":
            hra_ex = ZERO
            pt_allowed = ZERO
            std_cap = Decimal(cfg["standard_deduction_new"])
        else:
            hra_ex = total_hra_old
            pt_allowed = min(total_pt_paid, Decimal(cfg["professional_tax_cap"])) if cfg["professional_tax_allowed_old"] else ZERO
            std_cap = Decimal(cfg["standard_deduction_old"])

        gross_after_ex = _q(max(ZERO, total_gross - hra_ex))
        std_ded = _q(min(gross_after_ex, std_cap))
        rem_after_std = _q(max(ZERO, gross_after_ex - std_ded))
        pt_ded = _q(min(rem_after_std, pt_allowed))
        net_sal = _q(max(ZERO, rem_after_std - pt_ded))

        if reg == "OLD" and total_hra_old > ZERO:
            warnings.append({"code": "HRA_EXEMPTION_RULE_2A_NEEDS_CA", "severity": "WARNING", "regime": reg, "message": "Rule 2A HRA exemption uses NEEDS_VERIFICATION parameters"})
        if reg == "OLD" and total_pt_paid > Decimal(cfg["professional_tax_cap"]):
            warnings.append({"code": "PROFESSIONAL_TAX_CLAMPED", "severity": "WARNING", "regime": reg, "message": "Professional tax capped at 2500.00"})
        if reg == "NEW" and (total_hra_old > ZERO or total_pt_paid > ZERO):
            warnings.append({"code": "NEW_REGIME_EXEMPTIONS_DISALLOWED", "severity": "INFO", "regime": reg, "message": "HRA and professional tax disallowed under NEW regime"})
        if gross_after_ex > ZERO and (std_cap + pt_allowed) > gross_after_ex:
            warnings.append({"code": "SALARY_DEDUCTIONS_CLAMPED_TO_ZERO", "severity": "INFO", "regime": reg, "message": "Section 16 deductions limited to gross salary after s.10 exemptions"})

        by_regime[reg] = {
            "gross_total": _fmt(total_gross),
            "hra_exempt": _fmt(hra_ex),
            "gross_after_exemptions": _fmt(gross_after_ex),
            "standard_deduction": _fmt(std_ded),
            "professional_tax": _fmt(pt_ded),
            "salary_net": _fmt(net_sal),
            "heads": {"salary": {"net": _fmt(net_sal)}},
        }
        workings.append(
            {
                "step": f"SAL-{reg}-01",
                "rule_id": "R-SAL-02",
                "text": f"{reg}: gross={_fmt(total_gross)}, hra_ex={_fmt(hra_ex)}, std_ded={_fmt(std_ded)}, pt={_fmt(pt_ded)}, net={_fmt(net_sal)}",
                "values": {
                    "gross_total": _fmt(total_gross),
                    "hra_exempt": _fmt(hra_ex),
                    "standard_deduction": _fmt(std_ded),
                    "professional_tax": _fmt(pt_ded),
                    "salary_net": _fmt(net_sal),
                },
            }
        )

    return {
        "pack_id": "SALEXEMP_FY2526",
        "pack_version": "0.1.0",
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "regime_mode": reg_req,
            "employer_count": len(parsed_emps),
            "by_regime": by_regime,
            "claims": claims,
        },
        "workings": workings,
        "warnings": warnings,
        "scope_blocked": [],
    }


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Never raises on user input: converts PackInputError into INPUT_REJECTED envelope."""
    try:
        return compute(doc, params=params)
    except PackInputError as exc:
        return {
            "pack_id": "SALEXEMP_FY2526",
            "pack_version": "0.1.0",
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": exc.code, "path": exc.path, "message": exc.message}, "claims": {k: False for k in CLAIMS_KEYS}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON and execute SALEXEMP_FY2526."""
    try:
        parsed = parse_strict_json(raw, cfg=params)
    except PackInputError as exc:
        return {
            "pack_id": "SALEXEMP_FY2526",
            "pack_version": "0.1.0",
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": exc.code, "path": exc.path, "message": exc.message}, "claims": {k: False for k in CLAIMS_KEYS}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed, params=params)
