"""SALPERQ_FY2526 salary perquisite valuation pack (Python stdlib only)."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Mapping

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
PACK_ID = "SALPERQ_FY2526"
PACK_VERSION = "0.1.0"

CENT = Decimal("0.01")
ZERO = Decimal("0.00")

RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")

TOP_REQUIRED = ("period", "act", "regime", "perquisites_by_employer")
EMP_REQUIRED = ("id",)
EMP_OPTIONAL = (
    "base_salary_before_perquisites",
    "employer_fund_contributions",
    "free_meals",
    "gift_vouchers",
    "esop_or_rsu_claimed",
    "other_perquisites",
)
FUND_REQUIRED = ("rpf", "nps", "superannuation")
FUND_OPTIONAL = ("has_accretion_17_2_viia",)
MEAL_REQUIRED = ("meal_count", "employer_cost_total", "employee_recovered", "is_tea_snacks_or_remote")
GIFT_REQUIRED = ("non_cash_gift_value", "cash_gift_value")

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
    """Raised on strict JSON parse error, schema violation, or missing parameter."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


def load_params(params_path: Path = PARAMS_PATH) -> dict[str, Any]:
    """Load parameters mapping id -> value from params/FY2025-26.json."""
    raw = json.loads(params_path.read_text(encoding="utf-8"), parse_float=Decimal)
    return {k: spec["value"] for k, spec in raw["parameters"].items()}


PARAMS = load_params()


def _req_param(cfg: Mapping[str, Any], key: str) -> Any:
    if not isinstance(cfg, Mapping) or key not in cfg or cfg[key] is None:
        raise PackInputError("MISSING_PARAMETER", f"$params.{key}", f"Missing required parameter {key!r}")
    return cfg[key]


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


def _check_depth(obj: Any, path: str, depth: int, max_depth: int, seen: set[int] | None = None) -> None:
    if depth > max_depth:
        raise PackInputError("BAD_JSON", path, f"Depth exceeds {max_depth}")
    if isinstance(obj, (bool, int, str)) or obj is None:
        return
    tracker = set() if seen is None else seen
    oid = id(obj)
    if oid in tracker:
        raise PackInputError("BAD_TYPE", path, "Cyclic container not allowed")
    tracker.add(oid)
    try:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if not isinstance(k, str):
                    raise PackInputError("BAD_JSON", path, "Keys must be strings")
                _check_depth(v, f"{path}.{k}", depth + 1, max_depth, tracker)
            return
        if isinstance(obj, list):
            for i, item in enumerate(obj):
                _check_depth(item, f"{path}[{i}]", depth + 1, max_depth, tracker)
            return
        raise PackInputError("BAD_TYPE", path, f"Unsupported value type {type(obj).__name__}")
    finally:
        tracker.remove(oid)


def parse_strict_json(raw: str | bytes, cfg: dict[str, Any] | None = None) -> Any:
    """Parse strict UTF-8 JSON without BOM, floats, NaN, duplicates, or cycles."""
    p = PARAMS if cfg is None else cfg
    max_bytes = _req_param(p, "max_json_bytes")
    max_depth = _req_param(p, "max_json_depth")
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise PackInputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackInputError("BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
        if text.startswith("\ufeff"):
            raise PackInputError("BAD_JSON", "$", "UTF-8 BOM not allowed")
    elif isinstance(raw, str):
        if raw.startswith("\ufeff"):
            raise PackInputError("BAD_JSON", "$", "UTF-8 BOM not allowed")
        if len(raw.encode("utf-8")) > max_bytes:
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
    _check_depth(parsed, "$", 1, max_depth)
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


def _parse_money(val: Any, path: str, max_chars: int) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, str) or len(val) > max_chars or not RE_MONEY.fullmatch(val):
        raise PackInputError("BAD_MONEY", path, "Money must be unsigned 2-decimal ASCII string")
    return Decimal(val)


def _parse_bool(val: Any, path: str) -> bool:
    if not isinstance(val, bool):
        raise PackInputError("BAD_TYPE", path, "Expected boolean")
    return val


def _parse_int(val: Any, path: str, low: int, high: int) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < low or val > high:
        raise PackInputError("BAD_INT", path, f"Expected integer between {low} and {high}")
    return val


def _envelope_error(code: str, path: str, message: str) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "INPUT_REJECTED",
        "results": {
            "error": {"code": code, "path": path, "message": message},
            "claims": {k: False for k in CLAIMS_KEYS},
        },
        "workings": [],
        "warnings": [],
        "scope_blocked": [],
    }


