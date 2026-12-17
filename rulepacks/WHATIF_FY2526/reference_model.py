"""WHATIF_FY2526 pure counterfactual delta engine (DRAFT_UNAPPROVED).

Evaluates bounded counterfactual scenarios against a deep copy of base_input
using an injected pure compute(input_doc) callable (or precomputed snapshot
results for standalone JSON invocation), enforcing R8 belated-filer suppression
and strict MAX_SCENARIOS caps. Pure stdlib Decimal arithmetic, zero floats.
"""

from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any, Callable


PACK_ID = "WHATIF_FY2526"
PACK_VERSION = "0.1.0"
PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
SIGNED_MONEY_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)\.[0-9]{2}$")
NONNEG_MONEY_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")

CLAIMS_FALSE = {
    "approved": False,
    "ca_reviewed": False,
    "filing_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "production_ready": False,
    "public_release_authorized": False,
}

TOP_KEYS = {
    "period",
    "act",
    "filing_timeliness",
    "original_return_timely",
    "preferred_regime",
    "base_input",
    "scenarios",
    "precomputed",
    "readings",
}
SCENARIO_KEYS = {"id", "label", "kind", "preferred_regime", "changes"}
VALID_SCENARIO_KINDS = {"IDENTITY", "DEDUCTION_CHANGE", "REGIME_SWITCH", "INCOME_MOVE", "CUSTOM"}
VALID_OPS = {"SET", "ADD_MONEY", "MOVE_MONEY", "DELETE"}

NET_METRIC_KEYS = (
    "net_tax_payable",
    "net_payable",
    "total_tax_payable",
    "tax_payable",
    "total_payable",
    "total_tax",
    "net_tax_liability",
    "total_tax_liability",
)
GROSS_METRIC_KEYS = (
    "gross_tax_before_credits",
    "total_tax_before_credits",
    "total_tax_and_cess",
    "total_tax",
    "gross_tax_liability",
    "total_tax_liability",
)


