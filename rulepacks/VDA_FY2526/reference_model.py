"""VDA_FY2526: Virtual Digital Assets transfer gains u/s 115BBH & s.194S TDS pass-through.

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
Python 3 standard library only. All statutory rules, rates, currency policy,
and validation ceilings live in params/FY2025-26.json and fail closed if missing.
"""
from __future__ import annotations

import copy
import datetime
import decimal
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any

PACK_ID = "VDA_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MAX_INPUT_STRING_CHARS = 4096

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

RE_ASCII_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")
RE_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
RE_MONEY_2DP = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_QTY_DEC = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,12})?\Z")

ALLOWED_TX_TYPES = ("TRADE", "SWAP", "P2P", "SPEND", "NFT_SALE")
ALLOWED_CATEGORIES = ("CRYPTO", "NFT", "OTHER_VDA")

TOP_REQUIRED = ("period", "act", "transfers")
TOP_OPTIONAL = ("taxpayer", "unattributed_tds_194s", "missing_vda_details")
TAXPAYER_OPTIONAL = ("type", "residency")

ROW_REQUIRED = (
    "id",
    "transfer_date",
    "asset_symbol",
    "currency",
    "full_value_of_consideration",
    "cost_of_acquisition",
)
ROW_OPTIONAL = (
    "acquisition_date",
    "exchange",
    "tx_type",
    "vda_category",
    "quantity",
    "transfer_expenses",
    "mining_or_infra_expenses",
    "tds_194s",
)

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


class PackBlockError(Exception):
    """Coded validation or scope failure mapped to SCOPE_BLOCKED envelope."""

    def __init__(self, code: str, path: str, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message
        self.extra = extra or {}


def load_params(path: Path | str | None = None) -> dict[str, Any]:
    target = PARAMS_PATH if path is None else Path(path)
    text = target.read_bytes().decode("utf-8", errors="strict")

    def _bad_float(tok: str) -> Any:
        raise PackBlockError("MISSING_PARAMETER", "$", f"Float in params: {tok!r}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PackBlockError("MISSING_PARAMETER", "$", f"Duplicate param key {k!r}")
            out[k] = v
        return out

    data = json.loads(text, parse_float=_bad_float, object_pairs_hook=_no_dup)
    if not isinstance(data, dict) or not isinstance(data.get("parameters"), dict):
        raise PackBlockError("MISSING_PARAMETER", "$", "Invalid parameters document")
    return data["parameters"]


def _get_param(params: dict[str, Any], param_id: str) -> Any:
    if param_id not in params or not isinstance(params[param_id], dict) or "value" not in params[param_id]:
        raise PackBlockError("MISSING_PARAMETER", f"$.params.{param_id}", f"Missing required parameter {param_id}")
    return params[param_id]["value"]


def _fmt(val: Decimal) -> str:
    return f"{val.quantize(CENT):.2f}"


def _parse_money(val: Any, path: str, max_abs: Decimal, max_digits: int) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, str):
        raise PackBlockError("INVALID_MONEY", path, "Money must be a 2dp ASCII string, not number or bool")
    if len(val) > max_digits:
        raise PackBlockError("INVALID_MONEY", path, "Money string exceeds maximum digit length")
    if val == "-0.00":
        raise PackBlockError("NEGATIVE_ZERO", path, "Negative zero is not permitted")
    if val.startswith("-"):
        raise PackBlockError("NEGATIVE_NOT_ALLOWED", path, "Negative money amount is not permitted")
    if not RE_MONEY_2DP.match(val):
        raise PackBlockError("INVALID_MONEY", path, f"Expected exact 2dp ASCII string, got {val!r}")
    dec = Decimal(val)
    if dec > max_abs:
        raise PackBlockError("AMOUNT_OUT_OF_RANGE", path, f"Amount {val} exceeds P_MAX_ABS_AMOUNT")
    return dec


def _parse_date(val: Any, path: str) -> datetime.date:
    if not isinstance(val, str):
        raise PackBlockError("INVALID_TYPE", path, "Date must be YYYY-MM-DD string")
    m = RE_DATE.match(val)
    if not m:
        raise PackBlockError("INVALID_DATE", path, f"Invalid YYYY-MM-DD date {val!r}")
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise PackBlockError("INVALID_DATE", path, f"Calendar error in date {val!r}: {exc}") from exc


def _check_depth_and_plain(obj: Any, max_depth: int, max_digits: int) -> None:
    seen: set[int] = set()

    def _walk(node: Any, depth: int, path: str) -> None:
        if depth > max_depth:
            raise PackBlockError("INPUT_TOO_DEEP", path, f"Nesting depth exceeds {max_depth}")
        if isinstance(node, bool) or node is None:
            return
        if isinstance(node, int):
            if len(str(node)) > max_digits:
                raise PackBlockError("INPUT_TOO_LARGE", path, "Integer literal too large")
            return
        if isinstance(node, float):
            raise PackBlockError("INVALID_TYPE", path, "JSON floats are forbidden; use exact decimal strings")
        if isinstance(node, str):
            if len(node) > MAX_INPUT_STRING_CHARS:
                raise PackBlockError("INPUT_TOO_LARGE", path, "String field exceeds 4096 chars")
            return
        obj_id = id(node)
        if obj_id in seen:
            raise PackBlockError("CYCLIC_INPUT", path, "Cyclic container forbidden")
        seen.add(obj_id)
        if isinstance(node, list):
            for idx, item in enumerate(node):
                _walk(item, depth + 1, f"{path}[{idx}]")
        elif isinstance(node, dict):
            for k, v in node.items():
                if not isinstance(k, str):
                    raise PackBlockError("INVALID_TYPE", path, "Keys must be strings")
                _walk(v, depth + 1, f"{path}.{k}")
        else:
            raise PackBlockError("INVALID_TYPE", path, f"Unsupported Python type {type(node).__name__}")
        seen.remove(obj_id)

    _walk(obj, 0, "$")


def _build_claims() -> dict[str, bool]:
    return {k: False for k in CLAIMS_KEYS}


def _scope_blocked_envelope(err: PackBlockError) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "claims": _build_claims(),
        "results": None,
        "workings": {
            "steps": [],
            "alternative_total": None,
        },
        "warnings": [],
        "scope_blocked": [
            {
                "code": err.code,
                "path": err.path,
                "message": err.message,
                **err.extra,
            }
        ],
        "readings": {},
    }


