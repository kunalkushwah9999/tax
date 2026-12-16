#!/usr/bin/env python3
"""SETOFF_FY2526 reference implementation. Status: DRAFT_UNAPPROVED (no approval, review or verification exists).

Intra-head and inter-head set-off of CURRENT-YEAR losses on an ICI-shaped document (shape ASSUMED, see SPEC.md A6).
Python 3 stdlib only. No legal constant lives in this file: every limit, permission, order and year count is read
from pack.json. Money is a string with exactly two decimals in and out; arithmetic is Decimal with the Inexact trap on;
no float is ever created.

Public API:  run(request, params=None) -> envelope       request = {"ici": doc, "cg_loss_remaining"?: {...}, "options"?: {...}}
             run_json(text_or_bytes, params=None) -> envelope   (adds size, depth, encoding and duplicate-key checks)
Neither function raises for any input: bad input gives status INPUT_REJECTED, an unsupported scope gives SCOPE_BLOCKED.
"""
import copy
import json
import re
import sys
from decimal import (Context, Decimal, DivisionByZero, Inexact, InvalidOperation, Overflow, ROUND_HALF_UP,
                     localcontext)
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
CTX = Context(prec=40, rounding=ROUND_HALF_UP, traps=[InvalidOperation, DivisionByZero, Overflow, Inexact])
ZERO = Decimal("0.00")
REGIMES = ("NEW", "OLD")  # fixed processing order for DUAL documents: output never depends on key order
SAL, HP, BUS, SPEC = "salary.net", "house_property.net", "business_profession.net", "business_profession.speculative_net"
LOSS_FROM = {"BUSINESS_LOSS": BUS, "HP_LOSS": HP}
BASIS = {
    "INTRA": ["NON_SPEC_LOSS_AGAINST_SPEC_PROFIT"],
    "BUSINESS_LOSS": ["LOSS_TARGETS", "NO_SETOFF_POOLS", "ABSORPTION_ORDER"],
    "HP_LOSS": ["HP_INTER_HEAD_ALLOWED", "HP_INTER_HEAD_CAP", "LOSS_TARGETS", "NO_SETOFF_POOLS", "ABSORPTION_ORDER"],
}
# (pool path, signed?) in a fixed order. Structure of the assumed ICI document, not a legal value.
POOL_SCHEMA = (
    ("salary.net", False), ("house_property.net", True), ("business_profession.net", True),
    ("business_profession.speculative_net", True), ("capital_gains.STCG_111A", False),
    ("capital_gains.LTCG_112A", False), ("capital_gains.LTCG_112_NO_INDEX", False),
    ("capital_gains.LTCG_112_INDEXED_OPTION", False), ("capital_gains.VDA_115BBH", False),
    ("other_sources.normal", False), ("other_sources.special.WINNINGS_115BB", False),
)
POOL_PATHS = tuple(p for p, _ in POOL_SCHEMA)
DOC_KEYS = ("ici_version", "act", "period", "kind", "regime", "taxpayer", "heads", "by_regime", "brought_forward",
            "set_off")
AGE_CATEGORIES = ("BELOW_60", "SENIOR", "SUPER_SENIOR")
READING_LEVELS = ("PRIMARY_TEXT_READ", "EXCERPT", "SECONDARY_SOURCE", "MEMORY_ONLY", "NEEDS_VERIFICATION")
ACTS = ("IT_ACT_1961", "IT_ACT_2025")
_BODY = re.compile(r"(0|[1-9][0-9]*)\.[0-9]{2}")


# ------------------------------------------------------------------ errors
class InputError(Exception):
    def __init__(self, code, path="", detail=None):
        Exception.__init__(self, code)
        self.code, self.path, self.detail = code, path, detail


class InternalError(Exception):
    pass


def _fail(code, path="", **detail):
    raise InputError(code, path, detail or None)


def _join(path, key):
    return key if not path else path + "." + key


# ------------------------------------------------------------------ parameters (pack.json)
def _cfg_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("pack.json: duplicate key %r" % k)
        out[k] = v
    return out


def _cfg_float(text):
    raise ValueError("pack.json: JSON float not allowed: %s" % text)


def _cfg_money(text, label):
    if not isinstance(text, str) or not _BODY.fullmatch(text):
        raise ValueError("pack.json: %s must be a two-decimal money string" % label)
    return Decimal(text)


def _cfg_bools(obj, label):
    if not isinstance(obj, dict) or sorted(obj) != sorted(REGIMES) or any(not isinstance(v, bool) for v in obj.values()):
        raise ValueError("pack.json: %s must be {OLD: bool, NEW: bool}" % label)
    return dict(obj)


def _check_citations(name, spec):
    cites = spec.get("citations")
    if not isinstance(cites, dict):
        raise ValueError("pack.json: %s has no citations" % name)
    for act in ACTS:
        c = cites.get(act)
        if not isinstance(c, dict) or not c.get("ref") or c.get("reading_level") not in READING_LEVELS:
            raise ValueError("pack.json: %s has a missing or invalid %s citation" % (name, act))


def _tree():
    tree = {}
    for path, signed in POOL_SCHEMA:
        parts = path.split(".")
        node = tree
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = signed
    return tree


SCHEMA_TREE = _tree()


def _pool_list(lst, label):
    if not isinstance(lst, list) or len(set(lst)) != len(lst) or any(x not in POOL_PATHS for x in lst):
        raise ValueError("pack.json: %s must list known pools once each" % label)
    return list(lst)