class WhatIfError(Exception):
    """Domain validation error mapping deterministically to SCOPE_BLOCKED."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _load_default_params() -> dict[str, Any]:
    return json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal)


def _get_param(params_doc: dict[str, Any], param_id: str) -> Any:
    if not isinstance(params_doc, dict) or "parameters" not in params_doc:
        raise WhatIfError("INVALID_PARAMS", "Parameter file missing 'parameters'.")
    entry = params_doc["parameters"].get(param_id)
    if not isinstance(entry, dict) or "value" not in entry:
        raise WhatIfError("INVALID_PARAMS", f"Missing required parameter: {param_id}")
    return entry["value"]


def _get_reading_meta(params_doc: dict[str, Any], reading_id: str) -> dict[str, Any]:
    parameters = params_doc.get("parameters")
    if not isinstance(parameters, dict) or reading_id not in parameters:
        raise WhatIfError("INVALID_PARAMS", f"Missing reading parameter: {reading_id}")
    entry = parameters[reading_id]
    if not isinstance(entry, dict) or "value" not in entry or "allowed_values" not in entry:
        raise WhatIfError("INVALID_PARAMS", f"Malformed reading parameter: {reading_id}")
    return entry


def _envelope_blocked(reason_codes: list[str], message: str) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "period": "FY2025-26",
        "act": "ITA_1961",
        "claims": dict(CLAIMS_FALSE),
        "results": None,
        "workings": {"steps": [], "alternative_total": None},
        "warnings": [],
        "scope_blocked": [{"code": c, "message": message} for c in reason_codes],
        "reason_codes": reason_codes,
        "message": message,
    }


def _parse_money(value: Any, field: str, max_abs: Decimal, max_digits: int, *, signed: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, str):
        raise WhatIfError("INVALID_MONEY", f"{field} must be a 2-decimal string.")
    if len(value) > max_digits:
        raise WhatIfError("DIGIT_LIMIT_EXCEEDED", f"{field} exceeds {max_digits} chars.")
    if value == "-0.00":
        raise WhatIfError("NEGATIVE_ZERO_FORBIDDEN", f"{field} must not be '-0.00'.")
    pat = SIGNED_MONEY_RE if signed else NONNEG_MONEY_RE
    if not pat.fullmatch(value):
        raise WhatIfError("INVALID_MONEY_FORMAT", f"{field} must match strict money format.")
    dec = Decimal(value)
    if abs(dec) > max_abs:
        raise WhatIfError("AMOUNT_EXCEEDS_MAX", f"{field} exceeds max amount.")
    return dec


def _parse_int(value: Any, field: str, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise WhatIfError("INVALID_INTEGER", f"{field} must be integer.")
    if value < lo or value > hi:
        raise WhatIfError("INTEGER_OUT_OF_RANGE", f"{field} must be in [{lo}, {hi}].")
    return value


def _parse_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise WhatIfError("INVALID_BOOLEAN", f"{field} must be boolean.")
    return value


def _check_depth(obj: Any, max_depth: int, cur: int = 1) -> None:
    if cur > max_depth:
        raise WhatIfError("JSON_DEPTH_EXCEEDED", f"Structure depth exceeds {max_depth}.")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_depth(v, max_depth, cur + 1)
    elif isinstance(obj, list):
        for item in obj:
            _check_depth(item, max_depth, cur + 1)


def _fmt_signed(dec: Decimal) -> str:
    q = dec.quantize(Decimal("0.01"))
    if q == 0:
        return "0.00"
    return f"{q:.2f}"


def _validate_path(path: Any, field: str) -> list[str]:
    if not isinstance(path, list) or len(path) == 0 or len(path) > 12:
        raise WhatIfError("INVALID_PATCH_PATH", f"{field} must be non-empty list of <= 12 string segments.")
    out: list[str] = []
    for seg in path:
        if not isinstance(seg, str) or not seg or len(seg) > 64 or seg.startswith("__"):
            raise WhatIfError("INVALID_PATCH_PATH", f"Forbidden path segment in {field}: {seg!r}")
        out.append(seg)
    return out


def _get_at_path(root: dict[str, Any], path: list[str]) -> Any:
    cur: Any = root
    for seg in path:
        if not isinstance(cur, dict) or seg not in cur:
            return None
        cur = cur[seg]
    return cur


def _set_at_path(root: dict[str, Any], path: list[str], value: Any) -> None:
    cur: dict[str, Any] = root
    for seg in path[:-1]:
        nxt = cur.get(seg)
        if nxt is None:
            nxt = {}
            cur[seg] = nxt
        elif not isinstance(nxt, dict):
            raise WhatIfError("INVALID_PATCH_TARGET", f"Non-object intermediate key along path: {seg}")
        cur = nxt
    cur[path[-1]] = copy.deepcopy(value)


def _delete_at_path(root: dict[str, Any], path: list[str]) -> None:
    cur: Any = root
    for seg in path[:-1]:
        if not isinstance(cur, dict) or seg not in cur:
            return
        cur = cur[seg]
    if isinstance(cur, dict):
        cur.pop(path[-1], None)


def _apply_changes(
    base_input: dict[str, Any],
    changes: list[dict[str, Any]],
    max_abs: Decimal,
    max_digits: int,
) -> dict[str, Any]:
    mutated = copy.deepcopy(base_input)
    for idx, ch in enumerate(changes):
        if not isinstance(ch, dict):
            raise WhatIfError("INVALID_CHANGE", f"changes[{idx}] must be an object.")
        op = ch.get("op")
        if op not in VALID_OPS:
            raise WhatIfError("INVALID_CHANGE_OP", f"Unsupported op in changes[{idx}]: {op!r}")
        if op == "SET":
            if "value" not in ch:
                raise WhatIfError("MISSING_REQUIRED_FIELD", f"SET op requires 'value' at changes[{idx}].")
            p = _validate_path(ch.get("path"), f"changes[{idx}].path")
            _set_at_path(mutated, p, ch["value"])
        elif op == "DELETE":
            p = _validate_path(ch.get("path"), f"changes[{idx}].path")
            _delete_at_path(mutated, p)
        elif op == "ADD_MONEY":
            p = _validate_path(ch.get("path"), f"changes[{idx}].path")
            amt = _parse_money(ch.get("amount"), f"changes[{idx}].amount", max_abs, max_digits, signed=True)
            allow_neg = _parse_bool(ch.get("allow_negative", False), f"changes[{idx}].allow_negative")
            cur_raw = _get_at_path(mutated, p)
            cur_dec = Decimal("0.00") if cur_raw is None else _parse_money(cur_raw, "target", max_abs, max_digits, signed=True)
            nxt_dec = cur_dec + amt
            if not allow_neg and nxt_dec < 0:
                raise WhatIfError("NEGATIVE_TARGET_AMOUNT", f"ADD_MONEY yields negative amount at {'.'.join(p)}.")
            _set_at_path(mutated, p, _fmt_signed(nxt_dec))
        elif op == "MOVE_MONEY":
            fp = _validate_path(ch.get("from_path"), f"changes[{idx}].from_path")
            tp = _validate_path(ch.get("to_path"), f"changes[{idx}].to_path")
            amt = _parse_money(ch.get("amount"), f"changes[{idx}].amount", max_abs, max_digits, signed=False)
            src_raw = _get_at_path(mutated, fp)
            src_dec = Decimal("0.00") if src_raw is None else _parse_money(src_raw, "from_path", max_abs, max_digits, signed=True)
            if src_dec < amt:
                raise WhatIfError("INSUFFICIENT_SOURCE_AMOUNT", f"Source at {'.'.join(fp)} below move amount.")
            dst_raw = _get_at_path(mutated, tp)
            dst_dec = Decimal("0.00") if dst_raw is None else _parse_money(dst_raw, "to_path", max_abs, max_digits, signed=True)
            _set_at_path(mutated, fp, _fmt_signed(src_dec - amt))
            _set_at_path(mutated, tp, _fmt_signed(dst_dec + amt))
    return mutated


def _extract_metric(
    out: Any,
    preferred_regime: str | None,
    rd01: str,
    max_abs: Decimal,
    max_digits: int,
) -> dict[str, Any]:
    if not isinstance(out, dict):
        raise WhatIfError("INVALID_COMPUTE_RESULT", "compute() must return a dict.")

    status = out.get("status")
    if status is not None and status != "CALCULATED_UNAPPROVED":
        return {
            "ok": False,
            "status": str(status),
            "reason_codes": list(out.get("reason_codes") or [str(status)]),
        }

    payload: dict[str, Any] = out.get("results") if isinstance(out.get("results"), dict) else out
    search_dicts: list[dict[str, Any]] = []
    if isinstance(payload.get("by_regime"), dict) and payload["by_regime"]:
        by_reg = payload["by_regime"]
        reg_key = preferred_regime if preferred_regime in by_reg else sorted(by_reg.keys())[0]
        reg_blk = by_reg[reg_key]
        if isinstance(reg_blk, dict):
            reg_st = reg_blk.get("status")
            if reg_st is not None and reg_st != "CALCULATED_UNAPPROVED":
                return {
                    "ok": False,
                    "status": str(reg_st),
                    "reason_codes": list(reg_blk.get("reason_codes") or out.get("reason_codes") or [str(reg_st)]),
                }
            if isinstance(reg_blk.get("liability"), dict):
                search_dicts.append(reg_blk["liability"])
            search_dicts.append(reg_blk)
    if isinstance(payload.get("liability"), dict):
        search_dicts.append(payload["liability"])
    search_dicts.append(payload)

    keys = GROSS_METRIC_KEYS + NET_METRIC_KEYS if rd01 == "GROSS_TAX_BEFORE_CREDITS" else NET_METRIC_KEYS
    found_val: Decimal | None = None
    found_key: str | None = None
    for sd in search_dicts:
        for k in keys:
            if k in sd and sd[k] is not None:
                found_val = _parse_money(sd[k], f"compute_result.{k}", max_abs, max_digits, signed=True)
                found_key = k
                break
        if found_val is not None:
            break

    if found_val is None:
        raise WhatIfError("METRIC_NOT_FOUND", "compute() output missing recognizable tax payable metric.")

    eff_regime = None
    for sd in search_dicts:
        r = sd.get("regime") or sd.get("selected_regime") or sd.get("recommended_regime")
        if isinstance(r, str):
            eff_regime = r
            break

    return {
        "ok": True,
        "status": "CALCULATED_UNAPPROVED",
        "amount": found_val,
        "metric_key": found_key,
        "regime": eff_regime or preferred_regime,
    }


def _evaluate_run(
    parsed: dict[str, Any],
    compute_fn: Callable[[dict[str, Any]], dict[str, Any]] | None,
    rd01: str,
    rd02: str,
) -> dict[str, Any]:
    timeliness = parsed["filing_timeliness"]
    orig_timely = parsed["original_return_timely"]
    allow_switch = timeliness in parsed["timely_opt_out_statuses"] or (
        timeliness == "REVISED" and rd02 == "ALLOW_REVISED_IF_ORIG_TIMELY" and orig_timely
    )
    suppression_active = not allow_switch

    base_input = parsed["base_input"]
    base_pref_reg = parsed["preferred_regime"] or base_input.get("regime")
    if base_pref_reg in ("DUAL", "BOTH"):
        base_pref_reg = "NEW"

    if compute_fn is not None:
        base_raw = compute_fn(copy.deepcopy(base_input))
    else:
        base_raw = parsed["precomputed"]["base"]
    base_metric = _extract_metric(base_raw, base_pref_reg, rd01, parsed["max_abs"], parsed["max_digits"])
    if not base_metric["ok"]:
        raise WhatIfError("BASE_COMPUTATION_BLOCKED", f"Base computation did not calculate: {base_metric['reason_codes']}")

    base_amt = base_metric["amount"]
    base_regime = base_metric["regime"] or base_pref_reg or "NEW"

    scen_rows: list[dict[str, Any]] = []
    steps: list[dict[str, Any]] = [
        {
            "step_id": "W-WHAT-BASE",
            "metric_key": base_metric["metric_key"],
            "base_tax_payable": _fmt_signed(base_amt),
            "base_regime": base_regime,
        }
    ]

    for idx, sc in enumerate(parsed["scenarios"], start=1):
        mutated = _apply_changes(base_input, sc["changes"], parsed["max_abs"], parsed["max_digits"])
        sc_pref = sc["preferred_regime"] or mutated.get("regime") or base_pref_reg
        if sc_pref in ("DUAL", "BOTH"):
            sc_pref = base_pref_reg or "NEW"

        if compute_fn is not None:
            sc_raw = compute_fn(copy.deepcopy(mutated))
        else:
            by_sc = parsed["precomputed"]["by_scenario"]
            if sc["id"] not in by_sc:
                raise WhatIfError("MISSING_PRECOMPUTED_SCENARIO", f"Missing precomputed result for {sc['id']}")
            sc_raw = by_sc[sc["id"]]

        sc_metric = _extract_metric(sc_raw, sc_pref, rd01, parsed["max_abs"], parsed["max_digits"])
        if not sc_metric["ok"]:
            row = {
                "id": sc["id"],
                "label": sc["label"],
                "kind": sc["kind"],
                "status": sc_metric["status"],
                "reason_codes": sc_metric["reason_codes"],
                "scenario_tax_payable": None,
                "delta_tax_payable": None,
                "delta_suppressed": True,
                "advisory_note": "Scenario blocked in underlying calculator; no comparison computed.",
            }
            scen_rows.append(row)
            steps.append({"step_id": f"W-WHAT-{idx}", "scenario_id": sc["id"], "status": sc_metric["status"]})
            continue

        sc_amt = sc_metric["amount"]
        sc_regime = sc_metric["regime"] or sc_pref
        is_reg_switch = sc["kind"] == "REGIME_SWITCH" or (
            isinstance(sc_regime, str) and isinstance(base_regime, str) and sc_regime != base_regime
        )

        if suppression_active and is_reg_switch:
            row = {
                "id": sc["id"],
                "label": sc["label"],
                "kind": sc["kind"],
                "status": "SUPPRESSED_REGIME_SWITCH",
                "reason_codes": ["BELATED_REGIME_SWITCH_NOT_PERMITTED"],
                "scenario_tax_payable": None,
                "delta_tax_payable": None,
                "delta_suppressed": True,
                "advisory_note": "Regime opt-out comparison suppressed under s.115BAC(6) due to belated or unverified return timeliness.",
            }
        else:
            delta = sc_amt - base_amt
            note = (
                "Counterfactual tax delta computed under applicable filing mode; DRAFT - not reviewed by a CA."
                if not suppression_active
                else "Non-regime counterfactual delta only; no regime comparison implied; DRAFT - not reviewed by a CA."
            )
            row = {
                "id": sc["id"],
                "label": sc["label"],
                "kind": sc["kind"],
                "status": "CALCULATED_UNAPPROVED",
                "reason_codes": [],
                "scenario_tax_payable": _fmt_signed(sc_amt),
                "delta_tax_payable": _fmt_signed(delta),
                "delta_suppressed": False,
                "advisory_note": note,
            }
        scen_rows.append(row)
        steps.append(
            {
                "step_id": f"W-WHAT-{idx}",
                "scenario_id": sc["id"],
                "status": row["status"],
                "scenario_tax_payable": row["scenario_tax_payable"],
                "delta_tax_payable": row["delta_tax_payable"],
            }
        )

    return {
        "base_tax_payable": _fmt_signed(base_amt),
        "base_regime": base_regime,
        "metric_key": base_metric["metric_key"],
        "suppression_active": suppression_active,
        "allow_regime_switch": allow_switch,
        "scenario_rows": scen_rows,
        "steps": steps,
    }


def _validate_and_parse(
    doc: Any,
    compute_fn: Callable[[dict[str, Any]], dict[str, Any]] | None,
    params_doc: dict[str, Any],
    readings: dict[str, Any] | None,
) -> dict[str, Any]:
    expected_period = _get_param(params_doc, "P_EXPECTED_PERIOD")
    expected_act = _get_param(params_doc, "P_EXPECTED_ACT")
    allowed_tl = set(_get_param(params_doc, "P_ALLOWED_TIMELINESS"))
    timely_statuses = set(_get_param(params_doc, "L_TIMELY_OPT_OUT_STATUSES"))
    max_scenarios = _parse_int(_get_param(params_doc, "L_MAX_SCENARIOS"), "L_MAX_SCENARIOS", 1, 100)
    advisory_label = str(_get_param(params_doc, "P_ADVISORY_LABEL"))
    quantum = str(_get_param(params_doc, "P_MONEY_QUANTUM"))
    if quantum != "0.01":
        raise WhatIfError("INVALID_PARAMS", "Unsupported money quantum.")
    max_bytes = _parse_int(_get_param(params_doc, "P_MAX_INPUT_BYTES"), "P_MAX_INPUT_BYTES", 1, 10485760)
    max_depth = _parse_int(_get_param(params_doc, "P_MAX_JSON_DEPTH"), "P_MAX_JSON_DEPTH", 2, 64)
    max_digits = _parse_int(_get_param(params_doc, "P_MAX_DIGIT_CHARS"), "P_MAX_DIGIT_CHARS", 8, 256)
    max_abs = Decimal(str(_get_param(params_doc, "P_MAX_ABS_AMOUNT")))
    del max_bytes

    rd01_meta = _get_reading_meta(params_doc, "RD-WHAT-01")
    rd02_meta = _get_reading_meta(params_doc, "RD-WHAT-02")

    if compute_fn is not None and not callable(compute_fn):
        raise WhatIfError("INVALID_COMPUTE_CALLABLE", "compute argument must be callable.")

    if not isinstance(doc, dict):
        raise WhatIfError("INVALID_INPUT", "Root input must be a JSON object.")
    _check_depth(doc, max_depth)

    unk_top = sorted(set(doc.keys()) - TOP_KEYS)
    if unk_top:
        raise WhatIfError("UNKNOWN_FIELD", f"Unknown top-level field(s): {unk_top}")

    for req in ("period", "act", "filing_timeliness", "base_input", "scenarios"):
        if req not in doc:
            raise WhatIfError("MISSING_REQUIRED_FIELD", f"Missing required field: {req}")

    if doc["period"] != expected_period:
        raise WhatIfError("UNSUPPORTED_PERIOD", f"Expected period {expected_period}.")
    if doc["act"] != expected_act:
        raise WhatIfError("UNSUPPORTED_ACT", f"Expected act {expected_act}.")

    timeliness = doc["filing_timeliness"]
    if not isinstance(timeliness, str) or timeliness not in allowed_tl:
        raise WhatIfError("INVALID_FILING_TIMELINESS", f"Invalid filing_timeliness: {timeliness!r}")
    orig_timely = _parse_bool(doc.get("original_return_timely", False), "original_return_timely")

    base_input = doc["base_input"]
    if not isinstance(base_input, dict):
        raise WhatIfError("INVALID_BASE_INPUT", "base_input must be a dict.")

    sc_list = doc["scenarios"]
    if not isinstance(sc_list, list):
        raise WhatIfError("INVALID_SCENARIOS", "scenarios must be a list.")
    if len(sc_list) > max_scenarios:
        raise WhatIfError("TOO_MANY_SCENARIOS", f"Scenario count {len(sc_list)} exceeds max {max_scenarios}.")

    seen_ids: set[str] = set()
    parsed_scenarios: list[dict[str, Any]] = []
    for idx, sc in enumerate(sc_list):
        if not isinstance(sc, dict):
            raise WhatIfError("INVALID_SCENARIO", f"scenarios[{idx}] must be an object.")
        unk_s = sorted(set(sc.keys()) - SCENARIO_KEYS)
        if unk_s:
            raise WhatIfError("UNKNOWN_FIELD", f"Unknown scenario field(s): {unk_s}")
        for r in ("id", "changes"):
            if r not in sc:
                raise WhatIfError("MISSING_REQUIRED_FIELD", f"Missing scenarios[{idx}].{r}")
        sid = sc["id"]
        if not isinstance(sid, str) or not sid.strip() or len(sid) > 64 or sid in seen_ids:
            raise WhatIfError("INVALID_SCENARIO_ID", f"Invalid or duplicate scenario id: {sid!r}")
        seen_ids.add(sid)
        kind = sc.get("kind", "CUSTOM")
        if kind not in VALID_SCENARIO_KINDS:
            raise WhatIfError("INVALID_SCENARIO_KIND", f"Invalid scenario kind: {kind!r}")
        changes = sc["changes"]
        if not isinstance(changes, list):
            raise WhatIfError("INVALID_CHANGES", f"scenarios[{idx}].changes must be a list.")
        parsed_scenarios.append({
            "id": sid,
            "label": str(sc.get("label", sid)),
            "kind": kind,
            "preferred_regime": sc.get("preferred_regime"),
            "changes": changes,
        })

    precomputed = doc.get("precomputed")
    if compute_fn is None:
        if not isinstance(precomputed, dict) or "base" not in precomputed or not isinstance(precomputed.get("by_scenario"), dict):
            raise WhatIfError("COMPUTE_CALLABLE_REQUIRED", "Provide compute callable or precomputed.{base, by_scenario}.")
    elif precomputed is not None and not isinstance(precomputed, dict):
        raise WhatIfError("INVALID_PRECOMPUTED", "precomputed must be an object when present.")

    doc_rds = doc.get("readings")
    if doc_rds is not None and not isinstance(doc_rds, dict):
        raise WhatIfError("INVALID_READINGS", "readings must be an object.")
    merged_rds = dict(doc_rds or {})
    if readings is not None:
        if not isinstance(readings, dict):
            raise WhatIfError("INVALID_READINGS", "readings argument must be dict.")
        merged_rds.update(readings)
    unknown_rds = sorted(set(merged_rds.keys()) - {"RD-WHAT-01", "RD-WHAT-02"})
    if unknown_rds:
        raise WhatIfError("UNKNOWN_READING_ID", f"Unsupported reading ID(s): {unknown_rds}")
    rd01 = merged_rds.get("RD-WHAT-01", rd01_meta["value"])
    rd02 = merged_rds.get("RD-WHAT-02", rd02_meta["value"])
    if rd01 not in rd01_meta["allowed_values"]:
        raise WhatIfError("INVALID_READING_VALUE", f"Invalid RD-WHAT-01: {rd01!r}")
    if rd02 not in rd02_meta["allowed_values"]:
        raise WhatIfError("INVALID_READING_VALUE", f"Invalid RD-WHAT-02: {rd02!r}")

    return {
        "filing_timeliness": timeliness,
        "original_return_timely": orig_timely,
        "timely_opt_out_statuses": timely_statuses,
        "preferred_regime": doc.get("preferred_regime"),
        "base_input": base_input,
        "scenarios": parsed_scenarios,
        "precomputed": precomputed,
        "advisory_label": advisory_label,
        "max_abs": max_abs,
        "max_digits": max_digits,
        "rd01": rd01,
        "rd02": rd02,
    }


def run(
    doc: Any,
    compute: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    *,
    params: dict[str, Any] | None = None,
    readings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate counterfactual scenarios cleanly without mutating caller inputs."""
    try:
        params_doc = params if params is not None else _load_default_params()
        parsed = _validate_and_parse(doc, compute, params_doc, readings)
        primary = _evaluate_run(parsed, compute, parsed["rd01"], parsed["rd02"])
    except WhatIfError as exc:
        return _envelope_blocked([exc.code], exc.message)

    warnings: list[dict[str, Any]] = []
    if primary["suppression_active"]:
        warnings.append({
            "code": "BELATED_REGIME_SWITCH_NOTICE",
            "note": "Filing timeliness precludes unrestricted s.115BAC(6) regime opt-out; regime-switch comparison suppressed.",
        })

    alt_total: str | None = None
    alt_rd01 = "GROSS_TAX_BEFORE_CREDITS" if parsed["rd01"] == "NET_TAX_PAYABLE" else "NET_TAX_PAYABLE"
    try:
        out_01 = _evaluate_run(parsed, compute, alt_rd01, parsed["rd02"])
        p_deltas = [(r["id"], r["delta_tax_payable"]) for r in primary["scenario_rows"]]
        a_deltas = [(r["id"], r["delta_tax_payable"]) for r in out_01["scenario_rows"]]
        if out_01["base_tax_payable"] != primary["base_tax_payable"] or p_deltas != a_deltas:
            alt_total = out_01["base_tax_payable"]
            warnings.append({
                "code": "ORDER_DEPENDENT",
                "reading_id": "RD-WHAT-01",
                "selected_reading": parsed["rd01"],
                "alternative_reading": alt_rd01,
                "alternative_base_tax_payable": alt_total,
            })
    except WhatIfError:
        pass

    alt_rd02 = "ALLOW_REVISED_IF_ORIG_TIMELY" if parsed["rd02"] == "BLOCK_REVISED_REGIME_SWITCH" else "BLOCK_REVISED_REGIME_SWITCH"
    if parsed["filing_timeliness"] == "REVISED" and parsed["original_return_timely"]:
        out_02 = _evaluate_run(parsed, compute, parsed["rd01"], alt_rd02)
        if out_02["allow_regime_switch"] != primary["allow_regime_switch"]:
            warnings.append({
                "code": "ORDER_DEPENDENT",
                "reading_id": "RD-WHAT-02",
                "selected_reading": parsed["rd02"],
                "alternative_reading": alt_rd02,
                "alternative_allow_regime_switch": out_02["allow_regime_switch"],
            })

    order_dependent = any(w["code"] == "ORDER_DEPENDENT" for w in warnings)
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "period": "FY2025-26",
        "act": "ITA_1961",
        "claims": dict(CLAIMS_FALSE),
        "results": {
            "advisory_label": parsed["advisory_label"],
            "filing_timeliness": parsed["filing_timeliness"],
            "recommendation_suppressed": primary["suppression_active"],
            "base_regime": primary["base_regime"],
            "base_tax_payable": primary["base_tax_payable"],
            "metric_key": primary["metric_key"],
            "scenarios": primary["scenario_rows"],
            "order_dependent": order_dependent,
            "alternative_total": alt_total,
        },
        "workings": {
            "steps": primary["steps"],
            "alternative_total": alt_total,
        },
        "warnings": warnings,
        "scope_blocked": [],
    }