def _validate_and_normalize(doc: Any, params: dict[str, Any]) -> dict[str, Any]:
    max_depth = int(_get_param(params, "P_MAX_JSON_DEPTH"))
    max_digits = int(_get_param(params, "P_MAX_DIGIT_CHARS"))
    max_rows = int(_get_param(params, "P_MAX_ROWS"))
    max_abs = Decimal(_get_param(params, "P_MAX_ABS_AMOUNT"))
    expected_period = _get_param(params, "P_EXPECTED_PERIOD")
    expected_act = _get_param(params, "P_EXPECTED_ACT")
    fy_start = _parse_date(_get_param(params, "P_FY_START"), "$.params.P_FY_START")
    fy_end = _parse_date(_get_param(params, "P_FY_END"), "$.params.P_FY_END")
    allowed_taxpayers = _get_param(params, "P_ALLOWED_TAXPAYER_TYPES")
    allowed_residencies = _get_param(params, "P_ALLOWED_RESIDENCIES")
    required_currency = _get_param(params, "P_REQUIRED_CURRENCY")
    vda_bucket = _get_param(params, "L_VDA_BUCKET")
    vda_rate = Decimal(str(_get_param(params, "L_VDA_RATE_115BBH")))
    allow_other_deductions = bool(_get_param(params, "L_VDA_ALLOW_OTHER_DEDUCTIONS"))
    allow_loss_setoff = bool(_get_param(params, "L_VDA_ALLOW_LOSS_SETOFF"))
    allow_loss_cf = bool(_get_param(params, "L_VDA_ALLOW_LOSS_CARRY_FORWARD"))
    blocked_non_transfers = set(_get_param(params, "P_BLOCKED_NON_TRANSFER_TYPES"))
    rounding_name = _get_param(params, "P_MONEY_ROUNDING")
    rounding_mode = getattr(decimal, rounding_name, None)
    if rounding_mode is None:
        raise PackBlockError("MISSING_PARAMETER", "$.params.P_MONEY_ROUNDING", f"Invalid rounding {rounding_name!r}")
    _ = _get_param(params, "L_VDA_TDS_194S_RATE")
    _ = _get_param(params, "L_VDA_194S_THRESHOLD_SPECIFIED")
    _ = _get_param(params, "L_VDA_194S_THRESHOLD_OTHER")
    _ = _get_param(params, "P_MONEY_QUANTUM")
    _ = _get_param(params, "P_MAX_INPUT_BYTES")

    _check_depth_and_plain(doc, max_depth, max_digits)
    if not isinstance(doc, dict):
        raise PackBlockError("NOT_AN_OBJECT", "$", "Top-level input must be JSON object")

    allowed_top = set(TOP_REQUIRED) | set(TOP_OPTIONAL)
    for k in sorted(doc.keys()):
        if k not in allowed_top:
            raise PackBlockError("UNKNOWN_FIELD", f"$.{k}", f"Unknown top-level field {k!r}")
    for req in TOP_REQUIRED:
        if req not in doc:
            raise PackBlockError("MISSING_FIELD", f"$.{req}", f"Missing required field {req!r}")

    if doc.get("missing_vda_details") is True:
        raise PackBlockError(
            "VDA_LEDGER_MISSING",
            "$.missing_vda_details",
            "RETURN_INPUT_V1 flagged vda_income=true without transfer-level VDA rows",
        )
    if doc.get("missing_vda_details") not in (None, False):
        raise PackBlockError("INVALID_TYPE", "$.missing_vda_details", "missing_vda_details must be boolean")

    if doc["period"] != expected_period:
        raise PackBlockError("PERIOD_MISMATCH", "$.period", f"Expected {expected_period!r}, got {doc['period']!r}")
    if doc["act"] != expected_act:
        raise PackBlockError("ACT_UNSUPPORTED_FOR_FY2526", "$.act", f"Expected {expected_act!r}, got {doc['act']!r}")

    tp = doc.get("taxpayer")
    tp_type = "INDIVIDUAL"
    residency = "ROR"
    if tp is not None:
        if not isinstance(tp, dict):
            raise PackBlockError("INVALID_TYPE", "$.taxpayer", "taxpayer must be object")
        for k in sorted(tp.keys()):
            if k not in TAXPAYER_OPTIONAL:
                raise PackBlockError("UNKNOWN_FIELD", f"$.taxpayer.{k}", f"Unknown field {k!r}")
        if "type" in tp:
            if not isinstance(tp["type"], str) or tp["type"] not in allowed_taxpayers:
                raise PackBlockError("NON_INDIVIDUAL_NOT_SUPPORTED", "$.taxpayer.type", f"Unsupported taxpayer {tp['type']!r}")
            tp_type = tp["type"]
        if "residency" in tp:
            if not isinstance(tp["residency"], str) or tp["residency"] not in allowed_residencies:
                raise PackBlockError("UNSUPPORTED_RESIDENCY", "$.taxpayer.residency", f"Unsupported residency {tp['residency']!r}")
            residency = tp["residency"]

    unattributed_tds = ZERO
    if "unattributed_tds_194s" in doc:
        unattributed_tds = _parse_money(doc["unattributed_tds_194s"], "$.unattributed_tds_194s", max_abs, max_digits)

    raw_rows = doc["transfers"]
    if not isinstance(raw_rows, list):
        raise PackBlockError("INVALID_TYPE", "$.transfers", "transfers must be an array")
    if len(raw_rows) > max_rows:
        raise PackBlockError("INPUT_TOO_LARGE", "$.transfers", f"Transfer rows exceed P_MAX_ROWS ({max_rows})")

    seen_ids: set[str] = set()
    rows: list[dict[str, Any]] = []
    allowed_row_keys = set(ROW_REQUIRED) | set(ROW_OPTIONAL)

    for idx, item in enumerate(raw_rows):
        p = f"$.transfers[{idx}]"
        if not isinstance(item, dict):
            raise PackBlockError("INVALID_TYPE", p, "Each transfer row must be an object")
        for k in sorted(item.keys()):
            if k not in allowed_row_keys:
                raise PackBlockError("UNKNOWN_FIELD", f"{p}.{k}", f"Unknown transfer field {k!r}")
        for req in ROW_REQUIRED:
            if req not in item:
                raise PackBlockError("MISSING_FIELD", f"{p}.{req}", f"Missing required transfer field {req!r}")

        rid = item["id"]
        if not isinstance(rid, str) or not RE_ASCII_ID.match(rid) or len(rid) > 64:
            raise PackBlockError("INVALID_ID", f"{p}.id", f"Transfer id must be valid ASCII identifier, got {rid!r}")
        if rid in seen_ids:
            raise PackBlockError("DUPLICATE_TRANSFER_ID", f"{p}.id", f"Duplicate transfer id {rid!r}")
        seen_ids.add(rid)

        tdate = _parse_date(item["transfer_date"], f"{p}.transfer_date")
        if tdate < fy_start or tdate > fy_end:
            raise PackBlockError(
                "TRANSFER_DATE_OUTSIDE_FY",
                f"{p}.transfer_date",
                f"Transfer date {tdate.isoformat()} falls outside FY2025-26 ({fy_start}..{fy_end})",
            )

        acq_date_str: str | None = None
        if "acquisition_date" in item:
            adate = _parse_date(item["acquisition_date"], f"{p}.acquisition_date")
            if adate > tdate:
                raise PackBlockError(
                    "ACQ_AFTER_TRANSFER_DATE",
                    f"{p}.acquisition_date",
                    f"Acquisition date {adate.isoformat()} cannot follow transfer date {tdate.isoformat()}",
                )
            acq_date_str = adate.isoformat()

        sym = item["asset_symbol"]
        if not isinstance(sym, str) or not RE_ASCII_ID.match(sym) or len(sym) > 32:
            raise PackBlockError("INVALID_ASSET_SYMBOL", f"{p}.asset_symbol", f"Invalid asset_symbol {sym!r}")

        cur = item["currency"]
        if not isinstance(cur, str):
            raise PackBlockError("INVALID_TYPE", f"{p}.currency", "currency must be string")
        if cur != required_currency:
            raise PackBlockError(
                "FOREIGN_CURRENCY_NOT_MODELLED",
                f"{p}.currency",
                f"Only {required_currency} supported; got {cur!r}. Convert upstream before calling VDA_FY2526.",
            )

        tx_type = item.get("tx_type", "TRADE")
        if not isinstance(tx_type, str):
            raise PackBlockError("INVALID_TYPE", f"{p}.tx_type", "tx_type must be string")
        if tx_type in blocked_non_transfers:
            raise PackBlockError(
                "VDA_NON_TRANSFER_NOT_MODELLED",
                f"{p}.tx_type",
                f"Non-transfer VDA event {tx_type!r} is outside s.115BBH transfer scope",
            )
        if tx_type not in ALLOWED_TX_TYPES:
            raise PackBlockError("INVALID_ENUM", f"{p}.tx_type", f"Unsupported tx_type {tx_type!r}")

        vcat = item.get("vda_category", "CRYPTO")
        if not isinstance(vcat, str) or vcat not in ALLOWED_CATEGORIES:
            raise PackBlockError("INVALID_ENUM", f"{p}.vda_category", f"vda_category must be one of {ALLOWED_CATEGORIES}")

        if "exchange" in item and (not isinstance(item["exchange"], str) or len(item["exchange"]) > 64 or not item["exchange"].isascii()):
            raise PackBlockError("INVALID_TYPE", f"{p}.exchange", "exchange must be <= 64 char ASCII string")

        if "quantity" in item:
            q = item["quantity"]
            if not isinstance(q, str) or not RE_QTY_DEC.match(q) or len(q) > max_digits:
                raise PackBlockError("INVALID_QUANTITY", f"{p}.quantity", f"Invalid quantity decimal string {q!r}")

        consideration = _parse_money(item["full_value_of_consideration"], f"{p}.full_value_of_consideration", max_abs, max_digits)
        cost = _parse_money(item["cost_of_acquisition"], f"{p}.cost_of_acquisition", max_abs, max_digits)
        transfer_exp = _parse_money(item["transfer_expenses"], f"{p}.transfer_expenses", max_abs, max_digits) if "transfer_expenses" in item else ZERO
        mining_exp = _parse_money(item["mining_or_infra_expenses"], f"{p}.mining_or_infra_expenses", max_abs, max_digits) if "mining_or_infra_expenses" in item else ZERO
        tds_194s = _parse_money(item["tds_194s"], f"{p}.tds_194s", max_abs, max_digits) if "tds_194s" in item else ZERO

        if tds_194s > consideration:
            raise PackBlockError(
                "TDS_EXCEEDS_CONSIDERATION",
                f"{p}.tds_194s",
                f"Row TDS {tds_194s} exceeds full value of consideration {consideration}",
            )

        rows.append(
            {
                "id": rid,
                "transfer_date": tdate.isoformat(),
                "acquisition_date": acq_date_str,
                "asset_symbol": sym,
                "currency": cur,
                "exchange": item.get("exchange", "UNSPECIFIED"),
                "tx_type": tx_type,
                "vda_category": vcat,
                "quantity": item.get("quantity"),
                "consideration": consideration,
                "cost_of_acquisition": cost,
                "transfer_expenses": transfer_exp,
                "mining_or_infra_expenses": mining_exp,
                "tds_194s": tds_194s,
            }
        )

    return {
        "taxpayer": {"type": tp_type, "residency": residency},
        "vda_bucket": vda_bucket,
        "vda_rate": vda_rate,
        "rounding_mode": rounding_mode,
        "allow_other_deductions": allow_other_deductions,
        "allow_loss_setoff": allow_loss_setoff,
        "allow_loss_cf": allow_loss_cf,
        "unattributed_tds_194s": unattributed_tds,
        "rows": sorted(rows, key=lambda r: (r["transfer_date"], r["id"])),
    }


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    return run(doc, params=params, readings=readings)


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        loaded_params = load_params() if params is None else params
        norm = _validate_and_normalize(doc, loaded_params)
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc)

    allow_other = norm["allow_other_deductions"]
    allow_setoff = norm["allow_loss_setoff"]
    allow_cf = norm["allow_loss_cf"]
    vda_bucket = norm["vda_bucket"]

    total_cons = ZERO
    total_cost = ZERO
    total_disallowed_exp = ZERO
    total_loss_ignored = ZERO
    total_taxable_vda = ZERO
    total_tds_rows = ZERO

    per_transfer: list[dict[str, Any]] = []
    for row in norm["rows"]:
        extra_exp = row["transfer_expenses"] + row["mining_or_infra_expenses"]
        allowed_exp = extra_exp if allow_other else ZERO
        disallowed_exp = ZERO if allow_other else extra_exp

        margin = row["consideration"] - row["cost_of_acquisition"] - allowed_exp
        if margin > ZERO:
            taxable = margin
            loss_ignored = ZERO
            row_status = "POSITIVE_TAXABLE_115BBH"
        elif margin < ZERO:
            taxable = ZERO
            loss_ignored = -margin
            row_status = "LOSS_IGNORED_S115BBH"
        else:
            taxable = ZERO
            loss_ignored = ZERO
            row_status = "BREAK_EVEN"

        total_cons += row["consideration"]
        total_cost += row["cost_of_acquisition"] + allowed_exp
        total_disallowed_exp += disallowed_exp
        total_loss_ignored += loss_ignored
        total_taxable_vda += taxable
        total_tds_rows += row["tds_194s"]

        per_transfer.append(
            {
                "id": row["id"],
                "transfer_date": row["transfer_date"],
                "asset_symbol": row["asset_symbol"],
                "exchange": row["exchange"],
                "tx_type": row["tx_type"],
                "vda_category": row["vda_category"],
                "full_value_of_consideration": _fmt(row["consideration"]),
                "cost_of_acquisition": _fmt(row["cost_of_acquisition"]),
                "disallowed_expenses": _fmt(disallowed_exp),
                "raw_margin": f"-{_fmt(-margin)}" if margin < ZERO else _fmt(margin),
                "taxable_gain_115bbh": _fmt(taxable),
                "loss_ignored_no_setoff": _fmt(loss_ignored),
                "tds_194s": _fmt(row["tds_194s"]),
                "status": row_status,
            }
        )

    # Note: strictly s.115BBH(2)(b) allows zero intra-VDA loss netting when allow_setoff is False
    if allow_setoff and total_loss_ignored > ZERO:
        net_after_setoff = max(ZERO, total_taxable_vda - total_loss_ignored)
        cf_out = max(ZERO, total_loss_ignored - total_taxable_vda) if allow_cf else ZERO
    else:
        net_after_setoff = total_taxable_vda
        cf_out = total_loss_ignored if allow_cf else ZERO

    tds_total = total_tds_rows + norm["unattributed_tds_194s"]

    assert total_cons - total_cost == total_taxable_vda - total_loss_ignored, "VDA margin conservation mismatch"

    indicative_base_tax = (net_after_setoff * norm["vda_rate"]).quantize(CENT, rounding=norm["rounding_mode"])

    warnings: list[dict[str, Any]] = []
    if total_disallowed_exp > ZERO:
        warnings.append(
            {
                "code": "VDA_EXPENSES_DISALLOWED_115BBH",
                "severity": "WARN",
                "message_key": "vda.warn.EXPENSES_DISALLOWED_115BBH",
                "step_id": "W-VDA-1",
                "message": f"Transfer/mining expenses of Rs {_fmt(total_disallowed_exp)} are disallowed u/s 115BBH(2)(a); only cost of acquisition was deducted.",
            }
        )
    if total_loss_ignored > ZERO:
        warnings.append(
            {
                "code": "VDA_LOSS_NON_DEDUCTIBLE_NO_CF",
                "severity": "INFO",
                "message_key": "vda.info.LOSS_NON_DEDUCTIBLE_NO_CF",
                "step_id": "W-VDA-2",
                "message": f"Transfer-level losses of Rs {_fmt(total_loss_ignored)} cannot set off other VDA gains or carry forward u/s 115BBH(2)(b).",
            }
        )

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "claims": _build_claims(),
        "results": {
            "period": _get_param(loaded_params, "P_EXPECTED_PERIOD"),
            "act": _get_param(loaded_params, "P_EXPECTED_ACT"),
            "taxpayer": norm["taxpayer"],
            "buckets": {
                vda_bucket: _fmt(net_after_setoff),
            },
            "credits": {
                "tds_194s_rows": _fmt(total_tds_rows),
                "tds_194s_unattributed": _fmt(norm["unattributed_tds_194s"]),
                "tds_194s_total": _fmt(tds_total),
            },
            "carry_forward_out": {"VDA_LOSS": _fmt(cf_out)} if cf_out > ZERO else {},
            "totals": {
                "transfer_count": len(per_transfer),
                "gross_consideration_total": _fmt(total_cons),
                "cost_of_acquisition_total": _fmt(total_cost),
                "disallowed_expenses_total": _fmt(total_disallowed_exp),
                "taxable_vda_115bbh": _fmt(net_after_setoff),
                "disallowed_vda_loss_total": _fmt(total_loss_ignored),
                "tds_194s_total": _fmt(tds_total),
            },
            "reference_info": {
                "statutory_rate_115bbh": str(norm["vda_rate"]),
                "indicative_base_tax_before_surcharge_cess": _fmt(indicative_base_tax),
                "note": "LIABILITY_FY2526 owns actual tax, surcharge, cess, and TDS credit netting.",
            },
            "transfers": per_transfer,
        },
        "workings": {
            "steps": [
                {
                    "step_id": "W-VDA-1",
                    "description": f"Evaluated {len(per_transfer)} INR transfer(s) independently; only cost of acquisition deducted u/s 115BBH(2)(a).",
                },
                {
                    "step_id": "W-VDA-2",
                    "description": f"Summed positive transfer margins only (VDA_115BBH={_fmt(net_after_setoff)}); ignored negative losses={_fmt(total_loss_ignored)} u/s 115BBH(2)(b).",
                },
            ],
            "alternative_total": None,
        },
        "warnings": warnings,
        "scope_blocked": [],
        "readings": {},
    }