def _build_params(raw):
    if raw.get("status") != "DRAFT_UNAPPROVED":
        raise ValueError("pack.json: status must stay DRAFT_UNAPPROVED")
    claims = raw.get("claims")
    if not isinstance(claims, dict) or not claims or any(v is not False for v in claims.values()):
        raise ValueError("pack.json: every claim flag must be false")
    legal, pol = raw["legal_parameters"], raw["policy_parameters"]
    for name, spec in legal.items():
        if "value" not in spec:
            raise ValueError("pack.json: %s has no value" % name)
        _check_citations(name, spec)
    order = raw["reading_parameters"]["ABSORPTION_ORDER"]
    _check_citations("ABSORPTION_ORDER", order)
    for name, spec in pol.items():
        if spec.get("kind") != "PRODUCT_POLICY":
            raise ValueError("pack.json: policy parameter %s must be marked PRODUCT_POLICY" % name)
    targets = {k: _pool_list(v, "LOSS_TARGETS." + k) for k, v in legal["LOSS_TARGETS"]["value"].items()}
    if sorted(targets) != sorted(LOSS_FROM):
        raise ValueError("pack.json: LOSS_TARGETS must name exactly the loss kinds %s" % sorted(LOSS_FROM))
    no_setoff = _pool_list(legal["NO_SETOFF_POOLS"]["value"], "NO_SETOFF_POOLS")
    for kind, lst in targets.items():
        if set(lst) & set(no_setoff) or LOSS_FROM[kind] in lst:
            raise ValueError("pack.json: %s targets a forbidden pool" % kind)
    default, alternative = order["default"], order["alternative"]
    orders = order["orders"]
    if default == alternative or default not in orders or alternative not in orders:
        raise ValueError("pack.json: ABSORPTION_ORDER needs two different known readings")
    for reading in (default, alternative):
        for kind in targets:
            if sorted(orders[reading][kind]) != sorted(targets[kind]) or len(orders[reading][kind]) != len(targets[kind]):
                raise ValueError("pack.json: %s/%s is not a permutation of LOSS_TARGETS" % (reading, kind))
    if sorted(order["loss_source_order"]) != sorted(LOSS_FROM):
        raise ValueError("pack.json: loss_source_order must list each loss kind once")
    rate = legal["RATE_CLASS_POOLS"]["value"]
    normal, special = _pool_list(rate["NORMAL"], "RATE_CLASS NORMAL"), _pool_list(rate["SPECIAL"], "RATE_CLASS SPECIAL")
    if sorted(normal + special + no_setoff) != sorted(POOL_PATHS):
        raise ValueError("pack.json: rate classes + NO_SETOFF_POOLS must cover every pool exactly once")
    kinds = pol["CF_KIND_ORDER"]["value"]
    years, timely = legal["CF_MAX_YEARS"]["value"], legal["CF_REQUIRES_TIMELY_RETURN"]["value"]
    if sorted(years) != sorted(kinds) or sorted(timely) != sorted(kinds):
        raise ValueError("pack.json: CF parameters must cover exactly CF_KIND_ORDER")
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in years.values()):
        raise ValueError("pack.json: CF_MAX_YEARS must be positive integers")
    if any(not isinstance(v, bool) for v in timely.values()):
        raise ValueError("pack.json: CF_REQUIRES_TIMELY_RETURN must be booleans")
    hp_cf = legal["HP_LOSS_CF_ALLOWED"]
    adr = hp_cf.get("adr011", {}).get("regime")
    if adr not in REGIMES:
        raise ValueError("pack.json: HP_LOSS_CF_ALLOWED.adr011.regime must be OLD or NEW")
    limits = {k: pol[k]["value"] for k in ("MAX_INPUT_BYTES", "MAX_JSON_DEPTH", "MAX_LIST_ITEMS")}
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in limits.values()):
        raise ValueError("pack.json: size limits must be positive integers")
    return {
        "pack_id": raw["pack_id"], "pack_version": raw["pack_version"], "period": raw["period"],
        "act": raw["assessed_under"], "ici_version": raw["ici_version"], "claims": dict(claims),
        "hp_allowed": _cfg_bools(legal["HP_INTER_HEAD_ALLOWED"]["value"], "HP_INTER_HEAD_ALLOWED"),
        "hp_cap": _cfg_money(legal["HP_INTER_HEAD_CAP"]["value"], "HP_INTER_HEAD_CAP"),
        "hp_cf": _cfg_bools(hp_cf["value"], "HP_LOSS_CF_ALLOWED"), "hp_cf_adr_regime": adr,
        "nonspec_vs_spec": bool(legal["NON_SPEC_LOSS_AGAINST_SPEC_PROFIT"]["value"]),
        "targets": targets, "no_setoff": no_setoff, "normal_pools": normal, "special_pools": special,
        "cf_years": dict(years), "cf_timely": dict(timely), "cf_order": list(kinds),
        "default_reading": default, "alt_reading": alternative, "orders": orders,
        "loss_source_order": list(order["loss_source_order"]),
        "max_bytes": limits["MAX_INPUT_BYTES"], "max_depth": limits["MAX_JSON_DEPTH"],
        "max_items": limits["MAX_LIST_ITEMS"], "max_abs": _cfg_money(pol["MAX_ABS_AMOUNT"]["value"], "MAX_ABS_AMOUNT"),
    }


_CACHE = {}


def load_params(path=None):
    p = Path(path) if path else PACK_DIR / "pack.json"
    key = str(p.resolve())
    if key not in _CACHE:
        raw = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=_cfg_pairs, parse_float=_cfg_float)
        _CACHE[key] = _build_params(raw)
    return _CACHE[key]


# ------------------------------------------------------------------ strict input handling
class _BadNumber(object):
    """JSON float / NaN / Infinity placeholder: never converted, rejected where it appears."""
    def __init__(self, text):
        self.text = text