compute = run


def run_json(
    raw_json: str | bytes,
    compute_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    *,
    params: dict[str, Any] | None = None,
    readings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Strictly decode JSON (reject floats, NaN/Infinity, duplicate keys, huge inputs) and run."""
    try:
        params_doc = params if params is not None else _load_default_params()
        max_bytes = _parse_int(_get_param(params_doc, "P_MAX_INPUT_BYTES"), "P_MAX_INPUT_BYTES", 1, 10485760)
    except WhatIfError as exc:
        return _envelope_blocked([exc.code], exc.message)

    if isinstance(raw_json, bytes):
        if len(raw_json) > max_bytes:
            return _envelope_blocked(["INPUT_TOO_LARGE"], f"Input exceeds {max_bytes} bytes.")
        try:
            text = raw_json.decode("utf-8")
        except UnicodeDecodeError:
            return _envelope_blocked(["INVALID_UTF8"], "Invalid UTF-8.")
    elif isinstance(raw_json, str):
        if len(raw_json.encode("utf-8")) > max_bytes:
            return _envelope_blocked(["INPUT_TOO_LARGE"], f"Input exceeds {max_bytes} bytes.")
        text = raw_json
    else:
        return _envelope_blocked(["INVALID_INPUT"], "raw_json must be str or bytes.")

    def _reject_float(val: str) -> Any:
        raise WhatIfError("FLOAT_NOT_ALLOWED", f"JSON float literal forbidden: {val}")

    def _reject_const(val: str) -> Any:
        raise WhatIfError("NON_FINITE_JSON_CONSTANT", f"Invalid JSON constant: {val}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise WhatIfError("DUPLICATE_KEY", f"Duplicate JSON key rejected: {k}")
            out[k] = v
        return out

    try:
        doc = json.loads(text, parse_float=_reject_float, parse_constant=_reject_const, object_pairs_hook=_no_dup)
    except WhatIfError as exc:
        return _envelope_blocked([exc.code], exc.message)
    except (json.JSONDecodeError, RecursionError):
        return _envelope_blocked(["MALFORMED_JSON"], "Invalid strict JSON input.")
    return run(doc, compute=compute_fn, params=params_doc, readings=readings)