def _envelope_blocked(code: str, reasons: list[dict[str, Any]], step: str, rule_id: str, text: str) -> dict[str, Any]:
    claims = {k: False for k in CLAIMS_KEYS}
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "results": None,
        "workings": [{"step": step, "rule_id": rule_id, "text": text, "values": {"blocked_count": str(len(reasons))}}],
        "warnings": [],
        "scope_blocked": {"code": code, "reasons": reasons, "claims": claims},
    }


def _allocate_sequential_threshold(amounts: list[Decimal], threshold: Decimal) -> list[Decimal]:
    """Exempt aggregate contributions up to threshold, leaving excess taxable per employer."""
    rem_exempt = max(ZERO, threshold)
    out: list[Decimal] = []
    for amt in amounts:
        used_exempt = min(amt, rem_exempt)
        rem_exempt = max(ZERO, rem_exempt - used_exempt)
        out.append(_q(amt - used_exempt))
    return out


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute s.17(2) taxable perquisites under Rule 3(7)(iii)/(iv) and s.17(2)(vii)."""
    cfg = PARAMS if params is None else params
    max_depth = _req_param(cfg, "max_json_depth")
    max_chars = _req_param(cfg, "max_money_chars")
    supported_period = _req_param(cfg, "supported_period")
    supported_act = _req_param(cfg, "supported_act")
    regimes_cfg = _req_param(cfg, "regimes")
    max_employers = _req_param(cfg, "max_employers")
    max_id_len = _req_param(cfg, "max_id_len")
    fund_threshold = Decimal(str(_req_param(cfg, "fund_excess_threshold")))
    meal_exempt_per_meal = Decimal(str(_req_param(cfg, "meal_exempt_per_meal")))
    meal_allowed_new = bool(_req_param(cfg, "meal_exemption_allowed_new"))
    gift_threshold = Decimal(str(_req_param(cfg, "gift_exempt_threshold")))
    gift_whole = bool(_req_param(cfg, "gift_taxable_whole_above_threshold"))

    if not isinstance(doc, dict):
        raise PackInputError("BAD_TYPE", "$", "Input must be an object")
    _check_depth(doc, "$", 1, max_depth)
    _check_keys(doc, TOP_REQUIRED, (), "$")

    if doc["period"] != supported_period:
        raise PackInputError("PERIOD_NOT_SUPPORTED", "$.period", f"Expected {supported_period!r}")
    if doc["act"] != supported_act:
        raise PackInputError("ACT_NOT_SUPPORTED", "$.act", f"Expected {supported_act!r}")

    reg_req = doc["regime"]
    if reg_req == "DUAL":
        regimes = tuple(regimes_cfg)
    elif isinstance(reg_req, str) and reg_req in regimes_cfg:
        regimes = (reg_req,)
    else:
        raise PackInputError("BAD_REGIME", "$.regime", "Regime must be NEW, OLD, or DUAL")

    emps = doc["perquisites_by_employer"]
    if not isinstance(emps, list) or len(emps) > max_employers:
        raise PackInputError("ARRAY_BOUNDS", "$.perquisites_by_employer", "perquisites_by_employer must be bounded list")

    parsed_emps: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    esop_blocks: list[dict[str, Any]] = []
    unmodelled_blocks: list[dict[str, Any]] = []

    for idx, emp in enumerate(emps):
        ep = f"$.perquisites_by_employer[{idx}]"
        _check_keys(emp, EMP_REQUIRED, EMP_OPTIONAL, ep)
        eid = emp["id"]
        if not isinstance(eid, str) or not eid or len(eid) > max_id_len or not RE_ID.fullmatch(eid):
            raise PackInputError("BAD_EMPLOYER_ID", f"{ep}.id", "Invalid employer id")
        if eid in seen_ids:
            raise PackInputError("DUPLICATE_EMPLOYER_ID", f"{ep}.id", f"Duplicate employer id {eid!r}")
        seen_ids.add(eid)

        base_sal = _parse_money(emp["base_salary_before_perquisites"], f"{ep}.base_salary_before_perquisites", max_chars) if "base_salary_before_perquisites" in emp else ZERO

        esop_flag = _parse_bool(emp.get("esop_or_rsu_claimed", False), f"{ep}.esop_or_rsu_claimed")
        if esop_flag:
            esop_blocks.append({"employer_id": eid, "perquisite": "ESOP_RSU", "code": "ESOP_RSU_USE_ESOP_PACK"})

        other_perqs = emp.get("other_perquisites", [])
        if not isinstance(other_perqs, list):
            raise PackInputError("BAD_TYPE", f"{ep}.other_perquisites", "Expected list of perquisite names")
        for p_idx, pname in enumerate(other_perqs):
            if not isinstance(pname, str) or not pname.strip() or len(pname) > max_id_len:
                raise PackInputError("BAD_TYPE", f"{ep}.other_perquisites[{p_idx}]", "Expected non-empty perquisite name")
            upper_name = pname.strip().upper()
            if "ESOP" in upper_name or "RSU" in upper_name:
                esop_blocks.append({"employer_id": eid, "perquisite": pname, "code": "ESOP_RSU_USE_ESOP_PACK"})
            else:
                unmodelled_blocks.append({"employer_id": eid, "perquisite": pname, "code": "PERQUISITE_NOT_MODELLED"})

        fund_tot = ZERO
        if "employer_fund_contributions" in emp and emp["employer_fund_contributions"] is not None:
            fc = emp["employer_fund_contributions"]
            fp = f"{ep}.employer_fund_contributions"
            _check_keys(fc, FUND_REQUIRED, FUND_OPTIONAL, fp)
            rpf = _parse_money(fc["rpf"], f"{fp}.rpf", max_chars)
            nps = _parse_money(fc["nps"], f"{fp}.nps", max_chars)
            sup = _parse_money(fc["superannuation"], f"{fp}.superannuation", max_chars)
            if _parse_bool(fc.get("has_accretion_17_2_viia", False), f"{fp}.has_accretion_17_2_viia"):
                unmodelled_blocks.append({"employer_id": eid, "perquisite": "17(2)(viia)_accretion", "code": "PERQUISITE_NOT_MODELLED"})
            fund_tot = rpf + nps + sup

        meal_old = meal_new = ZERO
        meal_diff_new = False
        if "free_meals" in emp and emp["free_meals"] is not None:
            fm = emp["free_meals"]
            mp = f"{ep}.free_meals"
            _check_keys(fm, MEAL_REQUIRED, (), mp)
            MAX_INPUT_MEAL_COUNT = 2000  # engineering limit, not law (D-RL1)
            mcnt = _parse_int(fm["meal_count"], f"{mp}.meal_count", 0, MAX_INPUT_MEAL_COUNT)
            mcost = _parse_money(fm["employer_cost_total"], f"{mp}.employer_cost_total", max_chars)
            mrec = _parse_money(fm["employee_recovered"], f"{mp}.employee_recovered", max_chars)
            is_exempt_tea = _parse_bool(fm["is_tea_snacks_or_remote"], f"{mp}.is_tea_snacks_or_remote")
            if mrec > mcost:
                raise PackInputError("INCONSISTENT_MEAL_RECOVERY", f"{mp}.employee_recovered", "Recovered amount exceeds cost")
            if not is_exempt_tea and mcost > ZERO:
                exempt_cap = Decimal(mcnt) * meal_exempt_per_meal
                meal_old = _q(max(ZERO, mcost - exempt_cap - mrec))
                meal_new = meal_old if meal_allowed_new else _q(max(ZERO, mcost - mrec))
                if meal_new != meal_old:
                    meal_diff_new = True

        gift_nc = gift_c = ZERO
        if "gift_vouchers" in emp and emp["gift_vouchers"] is not None:
            gv = emp["gift_vouchers"]
            gp = f"{ep}.gift_vouchers"
            _check_keys(gv, GIFT_REQUIRED, (), gp)
            gift_nc = _parse_money(gv["non_cash_gift_value"], f"{gp}.non_cash_gift_value", max_chars)
            gift_c = _parse_money(gv["cash_gift_value"], f"{gp}.cash_gift_value", max_chars)

        parsed_emps.append(
            {
                "id": eid,
                "base": base_sal,
                "fund_tot": fund_tot,
                "meal_old": meal_old,
                "meal_new": meal_new,
                "meal_diff_new": meal_diff_new,
                "gift_nc": gift_nc,
                "gift_c": gift_c,
            }
        )

    if esop_blocks:
        return _envelope_blocked(
            "ESOP_RSU_USE_ESOP_PACK",
            esop_blocks,
            "PERQ-00",
            "R-PERQ-SCOPE",
            "ESOP/RSU perquisites must be routed to specialized ESOP pack",
        )
    if unmodelled_blocks:
        return _envelope_blocked(
            "PERQUISITE_NOT_MODELLED",
            unmodelled_blocks,
            "PERQ-00",
            "R-PERQ-SCOPE",
            "Unmodelled perquisites present: " + ", ".join(b["perquisite"] for b in unmodelled_blocks),
        )

    # Type 1: aggregate fund > 7,50,000 sequential attribution
    fund_taxables = _allocate_sequential_threshold([e["fund_tot"] for e in parsed_emps], fund_threshold)

    # Type 3: gift vouchers aggregate threshold > 5,000 (whole vs excess ADR-011)
    total_gift_nc = sum((e["gift_nc"] for e in parsed_emps), ZERO)
    gift_exceeds = total_gift_nc > gift_threshold
    if gift_exceeds:
        gift_nc_taxable = [e["gift_nc"] for e in parsed_emps] if gift_whole else _allocate_sequential_threshold([e["gift_nc"] for e in parsed_emps], gift_threshold)
        gift_nc_alt = _allocate_sequential_threshold([e["gift_nc"] for e in parsed_emps], gift_threshold) if gift_whole else [e["gift_nc"] for e in parsed_emps]
    else:
        gift_nc_taxable = [ZERO for _ in parsed_emps]
        gift_nc_alt = [ZERO for _ in parsed_emps]

    by_regime: dict[str, Any] = {}
    workings: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for reg in regimes:
        per_emp_rows: list[dict[str, Any]] = []
        tot_perq = ZERO
        alt_tot = ZERO
        order_dep = False

        for idx, e in enumerate(parsed_emps):
            f_tax = fund_taxables[idx]
            m_tax = e["meal_new"] if reg == "NEW" else e["meal_old"]
            g_tax = _q(gift_nc_taxable[idx] + e["gift_c"])
            emp_tot = _q(f_tax + m_tax + g_tax)

            m_alt = e["meal_old"] if (reg == "NEW" and e["meal_diff_new"]) else m_tax
            g_alt = _q(gift_nc_alt[idx] + e["gift_c"])
            alt_emp = _q(f_tax + m_alt + g_alt)

            tot_perq += emp_tot
            alt_tot += alt_emp

            per_emp_rows.append(
                {
                    "id": e["id"],
                    "fund_excess_taxable": _fmt(f_tax),
                    "free_meals_taxable": _fmt(m_tax),
                    "gift_vouchers_taxable": _fmt(g_tax),
                    "taxable_perquisite": _fmt(emp_tot),
                    "gross_salary_before_standard_deduction": _fmt(e["base"] + emp_tot),
                    "perquisites_17_2": _fmt(emp_tot),
                }
            )

        tot_perq = _q(tot_perq)
        alt_tot = _q(alt_tot)

        if gift_exceeds or (reg == "NEW" and any(e["meal_diff_new"] for e in parsed_emps)):
            order_dep = True
            warnings.append(
                {
                    "code": "ORDER_DEPENDENT_READING",
                    "severity": "WARNING",
                    "regime": reg,
                    "message": f"{reg} perquisite valuation has legal reading alternative: primary={_fmt(tot_perq)}, alternative={_fmt(alt_tot)}",
                }
            )

        reg_obj: dict[str, Any] = {
            "total_taxable_perquisites": _fmt(tot_perq),
            "order_dependent": order_dep,
            "salary_by_employer": per_emp_rows,
        }
        if order_dep:
            reg_obj["alternative_total"] = _fmt(alt_tot)
        by_regime[reg] = reg_obj

        workings.append(
            {
                "step": f"PERQ-{reg}-01",
                "rule_id": "R-PERQ-01..03",
                "text": f"{reg}: total_taxable_perquisites={_fmt(tot_perq)}, order_dependent={str(order_dep).lower()}",
                "values": {
                    "total_taxable_perquisites": _fmt(tot_perq),
                    "order_dependent": str(order_dep).lower(),
                    **({"alternative_total": _fmt(alt_tot)} if order_dep else {}),
                },
            }
        )

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "regime_mode": reg_req,
            "employer_count": len(parsed_emps),
            "by_regime": by_regime,
            "claims": {k: False for k in CLAIMS_KEYS},
        },
        "workings": workings,
        "warnings": warnings,
        "scope_blocked": [],
    }


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Never raises on user input or missing parameters: returns INPUT_REJECTED envelope."""
    try:
        return compute(doc, params=params)
    except PackInputError as exc:
        return _envelope_error(exc.code, exc.path, exc.message)


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON and run SALPERQ_FY2526."""
    try:
        parsed = parse_strict_json(raw, cfg=params)
    except PackInputError as exc:
        return _envelope_error(exc.code, exc.path, exc.message)
    return run(parsed, params=params)


def from_return_input(return_input: dict[str, Any]) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 to SALPERQ_FY2526 input shape (pure, no I/O)."""
    if not isinstance(return_input, dict) or "period" not in return_input or "salary_by_employer" not in return_input:
        raise PackInputError("BAD_TYPE", "$", "Expected RETURN_INPUT_V1 dict")
    period = return_input["period"]
    fy = period.get("income_fy")
    period_str = f"FY{fy}" if isinstance(fy, str) and fy else ""
    reg_raw = return_input.get("regime", "NEW")
    esop_screen = bool(return_input.get("screening", {}).get("deferred_esop_tax", False))
    rows: list[dict[str, Any]] = []
    for idx, emp in enumerate(return_input["salary_by_employer"]):
        gross = emp.get("gross_salary_before_standard_deduction")
        row: dict[str, Any] = {
            "id": emp["id"],
            "base_salary_before_perquisites": "0.00" if gross is None else gross,
        }
        nps_val = emp.get("employer_nps_80ccd2") or "0.00"
        if Decimal(str(nps_val)) > ZERO:
            row["employer_fund_contributions"] = {"rpf": "0.00", "nps": nps_val, "superannuation": "0.00"}
        if idx == 0 and esop_screen:
            row["esop_or_rsu_claimed"] = True
        rows.append(row)
    if not rows and esop_screen:
        rows.append({"id": "EMP_ESOP", "base_salary_before_perquisites": "0.00", "esop_or_rsu_claimed": True})
    return {
        "period": period_str,
        "act": period.get("act", ""),
        "regime": "DUAL" if reg_raw == "BOTH" else reg_raw,
        "perquisites_by_employer": rows,
    }