def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise InputError("DUPLICATE_KEY", "", {"key": k})
        out[k] = v
    return out


def _loads(text):
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_float=_BadNumber, parse_constant=_BadNumber)
    except InputError:
        raise
    except RecursionError:
        raise InputError("INPUT_TOO_DEEP")
    except ValueError as exc:
        raise InputError("INVALID_JSON", "", {"reason": str(exc)[:80]})


def _limits(obj, P):
    """Iterative guard on nesting depth and node count; also stops cyclic Python objects. Returns an error code or None."""
    nodes, stack = 0, [(obj, 1)]
    while stack:
        cur, d = stack.pop()
        if d > P["max_depth"]:
            return "INPUT_TOO_DEEP"
        nodes += 1
        if nodes > P["max_items"] * 100:
            return "INPUT_TOO_LARGE"
        if isinstance(cur, dict):
            stack.extend((v, d + 1) for v in cur.values())
        elif isinstance(cur, list):
            stack.extend((v, d + 1) for v in cur)
    return None


def _plain(obj, path):
    """Opaque pass-through content must be plain JSON data: no float, no placeholder, string keys only."""
    stack = [(obj, path)]
    while stack:
        cur, here = stack.pop()
        if isinstance(cur, dict):
            if any(not isinstance(k, str) for k in cur):
                _fail("INVALID_TYPE", here)
            for k in sorted(cur, reverse=True):
                stack.append((cur[k], _join(here, k)))
        elif isinstance(cur, list):
            for i in range(len(cur) - 1, -1, -1):
                stack.append((cur[i], "%s[%d]" % (here, i)))
        elif not (cur is None or isinstance(cur, (str, bool, int))):
            _fail("INVALID_TYPE", here)


def _keys(obj, required, path, optional=()):
    if not isinstance(obj, dict) or any(not isinstance(k, str) for k in obj):
        _fail("INVALID_TYPE", path)
    allowed = set(required) | set(optional)
    for k in sorted(obj):
        if k not in allowed:
            _fail("UNKNOWN_FIELD", _join(path, k))
    for k in required:
        if k not in obj:
            _fail("MISSING_FIELD", _join(path, k))


def _text(value, path, choices=None, code="INVALID_TYPE"):
    if not isinstance(value, str):
        _fail("INVALID_TYPE", path)
    if choices is not None and value not in choices:
        _fail(code, path)
    return value


def _money(value, path, signed, P):
    if not isinstance(value, str):
        _fail("INVALID_MONEY", path)
    neg = value[:1] == "-"
    body = value[1:] if neg else value
    if not _BODY.fullmatch(body):
        _fail("INVALID_MONEY", path)
    if neg:
        if body == "0.00":
            _fail("NEGATIVE_ZERO", path)
        if not signed:
            _fail("NEGATIVE_NOT_ALLOWED", path)
    if len(body) > 40:  # technical guard before building a Decimal from hostile text
        _fail("AMOUNT_OUT_OF_RANGE", path)
    d = Decimal(body)
    if d > P["max_abs"]:
        _fail("AMOUNT_OUT_OF_RANGE", path)
    return -d if neg else d


def _read_heads(heads, base, P):
    pools = {}

    def walk(obj, tree, prefix, doc_path):
        _keys(obj, list(tree), doc_path)
        for key in tree:
            sub = tree[key]
            if isinstance(sub, dict):
                walk(obj[key], sub, prefix + key + ".", _join(doc_path, key))
            else:
                pools[prefix + key] = _money(obj[key], _join(doc_path, key), sub, P)
    walk(heads, SCHEMA_TREE, "", base)
    return pools


def _list_of_dicts(value, path, P):
    if not isinstance(value, list):
        _fail("INVALID_TYPE", path)
    if len(value) > P["max_items"]:
        _fail("INPUT_TOO_LARGE", path)
    for i, item in enumerate(value):
        if not isinstance(item, dict):
            _fail("INVALID_TYPE", "%s[%d]" % (path, i))
    return value


def _opaque_list(value, path, P):
    items = _list_of_dicts(value, path, P)
    for i, item in enumerate(items):
        _plain(item, "%s[%d]" % (path, i))
    return items


def _read_set_off(obj, path, P):
    _keys(obj, ("applied", "carry_forward_out"), path)
    return (_opaque_list(obj["applied"], path + ".applied", P),
            _opaque_list(obj["carry_forward_out"], path + ".carry_forward_out", P))


def _read_part(holder, path, P):
    heads = _read_heads(holder["heads"], _join(path, "heads"), P)
    set_off = _read_set_off(holder["set_off"], _join(path, "set_off"), P) if "set_off" in holder else ([], [])
    return {"pools": heads, "set_off": set_off}


