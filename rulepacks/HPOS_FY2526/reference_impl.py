"""HPOS_FY2526 reference implementation (DEV-01, M1) - DRAFT_UNAPPROVED.

compute(case) returns the STANDARDS section 4 envelope for one resident individual,
FY 2025-26, Income-tax Act 1961: house property (R-HPOS-01 .. R-HPOS-13) and other
sources (R-HPOS-14 .. R-HPOS-19). Pure and deterministic. Standard library only.
Every legal number is read from rules.json (parameters); none is written in this file.
Status: unapproved draft; no CA review, no official-utility comparison, not for filing.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, getcontext
from fractions import Fraction
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Tuple

getcontext().prec = 28

PACK_ID = "HPOS_FY2526"
PACK_VERSION = "0.1.0"
CENT = Decimal("0.01")
ZERO = Decimal("0.00")
HUNDRED = Decimal(100)

_MONEY = re.compile(r"^\d+\.\d{2}$")
_PCT = re.compile(r"^\d+(\.\d+)?$")
_FY = re.compile(r"^(\d{4})-(\d{2})$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TOP_REQ = ("period", "regime", "as_of", "house_properties", "other_sources")
_PROP_REQ = ("property_id", "type", "ownership_share_percent", "rent_received_or_receivable", "municipal_value",
             "fair_rent", "standard_rent", "vacancy_months", "municipal_taxes_paid", "unrealised_rent",
             "arrears_received", "interest_paid_current_year", "pre_construction_interest_total",
             "construction_year_end")
_PROP_OPT = ("loan_purpose", "capital_borrowed_fy", "lender_certificate_available",
             "unrealised_rent_conditions_met", "municipal_taxes_due_unpaid")
_OS_REQ = ("interest_savings", "interest_deposits", "interest_refund", "dividends", "family_pension",
           "gifts_non_relative_total", "winnings")
_OS_OPT = ("dividend_interest_expense", "has_unmodelled_receipts")


class PackInputError(ValueError):
    """Malformed input: wrong type, bad format, unknown key, inconsistent fields."""

    def __init__(self, code: str, field: str, message: str = "") -> None:
        super().__init__("%s at %s: %s" % (code, field, message))
        self.code = code
        self.field = field


class _ScopeBlock(Exception):
    """Internal: input is outside the declared scope (becomes status SCOPE_BLOCKED)."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(code)
        self.code = code
        self.reason = reason


def load_params(rules_path: Optional[str] = None) -> Dict[str, Any]:
    """Flatten the parameters of every rule in rules.json into name -> value."""
    path = rules_path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules.json")
    with open(path, "r", encoding="utf-8") as fh:
        rules = json.load(fh, parse_float=Decimal)
    out: Dict[str, Any] = {}
    for rule in rules:
        for name, spec in rule["parameters"].items():
            if name in out:
                raise ValueError("duplicate parameter " + name)
            out[name] = spec["value"]
    return out


_DEFAULT_PARAMS: Mapping[str, Any] = MappingProxyType(load_params())  # read-only


def _q(x: Decimal) -> Decimal:
    """Round to the paisa, half up (STANDARDS section 2; R-HPOS-06, R-HPOS-09, R-HPOS-10, R-HPOS-11, R-HPOS-15, R-HPOS-16)."""
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def _s(x: Decimal) -> str:
    """Money as a string with two decimals; never a negative zero."""
    q = _q(x)
    if q == 0:
        q = ZERO
    return format(q, "f")


def _join(prefix: str, key: str) -> str:
    return key if not prefix else prefix + "." + key


def _keys(obj: Any, field: str, required: Tuple[str, ...], optional: Tuple[str, ...]) -> None:
    if not isinstance(obj, dict):
        raise PackInputError("NOT_AN_OBJECT", field, "object expected")
    for k in required:
        if k not in obj:
            raise PackInputError("MISSING_FIELD", _join(field, k), "required")
    for k in obj:
        if k not in required and k not in optional:
            raise PackInputError("UNKNOWN_KEY", _join(field, k), "not part of this pack's input")


