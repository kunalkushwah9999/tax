"""Reference validator and 0.1<->0.1.1 compatibility bridge for ICI_0_1_1 (stdlib only)."""

from __future__ import annotations

import copy
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

PACK_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = PACK_DIR / "ici_0_1_1.schema.json"

ZERO = Decimal("0.00")

RE_MONEY = re.compile(r"^-?(0|[1-9][0-9]{0,14})\.[0-9]{2}\Z")
RE_SPAN = re.compile(r"^([0-9]{4})-([0-9]{2})\Z")
RE_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
RE_SECTION_KEY = re.compile(r"^80[0-9A-Z]*(_[0-9A-Z]+)*\Z")
RE_SETOFF_KEY = re.compile(r"^[A-Z][A-Z0-9_]*\Z")
RE_DOC_ID = re.compile(r"^[A-Za-z0-9_.:-]+\Z")
RE_FIELD_PATH = re.compile(r"^[A-Za-z0-9_.\[\]]+\Z")

SINGLE_REQUIRED = (
    "ici_version",
    "period",
    "taxpayer",
    "regime",
    "heads",
    "set_off",
    "deductions",
    "exempt_income_for_rate",
    "credits",
)
DUAL_REQUIRED = ("ici_version", "period", "taxpayer", "by_regime", "credits")
TOP_OPTIONAL = ("filing_context", "document_id", "parent_document_id", "provenance")
BLOCK_KEYS = ("heads", "set_off", "deductions", "exempt_income_for_rate")
HEAD_KEYS = ("salary", "house_property", "business_profession", "capital_gains", "other_sources")
CREDIT_KEYS = ("tds", "tcs", "advance_tax", "self_assessment_tax")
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