def _read_document(doc, P):
    path = "ici"
    _keys(doc, ("ici_version", "act", "period", "kind"), path, optional=DOC_KEYS)
    for k in ("ici_version", "act", "period", "kind"):
        _text(doc[k], _join(path, k))
    if doc["ici_version"] != P["ici_version"]:
        _fail("UNSUPPORTED_VERSION", "ici.ici_version")
    if doc["act"] != P["act"]:
        _fail("ACT_MISMATCH", "ici.act")
    if doc["period"] != P["period"]:
        _fail("PERIOD_MISMATCH", "ici.period")
    kind = _text(doc["kind"], "ici.kind", ("SINGLE", "DUAL"), "INVALID_KIND")
    if "taxpayer" in doc:
        tp = doc["taxpayer"]
        if not isinstance(tp, dict):
            _fail("INVALID_TYPE", "ici.taxpayer")
        _plain(tp, "ici.taxpayer")
        if "age_category" in tp:
            _text(tp["age_category"], "ici.taxpayer.age_category", AGE_CATEGORIES, "INVALID_ENUM")
    parts = {}
    if kind == "SINGLE":
        for k in ("regime", "heads"):
            if k not in doc:
                _fail("MISSING_FIELD", _join(path, k))
        for k in ("by_regime",):
            if k in doc:
                _fail("UNKNOWN_FIELD", _join(path, k))
        regime = _text(doc["regime"], "ici.regime", REGIMES, "INVALID_REGIME")
        parts[regime] = _read_part(doc, path, P)
    else:
        for k in ("regime", "heads", "set_off"):
            if k in doc:
                _fail("UNKNOWN_FIELD", _join(path, k))
        if "by_regime" not in doc:
            _fail("MISSING_FIELD", "ici.by_regime")
        by = doc["by_regime"]
        _keys(by, REGIMES, "ici.by_regime")
        for r in REGIMES:
            holder = by[r]
            _keys(holder, ("heads",), "ici.by_regime." + r, optional=("set_off",))
            parts[r] = _read_part(holder, "ici.by_regime." + r, P)
    bf_total, bf_count = ZERO, 0
    if "brought_forward" in doc:
        entries = _list_of_dicts(doc["brought_forward"], "ici.brought_forward", P)
        for i, e in enumerate(entries):
            ep = "ici.brought_forward[%d]" % i
            _keys(e, ("kind", "amount", "origin"), ep)
            _text(e["kind"], ep + ".kind")
            _text(e["origin"], ep + ".origin")
            amt = _money(e["amount"], ep + ".amount", False, P)
            if amt > 0:
                bf_count += 1
            bf_total += amt
    return {"kind": kind, "parts": parts, "bf_count": bf_count, "bf_total": bf_total}


def _read_request(req, P):
    code = _limits(req, P)
    if code:
        _fail(code, "")
    if not isinstance(req, dict):
        _fail("NOT_AN_OBJECT", "")
    _keys(req, ("ici",), "", optional=("cg_loss_remaining", "options"))
    parsed = _read_document(req["ici"], P)
    reading = P["default_reading"]
    if "options" in req:
        opts = req["options"]
        _keys(opts, (), "options", optional=("order_reading",))
        if "order_reading" in opts:
            reading = _text(opts["order_reading"], "options.order_reading",
                            (P["default_reading"], P["alt_reading"]), "INVALID_ENUM")
    cg = {"STCL": ZERO, "LTCL": ZERO}
    cg_given = "cg_loss_remaining" in req
    if cg_given:
        obj = req["cg_loss_remaining"]
        _keys(obj, ("STCL", "LTCL"), "cg_loss_remaining")
        for k in ("STCL", "LTCL"):
            cg[k] = _money(obj[k], "cg_loss_remaining." + k, False, P)
        for r, part in parsed["parts"].items():
            if any(e.get("source") == "CG_PASS_THROUGH" for e in part["set_off"][1]):
                _fail("PASS_THROUGH_REPEATED", "cg_loss_remaining")
    return parsed, reading, cg


# ------------------------------------------------------------------ computation
def _sum(values):
    return sum(values, ZERO)


def _fmt(d):
    if d == 0:
        return "0.00"
    s = format(d, "f")
    if not re.fullmatch(r"-?[0-9]+\.[0-9]{2}", s):
        raise InternalError("money formatting: %r" % s)
    return s


def _other(reading, P):
    return P["alt_reading"] if reading == P["default_reading"] else P["default_reading"]


def _absorb(regime, pools_in, reading, hp_cf_allowed, P):
    pools = dict(pools_in)
    applied, spec_loss = [], ZERO
    if pools[SPEC] < 0:
        spec_loss = -pools[SPEC]
        pools[SPEC] = ZERO
    if P["nonspec_vs_spec"] and pools[BUS] < 0 and pools[SPEC] > 0:
        x = min(-pools[BUS], pools[SPEC])
        pools[BUS] += x
        pools[SPEC] -= x
        applied.append(("BUSINESS_LOSS", BUS, SPEC, x, "INTRA_HEAD"))
    l_bus = ZERO
    if pools[BUS] < 0:
        l_bus = -pools[BUS]
        pools[BUS] = ZERO
    l_hp = ZERO
    if pools[HP] < 0:
        l_hp = -pools[HP]
        pools[HP] = ZERO
    a_hp = min(l_hp, P["hp_cap"]) if P["hp_allowed"][regime] else ZERO
    avail = {"BUSINESS_LOSS": l_bus, "HP_LOSS": a_hp}
    for kind in P["loss_source_order"]:
        for target in P["orders"][reading][kind]:
            if avail[kind] <= 0:
                break
            if pools[target] > 0:
                x = min(avail[kind], pools[target])
                pools[target] -= x
                avail[kind] -= x
                applied.append((kind, LOSS_FROM[kind], target, x, "INTER_HEAD"))
    hp_unabsorbed = l_hp - (a_hp - avail["HP_LOSS"])
    return {"pools": pools, "applied": applied, "l_bus": l_bus, "l_hp": l_hp, "hp_unabsorbed": hp_unabsorbed,
            "hp_lapsed": ZERO if hp_cf_allowed else hp_unabsorbed, "bus_unabsorbed": avail["BUSINESS_LOSS"],
            "spec_loss": spec_loss, "hp_cf": hp_unabsorbed if hp_cf_allowed else ZERO}


def _totals(pools, P):
    special = {p.split(".")[-1]: pools[p] for p in P["special_pools"]}
    return {"gross_total_income": _sum(pools.values()), "normal_rate_income": _sum(pools[p] for p in P["normal_pools"]),
            "special_rate_income": _sum(special.values()), "special_rate_by_bucket": special,
            "no_setoff_income": _sum(pools[p] for p in P["no_setoff"])}