def _age_category_from_return(return_input: dict[str, Any], cfg: dict[str, Any]) -> str:
    dob = date.fromisoformat(return_input["taxpayer"]["dob"])
    fy_start = int(return_input["period"]["income_fy"].split("-")[0])
    period_end = date(fy_start + 1, int(_req_param(cfg, "fy_end_month")), int(_req_param(cfg, "fy_end_day")))
    ref_day = period_end + timedelta(days=1)
    age = ref_day.year - dob.year - ((ref_day.month, ref_day.day) < (dob.month, dob.day))
    if age >= int(_req_param(cfg, "super_senior_age_threshold")):
        return "SUPER_SENIOR"
    if age >= int(_req_param(cfg, "senior_age_threshold")):
        return "SENIOR"
    return "BELOW_60"


def _empty_ici_block(sal_net: str) -> dict[str, Any]:
    return {
        "heads": {
            "salary": {"net": sal_net},
            "house_property": {"net": "0.00"},
            "business_profession": {"net": "0.00", "speculative_net": "0.00"},
            "capital_gains": {"normal_rate": "0.00", "special": []},
            "other_sources": {"normal_rate": "0.00", "special": []},
        },
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": {"chapter_via_allowed": "0.00", "by_section": {}},
        "exempt_income_for_rate": {"agricultural": "0.00"},
    }