class InputError(ValueError):
    """Raised when strict JSON parsing or 0.1->0.1.1 upgrade fails."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


class LossyDowngradeError(InputError):
    """Raised when downgrading ICI 0.1.1 -> 0.1 would lose semantic data."""


def load_params(schema_path: Path = SCHEMA_PATH) -> dict[str, Any]:
    """Load parameters dynamically from schema x-parameters."""
    schema = json.loads(schema_path.read_text(encoding="utf-8"), parse_float=Decimal)
    return dict(schema["x-parameters"])


PARAMS = load_params()


def _reject_float(token: str) -> Any:
    raise InputError("BAD_NUMBER", "$", f"Float literal not permitted: {token!r}")


def _reject_const(token: str) -> Any:
    raise InputError("BAD_NUMBER", "$", f"Non-finite constant not permitted: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise InputError("DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth_and_types(obj: Any, path: str, depth: int, max_depth: int) -> None:
    if depth > max_depth:
        raise InputError("BAD_JSON", path, f"Depth exceeds {max_depth}")
    if isinstance(obj, (bool, int, str)) or obj is None:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise InputError("BAD_JSON", path, "Keys must be strings")
            _check_depth_and_types(v, f"{path}.{k}", depth + 1, max_depth)
        return
    if isinstance(obj, list):
        for i, item in enumerate(obj):
            _check_depth_and_types(item, f"{path}[{i}]", depth + 1, max_depth)
        return
    raise InputError("WRONG_TYPE", path, f"Unsupported value type {type(obj).__name__}")


def parse_strict_json(raw: str | bytes, params: dict[str, Any] | None = None) -> Any:
    """Strict UTF-8 JSON parser forbidding BOM, floats, NaN, dup keys, deep recursion."""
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
        raise InputError("WRONG_TYPE", "$", "Expected JSON str or bytes")
    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except InputError:
        raise
    except json.JSONDecodeError as exc:
        raise InputError("BAD_JSON", "$", f"Malformed JSON: {exc.msg}") from exc
    _check_depth_and_types(parsed, "$", 1, cfg["max_json_depth"])
    return parsed


def _add(
    out: list[dict[str, str]],
    code: str,
    field: str,
    message: str,
    rule_id: str,
    severity: str = "ERROR",
) -> None:
    out.append({"code": code, "severity": severity, "field": field, "rule_id": rule_id, "message": message})


def _join(base: str, child: str) -> str:
    return f"{base}.{child}" if base else child


def _keys(
    node: Any,
    required: tuple[str, ...],
    path: str,
    rule: str,
    out: list[dict[str, str]],
    optional: tuple[str, ...] = (),
) -> bool:
    if not isinstance(node, dict):
        _add(out, "WRONG_TYPE", path or "$", "expected a JSON object", rule)
        return False
    allowed = set(required) | set(optional)
    for key in required:
        if key not in node:
            _add(out, "MISSING_KEY", _join(path, key), f"missing required key {key!r}", rule)
    for key in sorted(node):
        if key not in allowed:
            _add(out, "UNKNOWN_KEY", _join(path, key), f"unknown key {key!r}", rule)
    return True


def is_money(value: Any) -> bool:
    """True when value is an ASCII 2-decimal money string other than -0.00."""
    if isinstance(value, bool) or not isinstance(value, str):
        return False
    return RE_MONEY.fullmatch(value) is not None and value != "-0.00"


def _money(
    value: Any,
    path: str,
    out: list[dict[str, str]],
    signed: bool = False,
    rule: str = "R-ICI-04",
) -> Decimal | None:
    if not is_money(value):
        _add(out, "BAD_MONEY", path, "money must be an ASCII string with exactly two decimals", rule)
        return None
    amt = Decimal(value)
    if amt < ZERO and not signed:
        _add(out, "NEGATIVE_NOT_ALLOWED", path, "negative amount not allowed here", "R-ICI-05")
        return None
    return amt


def _money_object(
    node: Any,
    keys: tuple[str, ...],
    path: str,
    rule: str,
    out: list[dict[str, str]],
) -> None:
    if not _keys(node, keys, path, rule, out):
        return
    for k in keys:
        if k in node:
            _money(node[k], _join(path, k), out, rule=rule)


def _span_start(value: Any, cfg: dict[str, Any]) -> int | None:
    if not isinstance(value, str):
        return None
    m = RE_SPAN.fullmatch(value)
    if m is None:
        return None
    start = int(m.group(1))
    mod = cfg["year_modulo"]
    if int(m.group(2)) != (start + 1) % mod or not cfg["span_start_min"] <= start <= cfg["span_start_max"]:
        return None
    return start


def _add_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return date(day.year + years, 3, 1)


def age_category_for(dob: date, period_end: date, cfg: dict[str, Any] | None = None) -> str:
    """Derive taxpayer age category on period_end using preceding-day attainment rule."""
    c = PARAMS if cfg is None else cfg
    shift = timedelta(days=1) if c["age_attained_on_preceding_day"] else timedelta(days=0)
    if (_add_years(dob, c["age_threshold_super_senior"]) - shift) <= period_end:
        return "SUPER_SENIOR"
    if (_add_years(dob, c["age_threshold_senior"]) - shift) <= period_end:
        return "SENIOR"
    return "BELOW_60"


def _parse_iso_date(text: Any) -> date | None:
    if not isinstance(text, str) or not RE_DATE.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _check_period(period: Any, cfg: dict[str, Any], out: list[dict[str, str]]) -> date | None:
    if not _keys(period, ("act", "income_fy", "assessment_year", "tax_year"), "period", "R-ICI-06", out):
        return None
    act = period.get("act")
    if act not in cfg["acts"]:
        _add(out, "BAD_ENUM", "period.act", f"act must be one of {cfg['acts']}", "R-ICI-06")
        return None
    if act == "ITA_1961":
        fy_start = _span_start(period.get("income_fy"), cfg)
        ay_start = _span_start(period.get("assessment_year"), cfg)
        if "income_fy" in period and fy_start is None:
            _add(out, "BAD_PERIOD", "period.income_fy", "income_fy must look like 2025-26", "R-ICI-06")
        if "assessment_year" in period and ay_start is None:
            _add(out, "BAD_PERIOD", "period.assessment_year", "assessment_year must look like 2026-27", "R-ICI-06")
        if fy_start is not None and ay_start is not None and ay_start != fy_start + 1:
            _add(out, "BAD_PERIOD", "period.assessment_year", "assessment_year must follow income_fy", "R-ICI-06")
        if period.get("tax_year") is not None:
            _add(out, "BAD_PERIOD", "period.tax_year", "tax_year must be null under ITA_1961", "R-ICI-06")
        start = fy_start
    else:
        start = _span_start(period.get("tax_year"), cfg)
        if "tax_year" in period and start is None:
            _add(out, "BAD_PERIOD", "period.tax_year", "tax_year must look like 2026-27", "R-ICI-06")
        for k in ("income_fy", "assessment_year"):
            if period.get(k) is not None:
                _add(out, "BAD_PERIOD", _join("period", k), f"{k} must be null under ITA_2025", "R-ICI-06")
    return date(start + 1, 3, 31) if start is not None else None


def _check_taxpayer(
    taxpayer: Any,
    period_end: date | None,
    cfg: dict[str, Any],
    out: list[dict[str, str]],
) -> tuple[str | None, date | None]:
    if not _keys(taxpayer, ("type", "residency", "dob", "age_category"), "taxpayer", "R-ICI-07", out):
        return None, None
    for key, allowed in (
        ("type", cfg["taxpayer_types"]),
        ("residency", cfg["residencies"]),
        ("age_category", cfg["age_categories"]),
    ):
        if key in taxpayer and taxpayer[key] not in allowed:
            _add(out, "BAD_ENUM", _join("taxpayer", key), f"{key} must be one of {allowed}", "R-ICI-07")
    dob = _parse_iso_date(taxpayer.get("dob")) if "dob" in taxpayer else None
    if "dob" in taxpayer and dob is None:
        _add(out, "BAD_DATE", "taxpayer.dob", "dob must be YYYY-MM-DD", "R-ICI-07")
    if dob is None:
        return None, None
    earliest = date.fromisoformat(cfg["earliest_plausible_dob"])
    if dob < earliest:
        _add(out, "DOB_IMPLAUSIBLE", "taxpayer.dob", "dob earlier than sanity bound", "R-ICI-07", "WARNING")
    if period_end is None or dob > period_end:
        if period_end is not None:
            _add(out, "DOB_AFTER_PERIOD_END", "taxpayer.dob", "dob is after period end", "R-ICI-07")
        return None, dob
    expected = age_category_for(dob, period_end, cfg)
    if taxpayer.get("age_category") in cfg["age_categories"] and taxpayer["age_category"] != expected:
        _add(
            out,
            "AGE_CATEGORY_MISMATCH",
            "taxpayer.age_category",
            f"age_category should be {expected}",
            "R-ICI-07",
        )
    return expected, dob


def _check_special(
    node: dict[str, Any],
    head: str,
    node_path: str,
    cfg: dict[str, Any],
    out: list[dict[str, str]],
) -> dict[str, Decimal]:
    path = _join(node_path, "special")
    items = node["special"]
    bucket_totals: dict[str, Decimal] = {}
    if not isinstance(items, list):
        _add(out, "WRONG_TYPE", path, "special must be a list", "R-ICI-08")
        return bucket_totals
    allowed = cfg["cg_buckets"] if head == "capital_gains" else cfg["os_buckets"]
    legacy = cfg["legacy_cg_buckets"] if head == "capital_gains" else cfg["legacy_os_buckets"]
    seen: set[str] = set()
    dup_rep = False
    for idx, item in enumerate(items):
        ip = f"{path}[{idx}]"
        if not _keys(item, ("bucket", "amount"), ip, "R-ICI-03", out):
            continue
        b = item.get("bucket")
        if not isinstance(b, str) or b not in allowed:
            _add(out, "BAD_BUCKET", _join(ip, "bucket"), f"bucket must be one of {allowed}", "R-ICI-08")
        elif b in seen:
            if not dup_rep:
                _add(out, "DUPLICATE_BUCKET", path, "duplicate bucket in special", "R-ICI-08")
                dup_rep = True
        else:
            seen.add(b)
        amt = _money(item["amount"], _join(ip, "amount"), out) if "amount" in item else None
        if isinstance(b, str) and amt is not None:
            bucket_totals[b] = bucket_totals.get(b, ZERO) + amt
            if b not in legacy and amt > ZERO:
                _add(
                    out,
                    "LEGACY_0_1_INCOMPATIBLE_BUCKET",
                    _join(ip, "bucket"),
                    f"bucket {b} requires ICI 0.1.1+ consumers",
                    "R-ICI11-15",
                    "WARNING",
                )
    return bucket_totals


def _check_heads(
    heads: Any,
    base: str,
    cfg: dict[str, Any],
    out: list[dict[str, str]],
) -> tuple[list[str], dict[str, Decimal]]:
    negatives: list[str] = []
    invariant_specials: dict[str, Decimal] = {}
    path = _join(base, "heads")
    if not _keys(heads, HEAD_KEYS, path, "R-ICI-03", out):
        return negatives, invariant_specials

    if "salary" in heads and _keys(heads["salary"], ("net",), _join(path, "salary"), "R-ICI-03", out):
        if "net" in heads["salary"]:
            _money(heads["salary"]["net"], _join(path, "salary.net"), out)

    if "house_property" in heads and _keys(
        heads["house_property"], ("net",), _join(path, "house_property"), "R-ICI-03", out
    ):
        if "net" in heads["house_property"]:
            amt = _money(
                heads["house_property"]["net"],
                _join(path, "house_property.net"),
                out,
                signed="heads.house_property.net" in cfg["signed_money_fields"],
            )
            if amt is not None and amt < ZERO:
                negatives.append(_join(path, "house_property.net"))

    if "business_profession" in heads:
        bp_path = _join(path, "business_profession")
        if _keys(heads["business_profession"], ("net", "speculative_net"), bp_path, "R-ICI-03", out, ("flags",)):
            bp = heads["business_profession"]
            for fld in ("net", "speculative_net"):
                if fld in bp:
                    fp = _join(bp_path, fld)
                    amt = _money(bp[fld], fp, out, signed=f"heads.business_profession.{fld}" in cfg["signed_money_fields"])
                    if amt is not None and amt < ZERO:
                        negatives.append(fp)
            if "flags" in bp:
                flags_val = bp["flags"]
                fl_path = _join(bp_path, "flags")
                if not isinstance(flags_val, list):
                    _add(out, "WRONG_TYPE", fl_path, "flags must be a list", "R-ICI11-16")
                else:
                    seen_flags: set[str] = set()
                    for idx, fl in enumerate(flags_val):
                        if not isinstance(fl, str) or fl not in cfg["business_flags"]:
                            _add(out, "BAD_ENUM", f"{fl_path}[{idx}]", f"invalid flag {fl!r}", "R-ICI11-16")
                        elif fl in seen_flags:
                            _add(out, "DUPLICATE_FLAG", f"{fl_path}[{idx}]", f"duplicate flag {fl!r}", "R-ICI11-16")
                        else:
                            seen_flags.add(fl)
                            if fl in cfg["blocking_business_flags"]:
                                _add(
                                    out,
                                    "SPECIFIED_BUSINESS_BLOCK_REQUIRED",
                                    f"{fl_path}[{idx}]",
                                    f"flag {fl} requires downstream SCOPE_BLOCK unless explicitly supported",
                                    "R-ICI11-16",
                                    "WARNING",
                                )

    if "capital_gains" in heads:
        cg_path = _join(path, "capital_gains")
        if _keys(heads["capital_gains"], ("normal_rate", "special"), cg_path, "R-ICI-03", out, ("loss_remaining",)):
            cg = heads["capital_gains"]
            if "normal_rate" in cg:
                _money(cg["normal_rate"], _join(cg_path, "normal_rate"), out)
            if "special" in cg:
                bt = _check_special(cg, "capital_gains", cg_path, cfg, out)
                for b in cfg["dual_invariant_special_buckets"]:
                    if b in bt:
                        invariant_specials[b] = bt[b]
            if "loss_remaining" in cg:
                _money_object(cg["loss_remaining"], ("STCL", "LTCL"), _join(cg_path, "loss_remaining"), "R-ICI11-14", out)

    if "other_sources" in heads:
        os_path = _join(path, "other_sources")
        if _keys(heads["other_sources"], ("normal_rate", "special"), os_path, "R-ICI-03", out):
            os_node = heads["other_sources"]
            if "normal_rate" in os_node:
                _money(os_node["normal_rate"], _join(os_path, "normal_rate"), out)
            if "special" in os_node:
                bt = _check_special(os_node, "other_sources", os_path, cfg, out)
                for b in cfg["dual_invariant_special_buckets"]:
                    if b in bt:
                        invariant_specials[b] = bt[b]

    return negatives, invariant_specials


def _check_set_off(
    set_off: Any,
    base: str,
    negatives: list[str],
    out: list[dict[str, str]],
) -> None:
    path = _join(base, "set_off")
    if not _keys(set_off, ("applied", "carry_forward_out"), path, "R-ICI-03", out):
        return
    applied_count = 0
    for name in ("applied", "carry_forward_out"):
        if name not in set_off:
            continue
        np = _join(path, name)
        if not isinstance(set_off[name], dict):
            _add(out, "WRONG_TYPE", np, "expected a JSON object", "R-ICI-09")
            continue
        for key in sorted(set_off[name]):
            kp = _join(np, key)
            if not RE_SETOFF_KEY.fullmatch(key):
                _add(out, "BAD_KEY_NAME", kp, "set-off keys must be UPPER_SNAKE", "R-ICI-09")
            _money(set_off[name][key], kp, out, rule="R-ICI-09")
        if name == "applied":
            applied_count = len(set_off[name])
    if negatives and applied_count > 0:
        _add(out, "SET_OFF_AMBIGUOUS", _join(path, "applied"), "negative head present despite applied set_off", "R-ICI-09")
    elif negatives:
        for neg_path in negatives:
            _add(out, "SET_OFF_PENDING", neg_path, "loss pending set-off", "R-ICI-09", "WARNING")


def _check_deductions(
    deductions: Any,
    base: str,
    regime: str,
    cfg: dict[str, Any],
    out: list[dict[str, str]],
) -> None:
    path = _join(base, "deductions")
    if not _keys(deductions, ("chapter_via_allowed", "by_section"), path, "R-ICI-03", out):
        return
    total = None
    if "chapter_via_allowed" in deductions:
        total = _money(deductions["chapter_via_allowed"], _join(path, "chapter_via_allowed"), out, rule="R-ICI-10")
    sec_ok = "by_section" in deductions
    sec_sum = ZERO
    if "by_section" in deductions:
        sp = _join(path, "by_section")
        if not isinstance(deductions["by_section"], dict):
            _add(out, "WRONG_TYPE", sp, "expected a JSON object", "R-ICI-10")
            sec_ok = False
        else:
            for key in sorted(deductions["by_section"]):
                kp = _join(sp, key)
                if not RE_SECTION_KEY.fullmatch(key):
                    _add(out, "BAD_KEY_NAME", kp, "section key must match 80*", "R-ICI-10")
                amt = _money(deductions["by_section"][key], kp, out, rule="R-ICI-10")
                if amt is None:
                    sec_ok = False
                    continue
                sec_sum += amt
                if regime == "NEW" and amt != ZERO and key not in cfg["new_regime_allowed_sections"]:
                    _add(
                        out,
                        "NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST",
                        kp,
                        "section outside allowed NEW regime list",
                        "R-ICI-10",
                        "WARNING",
                    )
    if total is not None and sec_ok:
        tp = _join(path, "chapter_via_allowed")
        if total > sec_sum:
            _add(out, "CHAPTER_VIA_EXCEEDS_SECTIONS", tp, "chapter_via_allowed exceeds sum of by_section", "R-ICI-10")
        elif total < sec_sum:
            _add(out, "CHAPTER_VIA_BELOW_SECTIONS", tp, "chapter_via_allowed below sum of by_section", "R-ICI-10", "WARNING")


def _check_block(
    block: dict[str, Any],
    base: str,
    regime: str,
    cfg: dict[str, Any],
    out: list[dict[str, str]],
) -> dict[str, Decimal]:
    negatives: list[str] = []
    invariant_specials: dict[str, Decimal] = {}
    if "heads" in block:
        negatives, invariant_specials = _check_heads(block["heads"], base, cfg, out)
    if "set_off" in block:
        _check_set_off(block["set_off"], base, negatives, out)
    if "deductions" in block:
        _check_deductions(block["deductions"], base, regime, cfg, out)
    if "exempt_income_for_rate" in block:
        _money_object(block["exempt_income_for_rate"], ("agricultural",), _join(base, "exempt_income_for_rate"), "R-ICI-11", out)
    return invariant_specials


def _check_filing_context(
    fc: Any,
    dob: date | None,
    cfg: dict[str, Any],
    out: list[dict[str, str]],
) -> None:
    if not _keys(fc, ("return_section", "filing_timeliness", "filed_on", "regime_option"), "filing_context", "R-ICI11-13", out):
        return
    sec = fc.get("return_section")
    tim = fc.get("filing_timeliness")
    if "return_section" in fc and sec not in cfg["return_sections"]:
        _add(out, "BAD_ENUM", "filing_context.return_section", "invalid return_section", "R-ICI11-13")
    if "filing_timeliness" in fc and tim not in cfg["timeliness_values"]:
        _add(out, "BAD_ENUM", "filing_context.filing_timeliness", "invalid filing_timeliness", "R-ICI11-13")
    if sec == "139(4)" and tim is not None and tim != "BELATED":
        _add(out, "TIMELINESS_SECTION_MISMATCH", "filing_context.filing_timeliness", "section 139(4) requires BELATED", "R-ICI11-13")
    if sec == "139(1)" and tim is not None and tim != "ON_TIME":
        _add(out, "TIMELINESS_SECTION_MISMATCH", "filing_context.filing_timeliness", "section 139(1) requires ON_TIME", "R-ICI11-13")
    if sec == "139(5)" and tim is not None and tim != "REVISED":
        _add(out, "TIMELINESS_SECTION_MISMATCH", "filing_context.filing_timeliness", "section 139(5) requires REVISED", "R-ICI11-13")

    filed_on = fc.get("filed_on")
    if "filed_on" in fc and filed_on is not None:
        fd = _parse_iso_date(filed_on)
        if fd is None:
            _add(out, "BAD_DATE", "filing_context.filed_on", "filed_on must be YYYY-MM-DD or null", "R-ICI11-13")
        elif dob is not None and fd < dob:
            _add(out, "FILED_BEFORE_DOB", "filing_context.filed_on", "filed_on cannot precede dob", "R-ICI11-13")

    if "regime_option" in fc:
        ro = fc["regime_option"]
        if _keys(ro, ("OLD", "basis"), "filing_context.regime_option", "R-ICI11-13", out):
            old_avail = ro.get("OLD")
            if "OLD" in ro and old_avail not in cfg["regime_availability_values"]:
                _add(out, "BAD_ENUM", "filing_context.regime_option.OLD", "invalid OLD availability", "R-ICI11-13")
            if tim == "BELATED" and old_avail == "AVAILABLE":
                _add(
                    out,
                    "BELATED_OLD_REGIME_UNAVAILABLE",
                    "filing_context.regime_option.OLD",
                    "OLD regime cannot be marked AVAILABLE on a BELATED return",
                    "R-ICI11-13",
                )
            if "basis" in ro:
                basis = ro["basis"]
                if not isinstance(basis, list) or len(basis) > cfg["max_basis_items"]:
                    _add(out, "WRONG_TYPE", "filing_context.regime_option.basis", "basis must be bounded array", "R-ICI11-13")
                else:
                    for idx, item in enumerate(basis):
                        if not isinstance(item, str) or not item or len(item) > cfg["max_text_len"]:
                            _add(out, "WRONG_TYPE", f"filing_context.regime_option.basis[{idx}]", "invalid basis string", "R-ICI11-13")


def _check_provenance(doc: dict[str, Any], cfg: dict[str, Any], out: list[dict[str, str]]) -> None:
    for opt_id in ("document_id", "parent_document_id"):
        if opt_id in doc:
            val = doc[opt_id]
            if opt_id == "parent_document_id" and val is None:
                continue
            if not isinstance(val, str) or not val or len(val) > cfg["max_id_len"] or not RE_DOC_ID.fullmatch(val):
                _add(out, "BAD_KEY_NAME", opt_id, f"invalid {opt_id}", "R-ICI11-17")
    if "provenance" in doc:
        prov = doc["provenance"]
        if not isinstance(prov, dict):
            _add(out, "WRONG_TYPE", "provenance", "provenance must be object", "R-ICI11-17")
            return
        if len(prov) > cfg["max_provenance_entries"]:
            _add(out, "ARRAY_BOUNDS", "provenance", "too many provenance entries", "R-ICI11-17")
        for fpath in sorted(prov):
            entry_p = f"provenance.{fpath}"
            if not RE_FIELD_PATH.fullmatch(fpath) or len(fpath) > cfg["max_path_len"]:
                _add(out, "BAD_KEY_NAME", entry_p, "invalid field path", "R-ICI11-17")
            entry = prov[fpath]
            if _keys(entry, ("pack_id", "pack_version", "workings_ref"), entry_p, "R-ICI11-17", out):
                for ek in ("pack_id", "pack_version", "workings_ref"):
                    if ek in entry and (not isinstance(entry[ek], str) or not entry[ek] or len(entry[ek]) > cfg["max_id_len"]):
                        _add(out, "WRONG_TYPE", _join(entry_p, ek), f"invalid {ek}", "R-ICI11-17")


def _analyse(doc: Any, cfg: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    out: list[dict[str, str]] = []
    derived: dict[str, Any] = {"document_kind": None, "period_end": None, "expected_age_category": None}
    if not isinstance(doc, dict):
        _add(out, "NOT_AN_OBJECT", "$", "ICI document must be a JSON object", "R-ICI-03")
        return out, derived

    try:
        _check_depth_and_types(doc, "$", 1, cfg["max_json_depth"])
    except InputError as exc:
        _add(out, exc.code, exc.path, exc.message, "R-ICI-03")
        return out, derived

    has_single = "regime" in doc
    has_dual = "by_regime" in doc
    if has_single and has_dual:
        _add(out, "REGIME_CONFLICT", "regime", "give either regime or by_regime, not both", "R-ICI-02")
        kind, required, opt = "SINGLE", SINGLE_REQUIRED, TOP_OPTIONAL + ("by_regime",)
    elif has_single:
        kind, required, opt = "SINGLE", SINGLE_REQUIRED, TOP_OPTIONAL
    elif has_dual:
        kind, required, opt = "DUAL", DUAL_REQUIRED, TOP_OPTIONAL
    else:
        _add(out, "MISSING_KEY", "regime", "neither regime nor by_regime present", "R-ICI-02")
        kind, required, opt = None, tuple(k for k in SINGLE_REQUIRED if k != "regime"), TOP_OPTIONAL
    derived["document_kind"] = kind
    _keys(doc, required, "", "R-ICI-03", out, opt)

    if "ici_version" in doc and doc["ici_version"] != cfg["ici_version"]:
        _add(out, "BAD_VERSION", "ici_version", f"expected ici_version {cfg['ici_version']!r}", "R-ICI-01")

    period_end = _check_period(doc["period"], cfg, out) if "period" in doc else None
    derived["period_end"] = period_end.isoformat() if period_end is not None else None

    dob: date | None = None
    if "taxpayer" in doc:
        exp_age, dob = _check_taxpayer(doc["taxpayer"], period_end, cfg, out)
        derived["expected_age_category"] = exp_age

    if kind == "SINGLE":
        if "regime" in doc and doc["regime"] not in cfg["regimes"]:
            _add(out, "BAD_ENUM", "regime", f"regime must be one of {cfg['regimes']}", "R-ICI-02")
        _check_block(doc, "", doc.get("regime", ""), cfg, out)
    elif kind == "DUAL":
        by_reg = doc["by_regime"]
        if _keys(by_reg, tuple(cfg["regimes"]), "by_regime", "R-ICI-12", out):
            sp_maps: dict[str, dict[str, Decimal]] = {}
            for reg in cfg["regimes"]:
                if reg in by_reg:
                    base = _join("by_regime", reg)
                    if _keys(by_reg[reg], BLOCK_KEYS, base, "R-ICI-12", out):
                        sp_maps[reg] = _check_block(by_reg[reg], base, reg, cfg, out)
            if "NEW" in sp_maps and "OLD" in sp_maps:
                for b in cfg["dual_invariant_special_buckets"]:
                    v_new = sp_maps["NEW"].get(b, ZERO)
                    v_old = sp_maps["OLD"].get(b, ZERO)
                    if v_new != v_old:
                        _add(
                            out,
                            "DUAL_INVARIANT_DRIFT",
                            f"by_regime.OLD.heads",
                            f"regime-invariant special bucket {b} differs between NEW ({v_new:.2f}) and OLD ({v_old:.2f})",
                            "R-ICI11-18",
                            "WARNING",
                        )

    if "credits" in doc:
        _money_object(doc["credits"], CREDIT_KEYS, "credits", "R-ICI-11", out)
    if "filing_context" in doc:
        _check_filing_context(doc["filing_context"], dob, cfg, out)
    _check_provenance(doc, cfg, out)

    out.sort(key=lambda f: (f["field"], f["code"], f["severity"], f["message"]))
    return out, derived


def validate(doc: Any, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Validate an ICI 0.1.1 object and return (ok, findings, derived)."""
    cfg = PARAMS if params is None else params
    findings, derived = _analyse(doc, cfg)
    has_errors = any(f["severity"] == "ERROR" for f in findings)
    return (not has_errors), findings, derived


