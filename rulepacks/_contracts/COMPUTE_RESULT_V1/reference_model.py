"""Reference validator and OpenAPI projector for COMPUTE_RESULT_V1 (Python stdlib only)."""

from __future__ import annotations

import copy
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

PACK_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = PACK_DIR / "compute_result.schema.json"

ZERO = Decimal("0.00")

RE_SHA256 = re.compile(r"^[0-9a-f]+\Z")
RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_SUPPRESSION = re.compile(r"^[A-Z0-9_]{3,64}\Z")
RE_RUN_ID = re.compile(r"^run_[0-7][0-9A-HJKMNP-TV-Z]{25}\Z")

TOP_KEYS = (
    "compute_result_version",
    "period",
    "assessment_year",
    "status",
    "regime_mode",
    "filing_timeliness",
    "inputs_complete",
    "input_sha256",
    "claims",
    "pack_manifest",
    "packs",
    "by_regime",
    "comparison",
    "workings",
    "warnings",
    "open_questions",
    "scope_blocked",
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

OPENAPI_CLAIMS_KEYS = (
    "approved",
    "filing_ready",
    "ca_reviewed",
    "production_ready",
)

MANIFEST_KEYS = ("pack_id", "pack_version", "manifest_sha256")
ENVELOPE_KEYS = (
    "pack_id",
    "pack_version",
    "status",
    "results",
    "workings",
    "warnings",
    "scope_blocked",
)
REGIME_KEYS = (
    "regime",
    "status",
    "gross_total_income",
    "chapter_via_deductions",
    "total_income_before_rounding",
    "total_income_rounded",
    "slab_tax",
    "special_rate_tax",
    "rebate_87a",
    "marginal_relief",
    "tax_after_rebate",
    "surcharge",
    "cess",
    "total_tax",
    "taxes_paid",
    "net_tax_payable",
    "refund_due",
)
REGIME_MONEY_REQUIRED = (
    "gross_total_income",
    "chapter_via_deductions",
    "total_income_before_rounding",
    "total_income_rounded",
    "slab_tax",
    "special_rate_tax",
    "rebate_87a",
    "marginal_relief",
    "tax_after_rebate",
    "surcharge",
    "cess",
    "total_tax",
)
COMPARISON_KEYS = (
    "cheaper_regime",
    "difference_rupees",
    "recommendation_suppressed",
    "suppression_reason",
    "summary_lines",
    "disclaimer",
)
WORKING_KEYS = ("step_id", "pack_id", "regime", "rule_id", "label", "values")
WARNING_KEYS = ("code", "severity", "pack_id", "regime", "message")
OPEN_Q_KEYS = (
    "id",
    "question",
    "reading_used",
    "alternative_reading",
    "amount_used",
    "alternative_amount",
    "status",
)
SCOPE_B_KEYS = ("code", "pack_id", "reason", "detail")

ALLOWED_STATUSES = ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED")
ALLOWED_MODES = ("SINGLE_NEW", "SINGLE_OLD", "DUAL")
ALLOWED_TIMELINESS = ("ON_TIME", "BELATED", "REVISED", "UNKNOWN")
ALLOWED_REGIMES = ("NEW", "OLD")
ALLOWED_SCOPES = ("NEW", "OLD", "BOTH", "NONE")
ALLOWED_SEVERITIES = ("INFO", "WARNING", "ACTION_REQUIRED")
ALLOWED_OQ_STATUS = ("NEEDS_CA_REVIEW", "UNRESOLVED")


class InputError(ValueError):
    """Structured error raised when strict JSON parsing or OpenAPI projection fails."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


def load_params(schema_path: Path = SCHEMA_PATH) -> dict[str, Any]:
    """Load contract parameters from schema x-parameters."""
    raw = schema_path.read_text(encoding="utf-8")
    schema = json.loads(raw, parse_float=Decimal)
    return dict(schema["x-parameters"])


PARAMS = load_params()


def _reject_float(token: str) -> Any:
    raise InputError("BAD_NUMBER", "$", f"JSON float literal not permitted: {token!r}")


def _reject_const(token: str) -> Any:
    raise InputError("BAD_NUMBER", "$", f"JSON non-finite constant not permitted: {token!r}")


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise InputError("DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth_and_values(obj: Any, path: str, depth: int, max_depth: int) -> None:
    if depth > max_depth:
        raise InputError("BAD_JSON", path, f"JSON nesting exceeds depth limit {max_depth}")
    if isinstance(obj, bool):
        return
    if isinstance(obj, int):
        return
    if isinstance(obj, str) or obj is None:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise InputError("BAD_JSON", path, "Object keys must be strings")
            _check_depth_and_values(v, f"{path}.{k}", depth + 1, max_depth)
        return
    if isinstance(obj, list):
        for idx, item in enumerate(obj):
            _check_depth_and_values(item, f"{path}[{idx}]", depth + 1, max_depth)
        return
    raise InputError("BAD_TYPE", path, f"Unsupported value type: {type(obj).__name__}")


def parse_strict_json(raw: str | bytes, params: dict[str, Any] | None = None) -> Any:
    """Parse strict UTF-8 JSON without BOM, floats, duplicates, or excessive depth."""
    cfg = PARAMS if params is None else params
    if isinstance(raw, bytes):
        if len(raw) > cfg["max_json_bytes"]:
            raise InputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise InputError("BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > cfg["max_json_bytes"]:
            raise InputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        text = raw
    else:
        raise InputError("BAD_TYPE", "$", "Expected JSON str or bytes")

    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_duplicate_keys,
        )
    except InputError:
        raise
    except json.JSONDecodeError as exc:
        raise InputError("BAD_JSON", "$", f"Malformed JSON: {exc.msg}") from exc

    _check_depth_and_values(parsed, "$", 1, cfg["max_json_depth"])
    return parsed


def _err(errors: list[dict[str, str]], code: str, path: str, message: str) -> None:
    errors.append({"code": code, "path": path, "message": message})


def _check_closed_keys(
    obj: Any,
    expected: tuple[str, ...],
    path: str,
    errors: list[dict[str, str]],
) -> bool:
    if not isinstance(obj, dict):
        _err(errors, "BAD_TYPE", path, f"Expected object, got {type(obj).__name__}")
        return False
    ok = True
    exp_set = set(expected)
    for k in expected:
        if k not in obj:
            _err(errors, "MISSING_FIELD", f"{path}.{k}", f"Missing required key {k!r}")
            ok = False
    for k in sorted(obj):
        if k not in exp_set:
            _err(errors, "UNKNOWN_FIELD", f"{path}.{k}", f"Unknown property {k!r}")
            ok = False
    return ok


def _check_nonempty_str(
    val: Any,
    path: str,
    max_len: int,
    errors: list[dict[str, str]],
) -> str | None:
    if not isinstance(val, str):
        _err(errors, "BAD_TYPE", path, f"Expected string, got {type(val).__name__}")
        return None
    if len(val) == 0:
        _err(errors, "EMPTY_STRING", path, "String must be non-empty")
        return None
    if len(val) > max_len:
        _err(errors, "STRING_TOO_LONG", path, f"String exceeds max length {max_len}")
        return None
    return val


def _parse_money(val: Any, path: str, errors: list[dict[str, str]]) -> Decimal | None:
    if isinstance(val, bool) or not isinstance(val, str):
        _err(errors, "MONEY_FORMAT", path, "Money must be an ASCII 2-decimal string")
        return None
    if not RE_MONEY.fullmatch(val):
        _err(errors, "MONEY_FORMAT", path, f"Invalid unsigned money string {val!r}")
        return None
    return Decimal(val)


def _validate_sha256(val: Any, path: str, length: int, errors: list[dict[str, str]]) -> str | None:
    if not isinstance(val, str):
        _err(errors, "BAD_TYPE", path, "Expected 64-char hex string")
        return None
    if len(val) != length or not RE_SHA256.fullmatch(val):
        _err(errors, "INVALID_SHA256", path, f"Expected {length} lowercase hex characters")
        return None
    return val


def _validate_regime_summary(
    reg_key: str,
    reg_obj: Any,
    path: str,
    errors: list[dict[str, str]],
) -> dict[str, Any] | None:
    if not _check_closed_keys(reg_obj, REGIME_KEYS, path, errors):
        return None

    parsed: dict[str, Any] = {}
    if reg_obj["regime"] != reg_key:
        _err(errors, "REGIME_MISMATCH", f"{path}.regime", f"Expected {reg_key!r}")
    if reg_obj["status"] not in ALLOWED_STATUSES:
        _err(errors, "BAD_STATUS", f"{path}.status", "Invalid regime status")

    for k in REGIME_MONEY_REQUIRED:
        dec = _parse_money(reg_obj[k], f"{path}.{k}", errors)
        if dec is not None:
            parsed[k] = dec

    taxes_paid = reg_obj["taxes_paid"]
    net_payable = reg_obj["net_tax_payable"]
    refund_due = reg_obj["refund_due"]
    if taxes_paid is None:
        if net_payable is not None:
            _err(
                errors,
                "SETTLEMENT_WITHOUT_TAXES_PAID",
                f"{path}.net_tax_payable",
                "net_tax_payable must be null when taxes_paid is null",
            )
        if refund_due is not None:
            _err(
                errors,
                "SETTLEMENT_WITHOUT_TAXES_PAID",
                f"{path}.refund_due",
                "refund_due must be null when taxes_paid is null",
            )
    else:
        paid_dec = _parse_money(taxes_paid, f"{path}.taxes_paid", errors)
        pay_dec = _parse_money(net_payable, f"{path}.net_tax_payable", errors)
        ref_dec = _parse_money(refund_due, f"{path}.refund_due", errors)
        if (
            paid_dec is not None
            and pay_dec is not None
            and ref_dec is not None
            and "total_tax" in parsed
        ):
            if pay_dec > ZERO and ref_dec > ZERO:
                _err(
                    errors,
                    "SETTLEMENT_AMBIGUOUS",
                    path,
                    "net_tax_payable and refund_due cannot both be positive",
                )
            if (parsed["total_tax"] - paid_dec) != (pay_dec - ref_dec):
                _err(
                    errors,
                    "SETTLEMENT_ARITHMETIC",
                    path,
                    "total_tax - taxes_paid must equal net_tax_payable - refund_due",
                )

    parsed["status"] = reg_obj["status"]
    return parsed


def _validate_manifest_and_packs(
    doc: dict[str, Any],
    cfg: dict[str, Any],
    errors: list[dict[str, str]],
) -> bool:
    manifest = doc["pack_manifest"]
    packs = doc["packs"]
    manifest_pairs: list[tuple[str, str]] = []
    pack_pairs: list[tuple[str, str]] = []
    any_pack_blocked = False

    if not isinstance(manifest, list):
        _err(errors, "BAD_TYPE", "$.pack_manifest", "Expected array")
    else:
        if len(manifest) < cfg["min_packs"] or len(manifest) > cfg["max_packs"]:
            _err(errors, "ARRAY_BOUNDS", "$.pack_manifest", "pack_manifest count out of bounds")
        seen_ids: set[str] = set()
        for i, item in enumerate(manifest):
            p = f"$.pack_manifest[{i}]"
            if not _check_closed_keys(item, MANIFEST_KEYS, p, errors):
                continue
            pid = _check_nonempty_str(item["pack_id"], f"{p}.pack_id", cfg["max_id_len"], errors)
            pver = _check_nonempty_str(
                item["pack_version"], f"{p}.pack_version", cfg["max_version_len"], errors
            )
            _validate_sha256(
                item["manifest_sha256"],
                f"{p}.manifest_sha256",
                cfg["sha256_hex_length"],
                errors,
            )
            if pid is not None and pver is not None:
                if pid in seen_ids:
                    _err(errors, "DUPLICATE_PACK_ID", f"{p}.pack_id", f"Duplicate {pid!r}")
                seen_ids.add(pid)
                manifest_pairs.append((pid, pver))

    if not isinstance(packs, list):
        _err(errors, "BAD_TYPE", "$.packs", "Expected array")
    else:
        if len(packs) < cfg["min_packs"] or len(packs) > cfg["max_packs"]:
            _err(errors, "ARRAY_BOUNDS", "$.packs", "packs count out of bounds")
        seen_pack_ids: set[str] = set()
        for i, item in enumerate(packs):
            p = f"$.packs[{i}]"
            if not _check_closed_keys(item, ENVELOPE_KEYS, p, errors):
                continue
            pid = _check_nonempty_str(item["pack_id"], f"{p}.pack_id", cfg["max_id_len"], errors)
            pver = _check_nonempty_str(
                item["pack_version"], f"{p}.pack_version", cfg["max_version_len"], errors
            )
            if item["status"] not in ALLOWED_STATUSES:
                _err(errors, "BAD_PACK_STATUS", f"{p}.status", f"Disallowed pack status {item['status']!r}")
            elif item["status"] == "SCOPE_BLOCKED":
                any_pack_blocked = True
            if item["results"] is not None and not isinstance(item["results"], dict):
                _err(errors, "BAD_TYPE", f"{p}.results", "Pack results must be object or null")
            if not isinstance(item["workings"], (dict, list)):
                _err(errors, "BAD_TYPE", f"{p}.workings", "Pack workings must be object or array")
            if not isinstance(item["warnings"], list):
                _err(errors, "BAD_TYPE", f"{p}.warnings", "Pack warnings must be array")
            if item["scope_blocked"] is not None and not isinstance(
                item["scope_blocked"], (dict, list)
            ):
                _err(
                    errors,
                    "BAD_TYPE",
                    f"{p}.scope_blocked",
                    "Pack scope_blocked must be null, object, or array",
                )
            if pid is not None and pver is not None:
                if pid in seen_pack_ids:
                    _err(errors, "DUPLICATE_PACK_ID", f"{p}.pack_id", f"Duplicate {pid!r}")
                seen_pack_ids.add(pid)
                pack_pairs.append((pid, pver))

    if manifest_pairs and pack_pairs and set(manifest_pairs) != set(pack_pairs):
        _err(
            errors,
            "PACK_MANIFEST_MISMATCH",
            "$.pack_manifest",
            "pack_manifest entries must match executed packs (pack_id, pack_version)",
        )
    return any_pack_blocked


def _validate_comparison(
    doc: dict[str, Any],
    parsed_regimes: dict[str, dict[str, Any]],
    cfg: dict[str, Any],
    errors: list[dict[str, str]],
) -> None:
    comp = doc["comparison"]
    p = "$.comparison"
    if not _check_closed_keys(comp, COMPARISON_KEYS, p, errors):
        return

    if comp["disclaimer"] != cfg["disclaimer_text"]:
        _err(errors, "BAD_DISCLAIMER", f"{p}.disclaimer", "Disclaimer text mismatch")

    suppressed = comp["recommendation_suppressed"]
    if not isinstance(suppressed, bool):
        _err(errors, "BAD_TYPE", f"{p}.recommendation_suppressed", "Expected boolean")
        return

    reason = comp["suppression_reason"]
    cheaper = comp["cheaper_regime"]
    diff_raw = comp["difference_rupees"]
    lines = comp["summary_lines"]

    if not isinstance(lines, list) or len(lines) > cfg["max_summary_lines"]:
        _err(errors, "ARRAY_BOUNDS", f"{p}.summary_lines", "summary_lines must be array within limit")
        lines = []
    else:
        for i, ln in enumerate(lines):
            _check_nonempty_str(ln, f"{p}.summary_lines[{i}]", cfg["max_text_len"], errors)

    timeliness = doc["filing_timeliness"]
    mode = doc["regime_mode"]
    inputs_complete = doc["inputs_complete"] is True
    both_calc = (
        "NEW" in parsed_regimes
        and "OLD" in parsed_regimes
        and parsed_regimes["NEW"]["status"] == "CALCULATED_UNAPPROVED"
        and parsed_regimes["OLD"]["status"] == "CALCULATED_UNAPPROVED"
    )
    must_suppress = timeliness == "BELATED" or mode != "DUAL" or not inputs_complete or not both_calc

    if must_suppress and not suppressed:
        _err(
            errors,
            "COMPARISON_MUST_BE_SUPPRESSED",
            f"{p}.recommendation_suppressed",
            "Recommendation must be suppressed for BELATED, non-DUAL, incomplete, or SCOPE_BLOCKED runs",
        )

    if timeliness == "BELATED":
        if reason != cfg["belated_suppression_code"]:
            _err(
                errors,
                "BELATED_SUPPRESSION_REASON",
                f"{p}.suppression_reason",
                f"Expected {cfg['belated_suppression_code']!r} for BELATED filing",
            )
        banned = [b.lower() for b in cfg["banned_belated_phrases"]]
        for i, ln in enumerate(lines):
            if isinstance(ln, str):
                low = ln.lower()
                for phrase in banned:
                    if phrase in low:
                        _err(
                            errors,
                            "BELATED_SAVINGS_TEXT_FORBIDDEN",
                            f"{p}.summary_lines[{i}]",
                            f"Forbidden belated comparison phrase {phrase!r}",
                        )
                        break

    if suppressed:
        if cheaper is not None:
            _err(
                errors,
                "SUPPRESSED_COMPARISON_NOT_NULL",
                f"{p}.cheaper_regime",
                "cheaper_regime must be null when suppressed",
            )
        if diff_raw is not None:
            _err(
                errors,
                "SUPPRESSED_COMPARISON_NOT_NULL",
                f"{p}.difference_rupees",
                "difference_rupees must be null when suppressed",
            )
        if not isinstance(reason, str) or not RE_SUPPRESSION.fullmatch(reason):
            _err(
                errors,
                "INVALID_SUPPRESSION_REASON",
                f"{p}.suppression_reason",
                "suppression_reason must match ^[A-Z0-9_]{3,64}$ when suppressed",
            )
    else:
        if reason is not None:
            _err(
                errors,
                "UNEXPECTED_SUPPRESSION_REASON",
                f"{p}.suppression_reason",
                "suppression_reason must be null when not suppressed",
            )
        if cheaper not in ("NEW", "OLD", "EQUAL"):
            _err(
                errors,
                "MISSING_COMPARISON_REGIME",
                f"{p}.cheaper_regime",
                "cheaper_regime must be NEW, OLD, or EQUAL when not suppressed",
            )
        diff_dec = _parse_money(diff_raw, f"{p}.difference_rupees", errors)
        if (
            diff_dec is not None
            and both_calc
            and "total_tax" in parsed_regimes["NEW"]
            and "total_tax" in parsed_regimes["OLD"]
        ):
            new_tax = parsed_regimes["NEW"]["total_tax"]
            old_tax = parsed_regimes["OLD"]["total_tax"]
            expected_diff = abs(new_tax - old_tax)
            if diff_dec != expected_diff:
                _err(
                    errors,
                    "COMPARISON_DIFF_MISMATCH",
                    f"{p}.difference_rupees",
                    f"Expected difference_rupees {expected_diff:.2f}, got {diff_dec:.2f}",
                )
            if new_tax < old_tax:
                exp_cheaper = "NEW"
            elif old_tax < new_tax:
                exp_cheaper = "OLD"
            else:
                exp_cheaper = "EQUAL"
            if cheaper in ("NEW", "OLD", "EQUAL") and cheaper != exp_cheaper:
                _err(
                    errors,
                    "COMPARISON_REGIME_MISMATCH",
                    f"{p}.cheaper_regime",
                    f"Expected cheaper_regime {exp_cheaper!r}, got {cheaper!r}",
                )


def validate(doc: Any, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Validate an already-parsed COMPUTE_RESULT_V1 dict against all contract rules."""
    cfg = PARAMS if params is None else params
    errors: list[dict[str, str]] = []

    try:
        _check_depth_and_values(doc, "$", 1, cfg["max_json_depth"])
    except InputError as exc:
        _err(errors, exc.code, exc.path, exc.message)
        return False, errors, {}

    if not _check_closed_keys(doc, TOP_KEYS, "$", errors):
        return False, errors, {}

    if doc["compute_result_version"] != cfg["compute_result_version"]:
        _err(errors, "BAD_VERSION", "$.compute_result_version", "Version mismatch")
    if doc["period"] != cfg["period"]:
        _err(errors, "BAD_PERIOD", "$.period", "Period mismatch")
    if doc["assessment_year"] != cfg["assessment_year"]:
        _err(errors, "BAD_AY", "$.assessment_year", "Assessment year mismatch")
    if doc["status"] not in ALLOWED_STATUSES:
        _err(errors, "BAD_STATUS", "$.status", "Disallowed top-level status")
    if doc["regime_mode"] not in ALLOWED_MODES:
        _err(errors, "BAD_REGIME_MODE", "$.regime_mode", "Invalid regime_mode")
    if doc["filing_timeliness"] not in ALLOWED_TIMELINESS:
        _err(errors, "BAD_FILING_TIMELINESS", "$.filing_timeliness", "Invalid filing_timeliness")
    if not isinstance(doc["inputs_complete"], bool):
        _err(errors, "BAD_TYPE", "$.inputs_complete", "Expected boolean")

    _validate_sha256(doc["input_sha256"], "$.input_sha256", cfg["sha256_hex_length"], errors)

    claims = doc["claims"]
    if _check_closed_keys(claims, CLAIMS_KEYS, "$.claims", errors):
        for k in CLAIMS_KEYS:
            if claims[k] is not False:
                _err(errors, "CLAIM_FLAG_MUST_BE_FALSE", f"$.claims.{k}", f"claims.{k} must be strictly false")

    any_pack_blocked = _validate_manifest_and_packs(doc, cfg, errors)

    by_regime = doc["by_regime"]
    parsed_regimes: dict[str, dict[str, Any]] = {}
    if _check_closed_keys(by_regime, ALLOWED_REGIMES, "$.by_regime", errors):
        mode = doc["regime_mode"]
        new_obj = by_regime["NEW"]
        old_obj = by_regime["OLD"]
        if mode == "SINGLE_NEW":
            if new_obj is None:
                _err(errors, "MISSING_REGIME", "$.by_regime.NEW", "SINGLE_NEW requires NEW summary")
            if old_obj is not None:
                _err(errors, "UNEXPECTED_REGIME", "$.by_regime.OLD", "SINGLE_NEW forbids OLD summary")
        elif mode == "SINGLE_OLD":
            if old_obj is None:
                _err(errors, "MISSING_REGIME", "$.by_regime.OLD", "SINGLE_OLD requires OLD summary")
            if new_obj is not None:
                _err(errors, "UNEXPECTED_REGIME", "$.by_regime.NEW", "SINGLE_OLD forbids NEW summary")
        elif mode == "DUAL":
            if new_obj is None:
                _err(errors, "MISSING_REGIME", "$.by_regime.NEW", "DUAL requires NEW summary")
            if old_obj is None:
                _err(errors, "MISSING_REGIME", "$.by_regime.OLD", "DUAL requires OLD summary")

        for reg_key in ALLOWED_REGIMES:
            val = by_regime[reg_key]
            if val is not None:
                res = _validate_regime_summary(reg_key, val, f"$.by_regime.{reg_key}", errors)
                if res is not None:
                    parsed_regimes[reg_key] = res

    _validate_comparison(doc, parsed_regimes, cfg, errors)

    workings = doc["workings"]
    if not isinstance(workings, list):
        _err(errors, "BAD_TYPE", "$.workings", "Expected array")
    else:
        if len(workings) > cfg["max_workings"]:
            _err(errors, "ARRAY_BOUNDS", "$.workings", "Too many working entries")
        seen_steps: set[str] = set()
        for i, item in enumerate(workings):
            p = f"$.workings[{i}]"
            if not _check_closed_keys(item, WORKING_KEYS, p, errors):
                continue
            sid = _check_nonempty_str(item["step_id"], f"{p}.step_id", cfg["max_id_len"], errors)
            if sid is not None:
                if sid in seen_steps:
                    _err(errors, "DUPLICATE_STEP_ID", f"{p}.step_id", f"Duplicate step_id {sid!r}")
                seen_steps.add(sid)
            _check_nonempty_str(item["pack_id"], f"{p}.pack_id", cfg["max_id_len"], errors)
            if item["regime"] not in ALLOWED_SCOPES:
                _err(errors, "BAD_REGIME", f"{p}.regime", "Invalid workings regime scope")
            _check_nonempty_str(item["rule_id"], f"{p}.rule_id", cfg["max_id_len"], errors)
            _check_nonempty_str(item["label"], f"{p}.label", cfg["max_text_len"], errors)
            if not isinstance(item["values"], dict):
                _err(errors, "BAD_TYPE", f"{p}.values", "values must be object")

    warnings = doc["warnings"]
    needs_open_q = False
    if not isinstance(warnings, list):
        _err(errors, "BAD_TYPE", "$.warnings", "Expected array")
    else:
        if len(warnings) > cfg["max_warnings"]:
            _err(errors, "ARRAY_BOUNDS", "$.warnings", "Too many warnings")
        for i, item in enumerate(warnings):
            p = f"$.warnings[{i}]"
            if not _check_closed_keys(item, WARNING_KEYS, p, errors):
                continue
            code = _check_nonempty_str(item["code"], f"{p}.code", cfg["max_id_len"], errors)
            if code in ("ORDER_DEPENDENT", "READING_AMBIGUOUS"):
                needs_open_q = True
            if item["severity"] not in ALLOWED_SEVERITIES:
                _err(errors, "BAD_SEVERITY", f"{p}.severity", "Invalid severity")
            _check_nonempty_str(item["pack_id"], f"{p}.pack_id", cfg["max_id_len"], errors)
            if item["regime"] not in ALLOWED_SCOPES:
                _err(errors, "BAD_REGIME", f"{p}.regime", "Invalid warning regime scope")
            _check_nonempty_str(item["message"], f"{p}.message", cfg["max_text_len"], errors)

    open_q = doc["open_questions"]
    if not isinstance(open_q, list):
        _err(errors, "BAD_TYPE", "$.open_questions", "Expected array")
    else:
        if len(open_q) > cfg["max_open_questions"]:
            _err(errors, "ARRAY_BOUNDS", "$.open_questions", "Too many open questions")
        if needs_open_q and len(open_q) == 0:
            _err(
                errors,
                "ORDER_DEPENDENT_NEEDS_OPEN_QUESTIONS",
                "$.open_questions",
                "ORDER_DEPENDENT or READING_AMBIGUOUS warning requires open_questions entry with both amounts",
            )
        seen_oq: set[str] = set()
        for i, item in enumerate(open_q):
            p = f"$.open_questions[{i}]"
            if not _check_closed_keys(item, OPEN_Q_KEYS, p, errors):
                continue
            qid = _check_nonempty_str(item["id"], f"{p}.id", cfg["max_id_len"], errors)
            if qid is not None:
                if qid in seen_oq:
                    _err(errors, "DUPLICATE_OPEN_Q_ID", f"{p}.id", f"Duplicate {qid!r}")
                seen_oq.add(qid)
            _check_nonempty_str(item["question"], f"{p}.question", cfg["max_text_len"], errors)
            _check_nonempty_str(item["reading_used"], f"{p}.reading_used", cfg["max_text_len"], errors)
            _check_nonempty_str(
                item["alternative_reading"], f"{p}.alternative_reading", cfg["max_text_len"], errors
            )
            _parse_money(item["amount_used"], f"{p}.amount_used", errors)
            _parse_money(item["alternative_amount"], f"{p}.alternative_amount", errors)
            if item["status"] not in ALLOWED_OQ_STATUS:
                _err(errors, "BAD_OPEN_Q_STATUS", f"{p}.status", "Invalid open question status")

    scope_blocked = doc["scope_blocked"]
    if not isinstance(scope_blocked, list):
        _err(errors, "BAD_TYPE", "$.scope_blocked", "Expected array")
    else:
        if len(scope_blocked) > cfg["max_scope_blocked"]:
            _err(errors, "ARRAY_BOUNDS", "$.scope_blocked", "Too many scope_blocked entries")
        for i, item in enumerate(scope_blocked):
            p = f"$.scope_blocked[{i}]"
            if not _check_closed_keys(item, SCOPE_B_KEYS, p, errors):
                continue
            _check_nonempty_str(item["code"], f"{p}.code", cfg["max_id_len"], errors)
            _check_nonempty_str(item["pack_id"], f"{p}.pack_id", cfg["max_id_len"], errors)
            _check_nonempty_str(item["reason"], f"{p}.reason", cfg["max_text_len"], errors)
            if item["detail"] is not None and not isinstance(item["detail"], dict):
                _err(errors, "BAD_TYPE", f"{p}.detail", "detail must be object or null")

        any_reg_blocked = any(r["status"] == "SCOPE_BLOCKED" for r in parsed_regimes.values())
        if doc["status"] == "SCOPE_BLOCKED":
            if len(scope_blocked) == 0:
                _err(
                    errors,
                    "EMPTY_SCOPE_BLOCKED",
                    "$.scope_blocked",
                    "Top-level SCOPE_BLOCKED requires at least one scope_blocked item",
                )
        elif doc["status"] == "CALCULATED_UNAPPROVED":
            if len(scope_blocked) > 0:
                _err(
                    errors,
                    "UNEXPECTED_SCOPE_BLOCKED",
                    "$.scope_blocked",
                    "CALCULATED_UNAPPROVED requires empty scope_blocked array",
                )
            if any_reg_blocked or any_pack_blocked:
                _err(
                    errors,
                    "STATUS_BLOCK_CONFLICT",
                    "$.status",
                    "Top-level status must be SCOPE_BLOCKED when a regime or pack is SCOPE_BLOCKED",
                )

    ok = len(errors) == 0
    summary = (
        {
            "status": doc["status"],
            "regime_mode": doc["regime_mode"],
            "filing_timeliness": doc["filing_timeliness"],
            "pack_count": len(doc["packs"]),
            "workings_count": len(doc["workings"]),
            "warning_count": len(doc["warnings"]),
            "open_questions_count": len(doc["open_questions"]),
            "scope_blocked_count": len(doc["scope_blocked"]),
            "recommendation_suppressed": doc["comparison"]["recommendation_suppressed"],
        }
        if ok
        else {}
    )
    return ok, errors, summary


def validate_json(raw: str | bytes, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Parse strict JSON text/bytes and validate against COMPUTE_RESULT_V1."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except InputError as exc:
        return False, [{"code": exc.code, "path": exc.path, "message": exc.message}], {}
    return validate(parsed, cfg)


def to_openapi_compute_result(
    doc: dict[str, Any],
    *,
    run_id: str | None = None,
    duration_ms: int | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project a valid COMPUTE_RESULT_V1 document to app/api/openapi.json ComputeResult."""
    ok, errors, _ = validate(doc, params=params)
    if not ok:
        first = errors[0]
        raise InputError(first["code"], first["path"], first["message"])

    packs_out = []
    for item in doc["packs"]:
        env = copy.deepcopy(item)
        if env["results"] is None:
            env["results"] = {"_scope_blocked_results_null": True}
        packs_out.append(env)

    out: dict[str, Any] = {
        "status": doc["status"],
        "input_sha256": doc["input_sha256"],
        "packs": packs_out,
        "claims": {k: False for k in OPENAPI_CLAIMS_KEYS},
    }
    if run_id is not None:
        if not isinstance(run_id, str) or not RE_RUN_ID.fullmatch(run_id):
            raise InputError("BAD_RUN_ID", "$.run_id", f"Invalid Crockford run_id {run_id!r}")
        out["run_id"] = run_id
    if duration_ms is not None:
        if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 0:
            raise InputError("BAD_DURATION", "$.duration_ms", "duration_ms must be non-negative int")
        out["duration_ms"] = duration_ms
    return out


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Standard pack envelope wrapper for contract validation."""
    cfg = PARAMS if params is None else params
    ok, errors, summary = validate(doc, cfg)
    claims = {k: False for k in CLAIMS_KEYS}
    if not ok:
        return {
            "pack_id": cfg["contract_id"],
            "pack_version": cfg["contract_version"],
            "status": "INPUT_REJECTED",
            "results": {"valid": False, "error_count": len(errors), "errors": errors, "claims": claims},
            "workings": [{"step": "CR-VAL", "error_count": len(errors)}],
            "warnings": [],
            "scope_blocked": [],
        }
    return {
        "pack_id": cfg["contract_id"],
        "pack_version": cfg["contract_version"],
        "status": "CALCULATED_UNAPPROVED",
        "results": {"valid": True, "summary": summary, "claims": claims},
        "workings": [{"step": "CR-VAL", "summary": summary}],
        "warnings": [],
        "scope_blocked": [],
    }


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON and run COMPUTE_RESULT_V1 contract validation."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except InputError as exc:
        claims = {k: False for k in CLAIMS_KEYS}
        return {
            "pack_id": cfg["contract_id"],
            "pack_version": cfg["contract_version"],
            "status": "INPUT_REJECTED",
            "results": {
                "valid": False,
                "error_count": 1,
                "errors": [{"code": exc.code, "path": exc.path, "message": exc.message}],
                "claims": claims,
            },
            "workings": [{"step": "CR-PARSE", "error_code": exc.code}],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed, cfg)
