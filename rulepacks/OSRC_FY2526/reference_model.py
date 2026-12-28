"""OSRC_FY2526: Extended Other Sources pack (pure stdlib, Decimal only).

Covers s.115BB casual winnings, s.115BBJ online games net winnings,
s.57(iia) family pension deduction, s.56(2)(x) non-relative monetary gifts,
and s.56(2)(viii)/57(iv) enhanced compensation interest.
Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any

PACK_ID = "OSRC_FY2526"
PACK_VERSION = "0.1.0"
PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")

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

ALLOWED_KEYS = frozenset({
    "period",
    "act",
    "regime",
    "winnings_115bb",
    "online_games_net_115bbj",
    "family_pension_gross",
    "non_relative_gifts_cash",
    "gifts_exempt_marriage_or_will",
    "enhanced_compensation_interest",
    "deemed_dividend_2_22_e",
    "has_immovable_property_gift",
})


class OsrcError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def load_params(path: Path = PARAMS_PATH) -> dict[str, Any]:
    def _rej(tok: str) -> Any:
        raise OsrcError("FLOAT_REJECTED", f"Float token {tok!r}")

    return json.loads(path.read_text(encoding="utf-8"), parse_float=_rej)


def _q(val: Decimal) -> Decimal:
    return val.quantize(CENT, rounding=ROUND_HALF_UP)


def _fmt(val: Decimal) -> str:
    return f"{_q(val):.2f}"


def _p(params: dict[str, Any], pid: str) -> Any:
    return params["parameters"][pid]["value"]


def _blocked(code: str, message: str) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "results": None,
        "errors": [{"code": code, "message": message}],
        "warnings": [],
        "claims": dict(CLAIMS_FALSE),
    }


def _money(doc: dict[str, Any], key: str) -> Decimal:
    if key not in doc or doc[key] is None:
        return ZERO
    raw = doc[key]
    if not isinstance(raw, str) or not RE_MONEY.match(raw):
        raise OsrcError("INVALID_MONEY", f"{key} must be non-negative 2dp decimal string")
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise OsrcError("INVALID_MONEY", f"{key} invalid decimal") from exc


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return _blocked("INVALID_INPUT", "Input must be a JSON object.")
    unknown = sorted(set(doc.keys()) - ALLOWED_KEYS)
    if unknown:
        return _blocked("UNKNOWN_FIELD", f"Unknown keys rejected: {unknown}")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blocked("UNSUPPORTED_PERIOD", "Only FY2025-26 / ITA_1961 supported.")

    immov = doc.get("has_immovable_property_gift", False)
    if not isinstance(immov, bool):
        return _blocked("INVALID_BOOL", "has_immovable_property_gift must be boolean.")
    if immov:
        return _blocked("IMMOVABLE_GIFT_NOT_MODELLED", "s.56(2)(x)(b) immovable property gift valuation requires stamp-duty review.")

    exempt_gift = doc.get("gifts_exempt_marriage_or_will", False)
    if not isinstance(exempt_gift, bool):
        return _blocked("INVALID_BOOL", "gifts_exempt_marriage_or_will must be boolean.")

    regime = str(doc.get("regime") or "NEW").upper()
    if regime not in ("NEW", "OLD"):
        return _blocked("INVALID_REGIME", "regime must be NEW or OLD.")

    try:
        w115bb = _money(doc, "winnings_115bb")
        w115bbj = _money(doc, "online_games_net_115bbj")
        fam_pen = _money(doc, "family_pension_gross")
        gifts = _money(doc, "non_relative_gifts_cash")
        enh_int = _money(doc, "enhanced_compensation_interest")
        deemed_div = _money(doc, "deemed_dividend_2_22_e")
    except OsrcError as exc:
        return _blocked(exc.code, exc.message)

    pdoc = load_params() if params is None else params
    rate_bb = Decimal(str(_p(pdoc, "L_115BB_RATE")))
    rate_bbj = Decimal(str(_p(pdoc, "L_115BBJ_RATE")))
    fp_cap = Decimal(str(_p(pdoc, "L_FAMILY_PENSION_CAP" if regime == "NEW" else "L_FAMILY_PENSION_CAP_OLD")))
    fp_den = Decimal(str(_p(pdoc, "L_FAMILY_PENSION_FRAC_DEN")))
    gift_thr = Decimal(str(_p(pdoc, "L_GIFT_EXEMPT_THRESHOLD")))
    enh_rate = Decimal(str(_p(pdoc, "L_ENH_COMP_DED_RATE")))

    # s.57(iia): min(1/3 * gross, cap)
    fp_ded = _q(min(fam_pen / fp_den, fp_cap)) if fam_pen > ZERO else ZERO
    fp_net = max(ZERO, fam_pen - fp_ded)

    # s.56(2)(x)(a): cliff threshold — ENTIRE amount taxable if strictly > Rs 50,000
    gift_taxable = ZERO if exempt_gift or gifts <= gift_thr else gifts

    # s.56(2)(viii) r/w s.57(iv): 50% flat deduction
    enh_ded = _q(enh_int * enh_rate)
    enh_net = max(ZERO, enh_int - enh_ded)

    normal_total = fp_net + gift_taxable + enh_net + deemed_div
    special = []
    if w115bb > ZERO:
        special.append({"bucket": "WINNINGS_115BB", "amount": _fmt(w115bb), "tax": _fmt(w115bb * rate_bb)})
    if w115bbj > ZERO:
        special.append({"bucket": "ONLINE_GAMES_115BBJ", "amount": _fmt(w115bbj), "tax": _fmt(w115bbj * rate_bbj)})

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "regime": regime,
            "normal_rate_total": _fmt(normal_total),
            "family_pension_deduction": _fmt(fp_ded),
            "family_pension_net": _fmt(fp_net),
            "gift_taxable": _fmt(gift_taxable),
            "enhanced_comp_deduction": _fmt(enh_ded),
            "enhanced_comp_net": _fmt(enh_net),
            "deemed_dividend": _fmt(deemed_div),
            "special": special,
            "special_tax_total": _fmt(sum((Decimal(x["tax"]) for x in special), ZERO)),
        },
        "errors": [],
        "warnings": [],
        "claims": dict(CLAIMS_FALSE),
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)


def from_return_input(return_input: dict[str, Any], osrc_ext: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(return_input, dict):
        return _blocked("INVALID_INPUT", "return_input must be an object.")
    out = dict(osrc_ext or {})
    out.setdefault("period", "FY2025-26")
    out.setdefault("act", "ITA_1961")
    out.setdefault("regime", "NEW" if str(return_input.get("regime") or "NEW").upper() == "BOTH" else str(return_input.get("regime") or "NEW").upper())
    return compute(out)


def to_ici_part(result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise OsrcError("RESULT_NOT_CALCULATED", "Cannot emit ICI fragment from non-calculated OSRC result.")
    r = result["results"]
    return {
        "heads": {
            "other_sources": {
                "normal_rate": r["normal_rate_total"],
                "special": [{"bucket": x["bucket"], "amount": x["amount"]} for x in r["special"]],
            }
        }
    }