def _regime_result(regime, part, reading, cg, P):
    pools_in = part["pools"]
    allowed = P["hp_cf"][regime]
    main = _absorb(regime, pools_in, reading, allowed, P)
    alt = _absorb(regime, pools_in, _other(reading, P), allowed, P)
    cf_amount = {"HP_LOSS": main["hp_cf"], "BUSINESS_LOSS": main["bus_unabsorbed"], "SPECULATIVE_LOSS": main["spec_loss"]}
    cf_source = {k: "SETOFF" for k in cf_amount}
    cf_amount.update({"STCL": cg["STCL"], "LTCL": cg["LTCL"]})
    cf_source.update({"STCL": "CG_PASS_THROUGH", "LTCL": "CG_PASS_THROUGH"})
    cf = [(k, cf_amount[k], cf_source[k]) for k in P["cf_order"] if cf_amount[k] > 0]
    # internal guards: never emit a negative head, never lose or invent money
    if any(v < 0 for v in main["pools"].values()):
        raise InternalError("negative head after set-off")
    cf_current = _sum(a for k, a, s in cf if s == "SETOFF")
    if _sum(main["pools"].values()) != _sum(pools_in.values()) + cf_current + main["hp_lapsed"]:
        raise InternalError("conservation broken in %s" % regime)
    totals = _totals(main["pools"], P)
    alt_totals = _totals(alt["pools"], P)
    order_dependent = any(main["pools"][p] != alt["pools"][p] for p in main["pools"])
    losses_present = any(pools_in[p] < 0 for p in (HP, BUS, SPEC))
    warnings = []
    if main["l_hp"] > 0 and not P["hp_allowed"][regime]:
        warnings.append(("HP_LOSS_NO_INTER_HEAD_NEW_REGIME", "INFO", None))
    if regime == P["hp_cf_adr_regime"] and main["hp_unabsorbed"] > 0:
        warnings.append(("HP_LOSS_CF_NEW_REGIME_READING", "WARN", "%s:HP_LOSS_CF_NEW_REGIME_READING" % regime))
    if P["hp_allowed"][regime] and main["l_hp"] > P["hp_cap"]:
        warnings.append(("HP_LOSS_CAP_APPLIED", "INFO", None))
    if order_dependent:
        warnings.append(("ORDER_DEPENDENT", "WARN", "%s:ORDER_DEPENDENT" % regime))
    if any(P["cf_timely"][k] for k, a, s in cf):
        warnings.append(("CARRY_FORWARD_NEEDS_TIMELY_RETURN", "WARN", None))
    if losses_present and totals["no_setoff_income"] > 0:
        warnings.append(("NO_SETOFF_INCOME_PRESENT", "INFO", None))
    return {"regime": regime, "main": main, "alt": alt, "cf": cf, "totals": totals, "alt_totals": alt_totals,
            "order_dependent": order_dependent, "warnings": warnings, "reading": reading,
            "alt_reading": _other(reading, P), "cf_allowed": allowed}


def _applied_entries(items, start, ref, P):
    out = []
    for i, (kind, src, dst, amount, rule) in enumerate(items):
        basis = BASIS["INTRA"] if rule == "INTRA_HEAD" else BASIS[kind]
        out.append({"seq": start + i + 1, "loss": kind, "from": src, "to": dst, "amount": _fmt(amount), "rule": rule,
                    "basis": list(basis), "workings_ref": ref + ("2" if rule == "INTRA_HEAD" else "3")})
    return out


def _cf_entries(cf, ref, P):
    return [{"kind": k, "amount": _fmt(a), "origin_period": P["period"], "max_years": P["cf_years"][k],
             "requires_timely_return": P["cf_timely"][k], "source": s, "workings_ref": ref + "4"} for k, a, s in cf]


def _write_part(holder, res, which, ref, P):
    outcome = res[which]
    heads = holder["heads"]
    for path, value in outcome["pools"].items():
        node = heads
        parts = path.split(".")
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = _fmt(value)
    old = holder.get("set_off") or {"applied": [], "carry_forward_out": []}
    holder["set_off"] = {
        "applied": list(old["applied"]) + _applied_entries(outcome["applied"], len(old["applied"]), ref, P),
        "carry_forward_out": list(old["carry_forward_out"]) + _cf_entries(res["cf"], ref, P)}


def _totals_out(t):
    return {"gross_total_income": _fmt(t["gross_total_income"]), "normal_rate_income": _fmt(t["normal_rate_income"]),
            "special_rate_income": _fmt(t["special_rate_income"]),
            "special_rate_by_bucket": {k: _fmt(v) for k, v in t["special_rate_by_bucket"].items()},
            "no_setoff_income": _fmt(t["no_setoff_income"])}


def _envelope(P, status, results, workings=None, warnings=None, scope_blocked=None):
    return {"pack_id": P["pack_id"], "pack_version": P["pack_version"], "status": status, "results": results,
            "workings": workings or {"steps": [], "alternative_total": None, "alternative_document": None},
            "warnings": warnings or [], "scope_blocked": scope_blocked or []}