def to_ici_part(result: dict[str, Any], return_input: dict[str, Any] | None = None, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Emit ICI 0.1 fragment (heads.salary.net holding total taxable perquisites)."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise PackInputError("RESULT_NOT_CALCULATED", "$.status", "Cannot convert non-calculated result to ICI 0.1")
    res = result["results"]
    mode = res["regime_mode"]
    by_reg = res["by_regime"]

    if return_input is None:
        if mode == "DUAL":
            return {"by_regime": {reg: {"heads": {"salary": {"net": by_reg[reg]["total_taxable_perquisites"]}}} for reg in ("NEW", "OLD")}}
        return {"regime": mode, "heads": {"salary": {"net": by_reg[mode]["total_taxable_perquisites"]}}}

    cfg = PARAMS if params is None else params
    tp = return_input["taxpayer"]
    cr = return_input["credits"]
    base: dict[str, Any] = {
        "ici_version": "0.1",
        "period": dict(return_input["period"]),
        "taxpayer": {
            "type": tp["type"],
            "residency": tp["residency"],
            "dob": tp["dob"],
            "age_category": _age_category_from_return(return_input, cfg),
        },
        "credits": {
            "tds": cr["tds"] or "0.00",
            "tcs": cr["tcs"] or "0.00",
            "advance_tax": cr["advance_tax"] or "0.00",
            "self_assessment_tax": cr["self_assessment_tax"] or "0.00",
        },
    }
    if mode == "DUAL":
        base["by_regime"] = {
            reg: _empty_ici_block(by_reg[reg]["total_taxable_perquisites"])
            for reg in ("NEW", "OLD")
        }
    else:
        base["regime"] = mode
        base.update(_empty_ici_block(by_reg[mode]["total_taxable_perquisites"]))
    return base