def _money(v: Any, field: str) -> Decimal:
    if not isinstance(v, str) or not _MONEY.match(v):
        raise PackInputError("INVALID_MONEY", field, "string with two decimals, not negative")
    return Decimal(v)


def _pct(v: Any, field: str) -> Decimal:
    if not isinstance(v, str) or not _PCT.match(v):
        raise PackInputError("INVALID_PERCENT", field, "percent as text")
    d = Decimal(v)
    if d <= 0 or d > 100:
        raise PackInputError("INVALID_PERCENT", field, "above 0 and at most 100")
    return d


def _fy(v: Any, field: str) -> int:
    m = _FY.match(v) if isinstance(v, str) else None
    if m is None or int(m.group(2)) != (int(m.group(1)) + 1) % 100:
        raise PackInputError("INVALID_FY", field, "financial year like 2025-26")
    return int(m.group(1))


def _bool(v: Any, field: str) -> bool:
    if not isinstance(v, bool):
        raise PackInputError("INVALID_BOOL", field, "true or false")
    return v


def _enum(v: Any, field: str, allowed: Tuple[str, ...]) -> str:
    if not isinstance(v, str) or v not in allowed:
        raise PackInputError("INVALID_ENUM", field, "one of " + ", ".join(allowed))
    return v


def _date(v: Any, field: str) -> None:
    if not isinstance(v, str) or not _DATE.match(v):
        raise PackInputError("INVALID_DATE", field, "YYYY-MM-DD")
    try:
        date.fromisoformat(v)
    except ValueError:
        raise PackInputError("INVALID_DATE", field, "not a calendar date")


def _parse_property(p: Any, idx: int) -> Dict[str, Any]:
    f = "house_properties[%d]" % idx
    _keys(p, f, _PROP_REQ, _PROP_OPT)
    pid = p["property_id"]
    if not isinstance(pid, str) or not pid:
        raise PackInputError("INVALID_TYPE", f + ".property_id", "non-empty text")
    vac = p["vacancy_months"]
    if isinstance(vac, bool) or not isinstance(vac, int) or vac < 0 or vac > 12:
        raise PackInputError("INVALID_INT", f + ".vacancy_months", "whole number 0 to 12")
    cy = p["construction_year_end"]
    bfy = p.get("capital_borrowed_fy")
    out: Dict[str, Any] = {
        "f": f, "id": pid, "type": _enum(p["type"], f + ".type", ("SELF_OCCUPIED", "LET_OUT", "DEEMED_LET_OUT")),
        "share_text": p["ownership_share_percent"], "share": _pct(p["ownership_share_percent"], f + ".ownership_share_percent"),
        "rent": _money(p["rent_received_or_receivable"], f + ".rent_received_or_receivable"),
        "mv": _money(p["municipal_value"], f + ".municipal_value"), "fr": _money(p["fair_rent"], f + ".fair_rent"),
        "sr": _money(p["standard_rent"], f + ".standard_rent"), "vac": vac,
        "taxes": _money(p["municipal_taxes_paid"], f + ".municipal_taxes_paid"),
        "unreal": _money(p["unrealised_rent"], f + ".unrealised_rent"),
        "arrears": _money(p["arrears_received"], f + ".arrears_received"),
        "interest": _money(p["interest_paid_current_year"], f + ".interest_paid_current_year"),
        "precon": _money(p["pre_construction_interest_total"], f + ".pre_construction_interest_total"),
        "cy": None if cy is None else _fy(cy, f + ".construction_year_end"),
        "loan": _enum(p.get("loan_purpose", "NONE"), f + ".loan_purpose",
                      ("NONE", "ACQUISITION_OR_CONSTRUCTION", "REPAIR_RENEWAL_RECONSTRUCTION", "MIXED")),
        "bfy": None if bfy is None else _fy(bfy, f + ".capital_borrowed_fy"),
        "cert": _bool(p.get("lender_certificate_available", False), f + ".lender_certificate_available"),
        "due": _money(p.get("municipal_taxes_due_unpaid", "0.00"), f + ".municipal_taxes_due_unpaid"),
    }
    urc = p.get("unrealised_rent_conditions_met")
    if urc is not None:
        _bool(urc, f + ".unrealised_rent_conditions_met")
    if out["unreal"] > ZERO and urc is None:
        raise PackInputError("MISSING_FIELD", f + ".unrealised_rent_conditions_met", "required when unrealised_rent is above 0.00")
    out["urc"] = bool(urc)
    if out["unreal"] > out["rent"]:
        raise PackInputError("INCONSISTENT_INPUT", f + ".unrealised_rent", "above the rent receivable")
    if out["type"] in ("SELF_OCCUPIED", "DEEMED_LET_OUT") and out["rent"] > ZERO:
        raise PackInputError("INCONSISTENT_INPUT", f + ".rent_received_or_receivable", "a house with rent is LET_OUT")
    if out["type"] == "DEEMED_LET_OUT" and vac != 0:
        raise PackInputError("INCONSISTENT_INPUT", f + ".vacancy_months", "not used for DEEMED_LET_OUT")
    return out