def _compute(request, P):
    parsed, reading, cg = _read_request(request, P)
    if parsed["bf_count"] > 0:
        block = [{"code": "BROUGHT_FORWARD_UNSUPPORTED", "message_key": "setoff.scope.BROUGHT_FORWARD_UNSUPPORTED",
                  "detail": {"entries_with_amount": parsed["bf_count"]}}]
        return _envelope(P, "SCOPE_BLOCKED", {"document": None, "totals": None, "claims": dict(P["claims"])},
                         scope_blocked=block)
    regimes = [r for r in REGIMES if r in parsed["parts"]]
    results = {r: _regime_result(r, parsed["parts"][r], reading, cg, P) for r in regimes}
    out = copy.deepcopy(request["ici"])
    alt_doc = copy.deepcopy(request["ici"]) if any(x["order_dependent"] for x in results.values()) else None
    steps, warnings, alt_total = [], [], {}
    for r in regimes:
        res = results[r]
        ref = "W-%s-" % r
        holder = out if parsed["kind"] == "SINGLE" else out["by_regime"][r]
        _write_part(holder, res, "main", ref, P)
        if alt_doc is not None:
            aholder = alt_doc if parsed["kind"] == "SINGLE" else alt_doc["by_regime"][r]
            _write_part(aholder, res, "alt" if res["order_dependent"] else "main", ref, P)
        main = res["main"]
        steps += [
            {"id": ref + "1", "regime": r, "step": "INPUT_HEADS",
             "pools": {p: _fmt(v) for p, v in parsed["parts"][r]["pools"].items()}},
            {"id": ref + "2", "regime": r, "step": "INTRA_HEAD_PGBP", "speculative_loss_carried": _fmt(main["spec_loss"]),
             "applied": [[a[0], a[2], _fmt(a[3])] for a in main["applied"] if a[4] == "INTRA_HEAD"]},
            {"id": ref + "3", "regime": r, "step": "INTER_HEAD", "reading": res["reading"],
             "business_loss": _fmt(main["l_bus"]), "hp_loss_total": _fmt(main["l_hp"]),
             "hp_loss_unabsorbed": _fmt(main["hp_unabsorbed"]),
             "applied": [[a[0], a[2], _fmt(a[3])] for a in main["applied"] if a[4] == "INTER_HEAD"]},
            {"id": ref + "4", "regime": r, "step": "CARRY_FORWARD", "entries": [[k, _fmt(a), s] for k, a, s in res["cf"]],
             "hp_loss_lapsed": _fmt(main["hp_lapsed"])},
            {"id": ref + "5", "regime": r, "step": "TOTALS", **_totals_out(res["totals"])}]
        for code, severity, alt_ref in res["warnings"]:
            warnings.append({"code": code, "severity": severity, "regime": r, "message_key": "setoff.warn." + code,
                             "alternative_ref": alt_ref, "workings_ref": ref + "3"})
        if res["order_dependent"]:
            at = _totals_out(res["alt_totals"])
            at.update({"reading": res["alt_reading"], "default_reading": res["reading"],
                       "heads": {p: _fmt(v) for p, v in res["alt"]["pools"].items()}})
            alt_total["%s:ORDER_DEPENDENT" % r] = at
        if r == P["hp_cf_adr_regime"] and main["hp_unabsorbed"] > 0:
            alt_amount = ZERO if res["cf_allowed"] else main["hp_unabsorbed"]
            alt_total["%s:HP_LOSS_CF_NEW_REGIME_READING" % r] = {
                "reading": "HP_LOSS_CF_ALLOWED=%s" % str(not res["cf_allowed"]).lower(),
                "gross_total_income": _fmt(res["totals"]["gross_total_income"]),
                "carry_forward": {"HP_LOSS": _fmt(alt_amount)}}
    totals = {r: dict(_totals_out(results[r]["totals"]),
                      carry_forward_current_year=_fmt(_sum(a for k, a, s in results[r]["cf"] if s == "SETOFF")),
                      set_off_total=_fmt(_sum(a[3] for a in results[r]["main"]["applied"])))
              for r in regimes}
    res_out = {"document": out, "totals": totals, "claims": dict(P["claims"]),
               "readings": {"default": reading, "alternative": _other(reading, P)}}
    workings = {"steps": steps, "alternative_total": alt_total or None, "alternative_document": alt_doc}
    return _envelope(P, "CALCULATED_UNAPPROVED", res_out, workings, warnings)


def _rejected(P, exc):
    err = {"code": exc.code, "path": exc.path, "message_key": "setoff.err." + exc.code, "detail": exc.detail}
    return _envelope(P, "INPUT_REJECTED", {"error": err})