def run_json(text_or_bytes: str | bytes, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        loaded_params = load_params() if params is None else params
        max_bytes = int(_get_param(loaded_params, "P_MAX_INPUT_BYTES"))
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc)

    if isinstance(text_or_bytes, bytes):
        if len(text_or_bytes) > max_bytes:
            return _scope_blocked_envelope(PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes"))
        try:
            text = text_or_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return _scope_blocked_envelope(PackBlockError("INVALID_ENCODING", "$", "Payload is not valid UTF-8"))
    elif isinstance(text_or_bytes, str):
        if len(text_or_bytes.encode("utf-8", errors="replace")) > max_bytes:
            return _scope_blocked_envelope(PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes"))
        text = text_or_bytes
    else:
        return _scope_blocked_envelope(PackBlockError("INVALID_TYPE", "$", "Input must be str or bytes"))

    def _bad_float(tok: str) -> Any:
        raise PackBlockError("INVALID_TYPE", "$", f"JSON float {tok!r} is forbidden")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PackBlockError("DUPLICATE_KEY", "$", f"Duplicate JSON key {k!r}")
            out[k] = v
        return out

    try:
        doc = json.loads(text, parse_float=_bad_float, object_pairs_hook=_no_dup)
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc)
    except json.JSONDecodeError as exc:
        return _scope_blocked_envelope(PackBlockError("INVALID_JSON", "$", f"Invalid JSON: {exc.msg}"))
    return run(doc, params=loaded_params, readings=readings)


def from_return_input(return_input: dict[str, Any]) -> dict[str, Any]:
    """Extract VDA_FY2526 input skeleton from RETURN_INPUT_V1.

    RETURN_INPUT_V1 v1.0 carries screening.vda_income without exchange rows;
    when true, emits missing_vda_details=True so run() fails closed with
    VDA_LEDGER_MISSING.
    """
    if not isinstance(return_input, dict):
        raise PackBlockError("INVALID_TYPE", "$", "return_input must be dict")
    taxpayer_in = return_input.get("taxpayer", {})
    if not isinstance(taxpayer_in, dict):
        raise PackBlockError("INVALID_TYPE", "$.taxpayer", "taxpayer must be object")

    screening = return_input.get("screening", {})
    has_vda = bool(screening.get("vda_income", False)) if isinstance(screening, dict) else False

    period_in = return_input.get("period", {})
    if isinstance(period_in, dict):
        act_str = period_in.get("act", "ITA_1961")
        fy_raw = period_in.get("income_fy")
        period_str = f"FY{fy_raw}" if isinstance(fy_raw, str) and not fy_raw.startswith("FY") else (fy_raw or "UNSPECIFIED")
    else:
        act_str = return_input.get("act", "ITA_1961")
        period_str = period_in if isinstance(period_in, str) else "FY2025-26"

    out: dict[str, Any] = {
        "period": period_str,
        "act": act_str,
        "taxpayer": {
            "type": taxpayer_in.get("type", "INDIVIDUAL"),
            "residency": taxpayer_in.get("residency", "ROR"),
        },
        "transfers": [],
    }
    if has_vda:
        out["missing_vda_details"] = True
    return out


def to_ici_part(
    result: dict[str, Any],
    template_ici: dict[str, Any] | None = None,
    add_tds_credit: bool = True,
) -> dict[str, Any]:
    """Emit ICI 0.1.0 fragment with VDA_115BBH in capital_gains.special and optional 194S TDS credit."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED" or not isinstance(result.get("results"), dict):
        raise PackBlockError("NOT_CALCULATED", "$", "Cannot export ICI fragment from non-calculated result")

    res = result["results"]
    vda_amt = res["buckets"]["VDA_115BBH"]
    tds_amt = res["credits"]["tds_194s_total"]

    if template_ici is None:
        return {
            "capital_gains": {
                "special": [{"bucket": "VDA_115BBH", "amount": vda_amt}] if Decimal(vda_amt) > ZERO else [],
            },
            "credits": {"tds": tds_amt},
        }

    ici_doc = copy.deepcopy(template_ici)

    def _patch_special(block: dict[str, Any]) -> None:
        special = [item for item in block["heads"]["capital_gains"]["special"] if item.get("bucket") != "VDA_115BBH"]
        if Decimal(vda_amt) > ZERO:
            special.append({"bucket": "VDA_115BBH", "amount": vda_amt})
        block["heads"]["capital_gains"]["special"] = special

    if "by_regime" in ici_doc:
        for reg in ("NEW", "OLD"):
            if reg in ici_doc["by_regime"]:
                _patch_special(ici_doc["by_regime"][reg])
    else:
        _patch_special(ici_doc)

    if add_tds_credit and Decimal(tds_amt) > ZERO and isinstance(ici_doc.get("credits"), dict):
        cur_tds = Decimal(ici_doc["credits"].get("tds", "0.00"))
        ici_doc["credits"]["tds"] = _fmt(cur_tds + Decimal(tds_amt))

    return ici_doc