def _parse_other(o: Any) -> Dict[str, Any]:
    _keys(o, "other_sources", _OS_REQ, _OS_OPT)
    unm = o.get("has_unmodelled_receipts", False)
    return {
        "savings": _money(o["interest_savings"], "other_sources.interest_savings"),
        "deposits": _money(o["interest_deposits"], "other_sources.interest_deposits"),
        "refund": _money(o["interest_refund"], "other_sources.interest_refund"),
        "dividends": _money(o["dividends"], "other_sources.dividends"),
        "fp": _money(o["family_pension"], "other_sources.family_pension"),
        "gifts": _money(o["gifts_non_relative_total"], "other_sources.gifts_non_relative_total"),
        "winnings": _money(o["winnings"], "other_sources.winnings"),
        "div_int": _money(o.get("dividend_interest_expense", "0.00"), "other_sources.dividend_interest_expense"),
        "unmodelled": _bool(unm, "other_sources.has_unmodelled_receipts"),
    }


def _w(W: List[dict], step: str, rule_id: str, text: str, **values: str) -> None:
    W.append({"step": step, "rule_id": rule_id, "text": text, "values": values})


def _enhanced_cap_applies(p: Dict[str, Any], P: Mapping[str, Any]) -> bool:
    """R-HPOS-08 step 3: conditions for the higher cap on a self-occupied house."""
    if p["loan"] != "ACQUISITION_OR_CONSTRUCTION":
        return False
    if p["bfy"] is None:
        raise PackInputError("CAPITAL_BORROWED_FY_REQUIRED", p["f"] + ".capital_borrowed_fy", "needed for an acquisition loan")
    if p["cy"] is None:
        raise PackInputError("CONSTRUCTION_YEAR_REQUIRED", p["f"] + ".construction_year_end", "needed for an acquisition loan")
    if p["bfy"] < int(P["sop_enhanced_first_fy_start"]):
        return False
    if p["cy"] + 1 > p["bfy"] + 1 + int(P["sop_enhanced_completion_years"]):
        return False
    return p["cert"]