def _extract_ici_0_1_block(block, path, P):
    if path != "ici":
        _keys(block, ("heads", "set_off", "deductions", "exempt_income_for_rate"), path)
    heads_in = block["heads"]
    _keys(heads_in, ("salary", "house_property", "business_profession", "capital_gains", "other_sources"), path + ".heads")
    _keys(heads_in["salary"], ("net",), path + ".heads.salary")
    _keys(heads_in["house_property"], ("net",), path + ".heads.house_property")
    _keys(heads_in["business_profession"], ("net", "speculative_net"), path + ".heads.business_profession")
    _keys(heads_in["capital_gains"], ("normal_rate", "special"), path + ".heads.capital_gains")
    _keys(heads_in["other_sources"], ("normal_rate", "special"), path + ".heads.other_sources")

    sal_net = _money(heads_in["salary"]["net"], path + ".heads.salary.net", False, P)
    hp_net = _money(heads_in["house_property"]["net"], path + ".heads.house_property.net", True, P)
    bus_net = _money(heads_in["business_profession"]["net"], path + ".heads.business_profession.net", True, P)
    spec_net = _money(heads_in["business_profession"]["speculative_net"], path + ".heads.business_profession.speculative_net", True, P)
    cg_norm = _money(heads_in["capital_gains"]["normal_rate"], path + ".heads.capital_gains.normal_rate", False, P)
    if cg_norm != ZERO:
        _fail("CG_NORMAL_RATE_UNSUPPORTED", path + ".heads.capital_gains.normal_rate")

    cg_map = {
        "STCG_111A": "0.00",
        "LTCG_112A": "0.00",
        "LTCG_112_NO_INDEX": "0.00",
        "LTCG_112_INDEXED_OPTION": "0.00",
        "VDA_115BBH": "0.00",
    }
    if not isinstance(heads_in["capital_gains"]["special"], list):
        _fail("INVALID_TYPE", path + ".heads.capital_gains.special")
    seen_cg = set()
    for idx, item in enumerate(heads_in["capital_gains"]["special"]):
        ip = "%s.heads.capital_gains.special[%d]" % (path, idx)
        _keys(item, ("bucket", "amount"), ip)
        b = item["bucket"]
        if b not in cg_map:
            _fail("BAD_BUCKET", ip + ".bucket")
        if b in seen_cg:
            _fail("DUPLICATE_BUCKET", ip + ".bucket")
        seen_cg.add(b)
        _money(item["amount"], ip + ".amount", False, P)
        cg_map[b] = item["amount"]

    os_spec_map = {"WINNINGS_115BB": "0.00"}
    if not isinstance(heads_in["other_sources"]["special"], list):
        _fail("INVALID_TYPE", path + ".heads.other_sources.special")
    seen_os = set()
    for idx, item in enumerate(heads_in["other_sources"]["special"]):
        ip = "%s.heads.other_sources.special[%d]" % (path, idx)
        _keys(item, ("bucket", "amount"), ip)
        b = item["bucket"]
        if b not in os_spec_map:
            _fail("BAD_BUCKET", ip + ".bucket")
        if b in seen_os:
            _fail("DUPLICATE_BUCKET", ip + ".bucket")
        seen_os.add(b)
        _money(item["amount"], ip + ".amount", False, P)
        os_spec_map[b] = item["amount"]

    ded = block["deductions"]
    if not isinstance(ded, dict):
        _fail("INVALID_TYPE", path + ".deductions")
    if "chapter_via_allowed" in ded:
        _money(ded["chapter_via_allowed"], path + ".deductions.chapter_via_allowed", False, P)
    if "by_section" in ded:
        if not isinstance(ded["by_section"], dict):
            _fail("INVALID_TYPE", path + ".deductions.by_section")
        for sec, samt in sorted(ded["by_section"].items()):
            _money(samt, "%s.deductions.by_section.%s" % (path, sec), False, P)

    ex = block["exempt_income_for_rate"]
    if not isinstance(ex, dict):
        _fail("INVALID_TYPE", path + ".exempt_income_for_rate")
    for ek, ev in sorted(ex.items()):
        _money(ev, "%s.exempt_income_for_rate.%s" % (path, ek), False, P)

    so = block["set_off"]
    _keys(so, ("applied", "carry_forward_out"), path + ".set_off")
    if not isinstance(so["applied"], dict) or not isinstance(so["carry_forward_out"], dict):
        _fail("INVALID_TYPE", path + ".set_off")
    for sk, sv in sorted(so["applied"].items()):
        _money(sv, "%s.set_off.applied.%s" % (path, sk), False, P)
    for sk, sv in sorted(so["carry_forward_out"].items()):
        _money(sv, "%s.set_off.carry_forward_out.%s" % (path, sk), False, P)
    if any(amt < ZERO for amt in (hp_net, bus_net, spec_net)) and len(so["applied"]) > 0:
        _fail("SET_OFF_AMBIGUOUS", path + ".set_off.applied")

    return {
        "heads": {
            "salary": {"net": heads_in["salary"]["net"]},
            "house_property": {"net": heads_in["house_property"]["net"]},
            "business_profession": {
                "net": heads_in["business_profession"]["net"],
                "speculative_net": heads_in["business_profession"]["speculative_net"],
            },
            "capital_gains": cg_map,
            "other_sources": {
                "normal": heads_in["other_sources"]["normal_rate"],
                "special": os_spec_map,
            },
        },
        "set_off": {"applied": [], "carry_forward_out": []},
    }


def _to_ici_0_1_block(orig_block, a6_part, steps_for_reg):
    out = copy.deepcopy(orig_block)
    ah = a6_part["heads"]
    out["heads"]["salary"]["net"] = ah["salary"]["net"]
    out["heads"]["house_property"]["net"] = ah["house_property"]["net"]
    out["heads"]["business_profession"]["net"] = ah["business_profession"]["net"]
    out["heads"]["business_profession"]["speculative_net"] = ah["business_profession"]["speculative_net"]
    out["heads"]["other_sources"]["normal_rate"] = ah["other_sources"]["normal"]

    for item in out["heads"]["capital_gains"]["special"]:
        item["amount"] = ah["capital_gains"][item["bucket"]]
    for item in out["heads"]["other_sources"]["special"]:
        item["amount"] = ah["other_sources"]["special"][item["bucket"]]

    applied_dict = dict(orig_block["set_off"]["applied"])
    run_applied = {}
    for a in a6_part["set_off"]["applied"]:
        head_name = a["to"].split(".")[0].upper()
        key = "%s_AGAINST_%s" % (a["loss"], head_name)
        run_applied[key] = run_applied.get(key, ZERO) + Decimal(a["amount"])
    for key, total_amt in run_applied.items():
        applied_dict[key] = _fmt(total_amt)

    cf_dict = dict(orig_block["set_off"]["carry_forward_out"])
    has_hp_step = any(s.get("step") == "INTER_HEAD" and Decimal(s.get("hp_loss_total", "0.00")) > ZERO for s in steps_for_reg)
    if has_hp_step and "HP_LOSS" not in cf_dict:
        cf_dict["HP_LOSS"] = "0.00"
    for c in a6_part["set_off"]["carry_forward_out"]:
        cf_dict[c["kind"]] = c["amount"]

    out["set_off"] = {"applied": applied_dict, "carry_forward_out": cf_dict}
    return out