def validate_json(raw: str | bytes, params: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Parse strict JSON and validate against ICI 0.1.1."""
    cfg = PARAMS if params is None else params
    try:
        parsed = parse_strict_json(raw, cfg)
    except InputError as exc:
        return False, [{"code": exc.code, "severity": "ERROR", "field": exc.path, "rule_id": "R-ICI-03", "message": exc.message}], {}
    return validate(parsed, cfg)


def upgrade_from_0_1(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Losslessly upgrade a valid ICI 0.1 document to ICI 0.1.1."""
    cfg = PARAMS if params is None else params
    if not isinstance(doc, dict):
        raise InputError("NOT_AN_OBJECT", "$", "Document must be an object")
    if doc.get("ici_version") != cfg["legacy_ici_version"]:
        raise InputError("BAD_VERSION", "ici_version", f"Expected legacy version {cfg['legacy_ici_version']!r}")
    upgraded = copy.deepcopy(doc)
    upgraded["ici_version"] = cfg["ici_version"]
    ok, findings, _ = validate(upgraded, cfg)
    if not ok:
        first = next(f for f in findings if f["severity"] == "ERROR")
        raise InputError(first["code"], first["field"], first["message"])
    return upgraded


def _strip_block_for_0_1(block: dict[str, Any], path: str, cfg: dict[str, Any]) -> None:
    heads = block["heads"]
    bp = heads["business_profession"]
    if "flags" in bp:
        flags = bp.pop("flags")
        if flags:
            raise LossyDowngradeError(
                "LOSSY_DOWNGRADE",
                _join(path, "heads.business_profession.flags"),
                f"Cannot downgrade non-empty business_profession.flags {flags!r} to ICI 0.1",
            )
    cg = heads["capital_gains"]
    if "loss_remaining" in cg:
        lr = cg.pop("loss_remaining")
        if Decimal(lr["STCL"]) > ZERO or Decimal(lr["LTCL"]) > ZERO:
            raise LossyDowngradeError(
                "LOSSY_DOWNGRADE",
                _join(path, "heads.capital_gains.loss_remaining"),
                "Cannot downgrade non-zero capital_gains.loss_remaining to ICI 0.1",
            )
    for head_name, legacy_key in (("capital_gains", "legacy_cg_buckets"), ("other_sources", "legacy_os_buckets")):
        legacy = cfg[legacy_key]
        kept = []
        for item in heads[head_name]["special"]:
            if item["bucket"] not in legacy:
                if Decimal(item["amount"]) > ZERO:
                    raise LossyDowngradeError(
                        "LOSSY_DOWNGRADE",
                        _join(path, f"heads.{head_name}.special"),
                        f"Cannot downgrade non-zero 0.1.1 bucket {item['bucket']} to ICI 0.1",
                    )
            else:
                kept.append(item)
        heads[head_name]["special"] = kept


def downgrade_to_0_1(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Downgrade ICI 0.1.1 to 0.1 if lossless, else raise LossyDowngradeError."""
    cfg = PARAMS if params is None else params
    ok, findings, derived = validate(doc, cfg)
    if not ok:
        first = next(f for f in findings if f["severity"] == "ERROR")
        raise InputError(first["code"], first["field"], first["message"])
    out = copy.deepcopy(doc)
    for meta in TOP_OPTIONAL:
        out.pop(meta, None)
    if derived["document_kind"] == "SINGLE":
        _strip_block_for_0_1(out, "", cfg)
    else:
        for reg in cfg["regimes"]:
            _strip_block_for_0_1(out["by_regime"][reg], f"by_regime.{reg}", cfg)
    out["ici_version"] = cfg["legacy_ici_version"]
    return out


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return standard 7-key envelope matching ICI_0_1 conventions + CLAIMS lock."""
    cfg = PARAMS if params is None else params
    ok, findings, derived = validate(doc, cfg)
    errors = [f for f in findings if f["severity"] == "ERROR"]
    warnings = [f for f in findings if f["severity"] == "WARNING"]
    claims = {k: False for k in CLAIMS_KEYS}
    return {
        "pack_id": cfg["contract_id"],
        "pack_version": cfg["contract_version"],
        "status": "CALCULATED_UNAPPROVED" if ok else "INPUT_REJECTED",
        "results": {
            "valid": ok,
            "document_kind": derived.get("document_kind"),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": errors,
            "derived": {
                "period_end": derived.get("period_end"),
                "expected_age_category": derived.get("expected_age_category"),
            },
            "claims": claims,
        },
        "workings": [
            {"step": "V-01", "rule_id": "R-ICI-01", "text": "Checked ICI 0.1.1 schema and semantics", "values": {"valid": str(ok)}}
        ],
        "warnings": [{"code": f["code"], "text": f"{f['field']}: {f['message']}"} for f in warnings],
        "scope_blocked": None if ok else [],
    }


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Alias for compute()."""
    return compute(doc, params=params)


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON and run ICI 0.1.1 validation envelope."""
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
                "errors": [{"code": exc.code, "severity": "ERROR", "field": exc.path, "rule_id": "R-ICI-03", "message": exc.message}],
                "claims": claims,
            },
            "workings": [{"step": "V-PARSE", "error_code": exc.code}],
            "warnings": [],
            "scope_blocked": [],
        }
    return compute(parsed, cfg)