def _property(p: Dict[str, Any], n: int, regime: str, P: Mapping[str, Any], fy_start: int,
              W: List[dict], X: List[dict]) -> Tuple[dict, Decimal]:
    """Income of one house: R-HPOS-02/03 (type), R-HPOS-04/05/06 (value, taxes, 30%), R-HPOS-07/08/09 (interest),
    R-HPOS-10 (share), R-HPOS-11 (arrears). Returns the result row and the income as a Decimal."""
    typ = p["type"]
    tag = "P%d" % n
    taxes_ded = ZERO
    if typ == "SELF_OCCUPIED":
        if p["loan"] == "MIXED":
            raise _ScopeBlock("MIXED_LOAN_PURPOSE", "%s: repair and acquisition loans together are not computed" % p["id"])
        gav = nav = sd = ZERO
        _w(W, tag + "-01", "R-HPOS-02", "Self-occupied house: annual value nil", gross_annual_value=_s(gav))
    else:
        er_base = max(p["mv"], p["fr"])
        er = min(er_base, p["sr"]) if p["sr"] > ZERO else er_base
        r = p["rent"] - p["unreal"] if (p["unreal"] > ZERO and p["urc"]) else p["rent"]
        if p["unreal"] > ZERO and not p["urc"]:
            X.append({"code": "UNREALISED_RENT_CONDITIONS_NOT_MET", "text": "%s: unrealised rent stays in actual rent" % p["id"]})
        if typ == "DEEMED_LET_OUT":
            gav_full = er
        elif p["vac"] > 0 and r < er:
            gav_full = r
        else:
            gav_full = max(er, r)
        gav = _q(gav_full * p["share"] / HUNDRED)
        _w(W, tag + "-01", "R-HPOS-04", "Gross annual value (expected rent, actual rent, vacancy), scaled by share",
           expected_rent=_s(er), actual_rent_used=_s(r), gav_whole_house=_s(gav_full), share_percent=p["share_text"], gav_share=_s(gav))
        taxes_ded = p["taxes"]
        if taxes_ded > gav:
            raise _ScopeBlock("MUNICIPAL_TAX_EXCEEDS_VALUE", "%s: municipal taxes paid exceed the annual value" % p["id"])
        nav = gav - taxes_ded
        sd = _q(nav * Decimal(P["std_deduction_percent"]) / HUNDRED)
        _w(W, tag + "-02", "R-HPOS-05", "Net annual value after municipal taxes actually paid", taxes_deducted=_s(taxes_ded), net_annual_value=_s(nav))
        _w(W, tag + "-03", "R-HPOS-06", "Standard deduction", standard_deduction=_s(sd))
    inst = ZERO
    if p["precon"] > ZERO:
        if p["cy"] is None:
            raise PackInputError("CONSTRUCTION_YEAR_REQUIRED", p["f"] + ".construction_year_end", "needed with pre-construction interest")
        k = fy_start - p["cy"] + 1
        cnt = int(P["preconstruction_instalments"])
        if k < 1:
            raise PackInputError("CONSTRUCTION_AFTER_PERIOD", p["f"] + ".construction_year_end", "after the income year")
        if k <= cnt:
            inst = _q(p["precon"] / cnt)
        else:
            X.append({"code": "PRECONSTRUCTION_INSTALMENTS_EXHAUSTED", "text": "%s: all instalments already used" % p["id"]})
        _w(W, tag + "-04", "R-HPOS-09", "Pre-construction interest instalment", instalment_number=str(k), instalment=_s(inst))
    claim = p["interest"] + inst
    if typ == "SELF_OCCUPIED":
        if regime == "NEW":  # R-HPOS-08 step 2
            allowed = ZERO
            if claim > ZERO:
                X.append({"code": "INTEREST_DISALLOWED_NEW_REGIME", "text": "%s: no interest deduction on a self-occupied house" % p["id"]})
        elif claim > ZERO:
            if p["loan"] == "NONE":
                raise PackInputError("LOAN_PURPOSE_REQUIRED", p["f"] + ".loan_purpose", "interest claimed without a loan purpose")
            cap = Decimal(P["sop_interest_cap_enhanced"]) if _enhanced_cap_applies(p, P) else Decimal(P["sop_interest_cap_basic"])
            allowed = min(claim, cap)
            if claim > cap:
                X.append({"code": "SOP_INTEREST_CAPPED", "text": "%s: interest limited to the cap" % p["id"]})
            _w(W, tag + "-05", "R-HPOS-08", "Self-occupied interest limited to cap", claim=_s(claim), cap=_s(cap), allowed=_s(allowed))
        else:
            allowed = ZERO
    else:
        allowed = claim
        _w(W, tag + "-05", "R-HPOS-07", "Interest on borrowed capital, no cap", interest_deduction=_s(allowed))
    arr_tax = ZERO
    if p["arrears"] > ZERO:
        arr_tax = p["arrears"] - _q(p["arrears"] * Decimal(P["arrears_deduction_percent"]) / HUNDRED)
        _w(W, tag + "-06", "R-HPOS-11", "Arrears or unrealised rent received, after 30% deduction", received=_s(p["arrears"]), taxable=_s(arr_tax))
    income = nav - sd - allowed + arr_tax
    _w(W, tag + "-07", "R-HPOS-12", "Income of this house", income=_s(income))
    row = {"property_id": p["id"], "type": typ, "share_percent": p["share_text"], "gross_annual_value": _s(gav),
           "municipal_taxes_deducted": _s(taxes_ded), "net_annual_value": _s(nav), "standard_deduction": _s(sd),
           "interest_deduction": _s(allowed), "arrears_taxable": _s(arr_tax), "income": _s(income)}
    return row, income