def _run_ici_0_1(request, P):
    _keys(request, ("ici",), "", optional=("ici", "cg_loss_remaining", "options"))
    doc = request["ici"]
    _plain(doc, "ici")
    has_single = "regime" in doc
    has_dual = "by_regime" in doc
    if has_single and has_dual:
        _fail("REGIME_CONFLICT", "ici.regime")
    if has_single:
        _keys(doc, ("ici_version", "period", "taxpayer", "regime", "heads", "set_off", "deductions", "exempt_income_for_rate", "credits"), "ici")
        kind = "SINGLE"
    elif has_dual:
        _keys(doc, ("ici_version", "period", "taxpayer", "by_regime", "credits"), "ici")
        kind = "DUAL"
    else:
        _fail("MISSING_FIELD", "ici.regime")

    if not isinstance(doc["credits"], dict):
        _fail("INVALID_TYPE", "ici.credits")
    for ck, cv in sorted(doc["credits"].items()):
        _money(cv, "ici.credits.%s" % ck, False, P)

    p_obj = doc["period"]
    _keys(p_obj, ("act", "income_fy", "assessment_year", "tax_year"), "ici.period")
    if p_obj["act"] != "ITA_1961":
        _fail("ACT_MISMATCH", "ici.period.act")
    expected_fy = P["period"][2:] if isinstance(P["period"], str) and P["period"].startswith("FY") else P["period"]
    if p_obj["income_fy"] != expected_fy:
        _fail("PERIOD_MISMATCH", "ici.period.income_fy")

    a6_doc = {
        "ici_version": P["ici_version"],
        "act": P["act"],
        "period": P["period"],
        "kind": kind,
        "taxpayer": doc["taxpayer"],
    }
    if kind == "SINGLE":
        a6_doc["regime"] = doc["regime"]
        part = _extract_ici_0_1_block(doc, "ici", P)
        a6_doc["heads"] = part["heads"]
        a6_doc["set_off"] = part["set_off"]
    else:
        if not isinstance(doc["by_regime"], dict):
            _fail("INVALID_TYPE", "ici.by_regime")
        _keys(doc["by_regime"], ("NEW", "OLD"), "ici.by_regime")
        a6_doc["by_regime"] = {
            "NEW": _extract_ici_0_1_block(doc["by_regime"]["NEW"], "ici.by_regime.NEW", P),
            "OLD": _extract_ici_0_1_block(doc["by_regime"]["OLD"], "ici.by_regime.OLD", P),
        }

    mapped_req = {"ici": a6_doc}
    for k in ("cg_loss_remaining", "options"):
        if k in request:
            mapped_req[k] = request[k]

    env = _compute(mapped_req, P)
    if env["status"] != "CALCULATED_UNAPPROVED":
        return env

    steps = env["workings"]["steps"]

    def _to_ici_doc(a6_variant):
        out_doc = copy.deepcopy(doc)
        if kind == "SINGLE":
            reg = doc["regime"]
            reg_steps = [s for s in steps if s.get("regime") == reg]
            updated = _to_ici_0_1_block(out_doc, a6_variant, reg_steps)
            out_doc["heads"] = updated["heads"]
            out_doc["set_off"] = updated["set_off"]
        else:
            for reg in ("NEW", "OLD"):
                reg_steps = [s for s in steps if s.get("regime") == reg]
                out_doc["by_regime"][reg] = _to_ici_0_1_block(out_doc["by_regime"][reg], a6_variant["by_regime"][reg], reg_steps)
        return out_doc

    env["results"]["document"] = _to_ici_doc(env["results"]["document"])
    if env["workings"].get("alternative_document") is not None:
        env["workings"]["alternative_document"] = _to_ici_doc(env["workings"]["alternative_document"])
    return env


def run(request, params=None):
    """Never raises: INPUT_REJECTED for bad input, INTERNAL_ERROR if the pack's own guards fire."""
    P = params or load_params()
    try:
        with localcontext(CTX):
            if isinstance(request, dict) and isinstance(request.get("ici"), dict) and request["ici"].get("ici_version") == "0.1":
                return _run_ici_0_1(request, P)
            return _compute(request, P)
    except InputError as exc:
        return _rejected(P, exc)
    except Exception as exc:  # noqa: BLE001 - a pack must never crash the pipeline
        err = {"code": "INTERNAL_ERROR", "path": "", "message_key": "setoff.err.INTERNAL_ERROR",
               "detail": {"type": type(exc).__name__}}
        return _envelope(P, "INTERNAL_ERROR", {"error": err})


def run_json(raw, params=None):
    P = params or load_params()
    try:
        if isinstance(raw, (bytes, bytearray)):
            if len(raw) > P["max_bytes"]:
                _fail("INPUT_TOO_LARGE")
            try:
                text = bytes(raw).decode("utf-8")
            except UnicodeDecodeError:
                _fail("INVALID_ENCODING")
        elif isinstance(raw, str):
            try:
                size = len(raw.encode("utf-8"))
            except UnicodeEncodeError:
                _fail("INVALID_ENCODING")
            if size > P["max_bytes"]:
                _fail("INPUT_TOO_LARGE")
            text = raw
        else:
            _fail("INVALID_TYPE")
        obj = _loads(text)
        code = _limits(obj, P)
        if code:
            _fail(code)
    except InputError as exc:
        return _rejected(P, exc)
    return run(obj, P)


if __name__ == "__main__":
    sys.stdout.write(json.dumps(run_json(sys.stdin.buffer.read()), indent=2, sort_keys=True) + "\n")