def _compute(case: Mapping[str, Any], P: Mapping[str, Any]) -> dict:
    """Validate, apply the scope gates (R-HPOS-01, R-HPOS-02, R-HPOS-19), compute each house, the head totals
    (R-HPOS-12, R-HPOS-13) and the other-sources items (R-HPOS-14 .. R-HPOS-19)."""
    _keys(case, "", _TOP_REQ, ())
    period = case["period"]
    _keys(period, "period", ("act", "income_fy", "assessment_year", "tax_year"), ())
    for k in ("act", "income_fy", "assessment_year"):
        if not isinstance(period[k], str):
            raise PackInputError("INVALID_TYPE", "period." + k, "text expected")
    if period["tax_year"] is not None and not isinstance(period["tax_year"], str):
        raise PackInputError("INVALID_TYPE", "period.tax_year", "text or null")
    regime = _enum(case["regime"], "regime", ("OLD", "NEW"))
    _date(case["as_of"], "as_of")
    supported = (P["supported_act"], P["supported_income_fy"], P["supported_assessment_year"], None)
    if (period["act"], period["income_fy"], period["assessment_year"], period["tax_year"]) != supported:
        raise _ScopeBlock("PERIOD_NOT_SUPPORTED", "only FY %s (AY %s) under the 1961 Act is computed" % (supported[1], supported[2]))
    props_in = case["house_properties"]
    if not isinstance(props_in, list):
        raise PackInputError("INVALID_TYPE", "house_properties", "list expected")
    if len(props_in) > int(P["max_properties_in_scope"]):
        raise _ScopeBlock("MORE_THAN_TWO_PROPERTIES", "%d house properties; the limit is %s" % (len(props_in), P["max_properties_in_scope"]))
    props = [_parse_property(p, i) for i, p in enumerate(props_in)]
    ids = [p["id"] for p in props]
    if len(set(ids)) != len(ids):
        raise PackInputError("DUPLICATE_PROPERTY_ID", "house_properties", "property_id must be unique")
    osr = _parse_other(case["other_sources"])
    if sum(1 for p in props if p["type"] == "SELF_OCCUPIED") > int(P["max_self_occupied_nil"]):
        raise _ScopeBlock("MORE_THAN_TWO_SELF_OCCUPIED", "only two houses can have nil annual value; designate the others DEEMED_LET_OUT")
    if osr["unmodelled"]:
        raise _ScopeBlock("UNMODELLED_OTHER_SOURCES", "the caller flagged receipts this pack does not model")
    fy_start = int(period["income_fy"][:4])
    W: List[dict] = []
    X: List[dict] = []
    _w(W, "S-00", "R-HPOS-01", "Scope gate passed", regime=regime, as_of=case["as_of"], properties=str(len(props)))
    rows: List[dict] = []
    net = ZERO
    for n, p in enumerate(props, 1):
        row, inc = _property(p, n, regime, P, fy_start, W, X)
        rows.append(row)
        net += inc
    loss = -net if net < ZERO else ZERO
    if regime == "OLD":  # R-HPOS-12
        cap = Decimal(P["loss_setoff_cap"])
        sa = min(loss, cap)
        cf = loss - sa
        lapsed = ZERO
        agg = net if net >= ZERO else -sa
        if loss > cap:
            X.append({"code": "HP_LOSS_SET_OFF_RESTRICTED", "text": "loss above the set-off cap; rest is a carry-forward candidate"})
    else:  # R-HPOS-13
        sa = ZERO
        cf = ZERO
        lapsed = loss
        agg = max(net, ZERO)
        if loss > ZERO:
            X.append({"code": "HP_LOSS_LAPSES_NEW_REGIME", "text": "house property loss cannot be set off or carried forward under the new regime"})
    _w(W, "H-01", "R-HPOS-12", "Net of the head and loss figures", net=_s(net), loss=_s(loss), set_off_allowed=_s(sa), carry_forward_candidate=_s(cf))
    it = osr["savings"] + osr["deposits"] + osr["refund"]
    div = osr["dividends"]
    div_cap = _q(div * Decimal(P["dividend_interest_cap_percent"]) / HUNDRED)
    div_ded = min(osr["div_int"], div_cap)
    if osr["div_int"] > div_cap:
        X.append({"code": "DIVIDEND_INTEREST_CAPPED", "text": "interest expense limited to the share of dividend allowed"})
    div_tax = div - div_ded
    fp = osr["fp"]
    frac = Fraction(P["family_pension_fraction"])
    cap_fp = Decimal(P["family_pension_cap_new"]) if regime == "NEW" else Decimal(P["family_pension_cap_old"])
    fp_ded = min(_q(fp * frac.numerator / frac.denominator), cap_fp)
    fp_tax = fp - fp_ded
    gifts = osr["gifts"]
    gifts_tax = gifts if gifts > Decimal(P["gift_threshold"]) else ZERO
    if gifts_tax > ZERO:
        X.append({"code": "GIFTS_WHOLE_AMOUNT_TAXABLE", "text": "gifts above the threshold: the whole amount is taxable"})
    normal = it + div_tax + fp_tax + gifts_tax
    _w(W, "O-01", "R-HPOS-14", "Interest income", interest_total=_s(it))
    _w(W, "O-02", "R-HPOS-15", "Dividend less interest expense", cap=_s(div_cap), deduction=_s(div_ded), taxable=_s(div_tax))
    _w(W, "O-03", "R-HPOS-16", "Family pension after deduction", cap=_s(cap_fp), deduction=_s(fp_ded), taxable=_s(fp_tax))
    _w(W, "O-04", "R-HPOS-17", "Gifts of money", threshold=_s(Decimal(P["gift_threshold"])), taxable=_s(gifts_tax))
    _w(W, "O-05", "R-HPOS-19", "Other sources at slab rates", normal_rate=_s(normal))
    _w(W, "O-06", "R-HPOS-18", "Winnings to special bucket", amount=_s(osr["winnings"]))
    results = {
        "house_property": {"properties": rows, "net": _s(net), "loss_set_off_allowed_current_year": _s(sa),
                           "loss_carry_forward_candidate": _s(cf), "loss_lapsed_new_regime": _s(lapsed), "aggregation_amount": _s(agg)},
        "other_sources": {
            "components": {"interest_savings": _s(osr["savings"]), "interest_deposits": _s(osr["deposits"]),
                           "interest_refund": _s(osr["refund"]), "interest_total": _s(it),
                           "dividends_gross": _s(div), "dividend_interest_deduction": _s(div_ded), "dividends_taxable": _s(div_tax),
                           "family_pension_gross": _s(fp), "family_pension_deduction": _s(fp_ded), "family_pension_taxable": _s(fp_tax),
                           "gifts_non_relative_total": _s(gifts), "gifts_taxable": _s(gifts_tax)},
            "normal_rate": _s(normal),
            "special": [{"bucket": P["winnings_bucket"], "amount": _s(osr["winnings"])}]},
    }
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": results,
            "workings": W, "warnings": X, "scope_blocked": None}


def compute(case: Mapping[str, Any], params: Optional[Mapping[str, Any]] = None) -> dict:
    """Compute one case. Raises PackInputError for malformed input; returns SCOPE_BLOCKED for out-of-scope input."""
    P = _DEFAULT_PARAMS if params is None else params
    try:
        return _compute(case, P)
    except _ScopeBlock as sb:
        return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None,
                "workings": [], "warnings": [], "scope_blocked": {"code": sb.code, "reasons": [sb.reason]}}
