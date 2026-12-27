"""WP A09 capital-gains family orchestrator hook (pure Python stdlib, Decimal only).

Chains LOTMATCH_FY2526 -> CG_FY2526, CG_PROPERTY_FY2526, ESOP_RSU_FY2526,
CG_EXEMPT_FY2526, BFCL_FY2526, and VDA_FY2526 in strict ADR-012 order without
mutating existing golden G01..G25 core pipeline outputs.
Status is always DRAFT_UNAPPROVED / CALCULATED_UNAPPROVED or SCOPE_BLOCKED.
"""
from __future__ import annotations

from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
RULEPACKS_DIR = REPO_ROOT / "rulepacks"

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
CG_BUCKETS = (
    "STCG_NORMAL",
    "STCG_111A",
    "LTCG_112_INDEXED_OPTION",
    "LTCG_112_NO_INDEX",
    "LTCG_112A",
)
VDA_BUCKET = "VDA_115BBH"
ALL_CLAIMS_FALSE = {
    "approved": False,
    "filing_ready": False,
    "ca_reviewed": False,
    "production_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "public_release_authorized": False,
}

_MOD_CACHE: dict[str, Any] = {}


def _load_pack(pack_id: str) -> Any:
    cached = _MOD_CACHE.get(pack_id)
    if cached is not None:
        return cached
    mod_name = f"taxdesk_cg_hook_{pack_id.lower()}"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        _MOD_CACHE[pack_id] = existing
        return existing
    path = RULEPACKS_DIR / pack_id / "reference_model.py"
    spec = importlib.util.spec_from_file_location(mod_name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    _MOD_CACHE[pack_id] = mod
    return mod


def _fmt(val: Decimal) -> str:
    return f"{val.quantize(CENT):.2f}"


def _d(val: Any) -> Decimal:
    return Decimal(str(val or "0.00"))


def _blocked(
    reasons: list[dict[str, str]],
    stages: dict[str, Any],
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "draft_only": True,
        "status": "SCOPE_BLOCKED",
        "pack_family": "CAPITAL_GAINS_FY2526",
        "blocking_reasons": reasons,
        "stages": stages,
        "warnings": warnings,
        "order_dependent": any(
            isinstance(w, dict) and w.get("code") == "ORDER_DEPENDENT" for w in warnings
        ),
        "ici_capital_gains": {"normal_rate": "0.00", "special": []},
        "carry_forward_out": {"STCL": "0.00", "LTCL": "0.00"},
        "salary_perquisite_add": "0.00",
        "tds_194s_credit": "0.00",
        "claims": dict(ALL_CLAIMS_FALSE),
    }


def _add_bucket_map(target: dict[str, Decimal], src: dict[str, Any]) -> None:
    if "normal_rate" in src:
        target["STCG_NORMAL"] += _d(src.get("normal_rate"))
    for item in src.get("special") or []:
        if isinstance(item, dict) and item.get("bucket") in target:
            target[item["bucket"]] += _d(item.get("amount"))


def _extract_reasons(env: dict[str, Any], pack_id: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for err in env.get("errors") or env.get("blocking_reasons") or []:
        if isinstance(err, dict):
            out.append(
                {
                    "pack": pack_id,
                    "code": str(err.get("code") or "SCOPE_BLOCKED"),
                    "message": str(err.get("message") or ""),
                }
            )
        else:
            out.append({"pack": pack_id, "code": str(err), "message": ""})
    if not out:
        out.append({"pack": pack_id, "code": "SCOPE_BLOCKED", "message": f"{pack_id} blocked"})
    return out


def _clean_stage_warnings(env: dict[str, Any], pack_id: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for w in env.get("warnings") or []:
        if isinstance(w, dict):
            item = dict(w)
            item.setdefault("pack", pack_id)
            out.append(item)
        else:
            out.append({"pack": pack_id, "code": str(w), "message": ""})
    return out


def _merge_buckets_into_v11(
    buckets: dict[str, Decimal],
    vda_amount: Decimal,
) -> dict[str, Any]:
    special: list[dict[str, str]] = []
    for b in ("STCG_111A", "LTCG_112A", "LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX"):
        if buckets[b] > ZERO:
            special.append({"bucket": b, "amount": _fmt(buckets[b])})
    # s.115BBH: VDA income is strictly isolated in its own special bucket.
    if vda_amount > ZERO:
        special.append({"bucket": VDA_BUCKET, "amount": _fmt(vda_amount)})
    return {
        "normal_rate": _fmt(max(ZERO, buckets["STCG_NORMAL"])),
        "special": special,
    }


def run_capital_gains_family(
    return_input: dict[str, Any],
    cg_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute applicable CG-family packs in ADR-012 order; fail closed on missing/deferred facts."""
    ctx = cg_context or {}
    screening = return_input.get("screening") or {}
    period_obj = return_input.get("period") or {}
    fy_raw = period_obj.get("income_fy", "2025-26")
    period_str = fy_raw if str(fy_raw).startswith("FY") else f"FY{fy_raw}"
    act_str = period_obj.get("act", "ITA_1961")
    tp = return_input.get("taxpayer") or {}
    taxpayer_blk = {
        "type": tp.get("type", "INDIVIDUAL"),
        "residency": tp.get("residency", "ROR"),
    }

    stages: dict[str, Any] = {}
    warnings: list[dict[str, Any]] = []
    reasons: list[dict[str, str]] = []

    has_lotmatch = ctx.get("lotmatch") is not None
    has_cg_rows = ctx.get("cg_rows") is not None
    has_property = ctx.get("properties") is not None
    has_esop = ctx.get("esop_rsu") is not None
    has_exempt = ctx.get("exemptions") is not None
    has_bfcl = ctx.get("brought_forward_losses") is not None
    has_vda = ctx.get("vda") is not None

    # Fail closed on s.192(1C) eligible startup ESOP tax deferral (never approximate).
    if screening.get("deferred_esop_tax") is True:
        reasons.append(
            {
                "pack": "ESOP_RSU_FY2526",
                "code": "STARTUP_DEFERRAL_NOT_MODELLED",
                "message": "Eligible startup ESOP tax deferral u/s 192(1C) is outside automated scope.",
            }
        )
        return _blocked(reasons, stages, warnings)

    # Fail closed when screening flags CG/VDA/BFCL without itemized schedules (H15).
    if screening.get("capital_gains") is True and not (has_lotmatch or has_cg_rows or has_property or has_esop):
        reasons.append(
            {
                "pack": "CAPITAL_GAINS_FY2526",
                "code": "CAPITAL_GAINS_DETAILS_MISSING",
                "message": "screening.capital_gains is true without itemized lot, row, property, or ESOP schedule.",
            }
        )
        return _blocked(reasons, stages, warnings)

    if screening.get("vda_income") is True and not has_vda:
        reasons.append(
            {
                "pack": "VDA_FY2526",
                "code": "VDA_LEDGER_MISSING",
                "message": "screening.vda_income is true without itemized VDA transfer ledger.",
            }
        )
        return _blocked(reasons, stages, warnings)

    if screening.get("brought_forward_losses") is True and not has_bfcl:
        reasons.append(
            {
                "pack": "BFCL_FY2526",
                "code": "BFCL_SCHEDULE_MISSING",
                "message": "screening.brought_forward_losses is true without prior-AY loss schedule.",
            }
        )
        return _blocked(reasons, stages, warnings)

    buckets: dict[str, Decimal] = {b: ZERO for b in CG_BUCKETS}
    cf_stcl = ZERO
    cf_ltcl = ZERO
    salary_perq_add = ZERO
    tds_194s = ZERO
    vda_gain = ZERO

    # 1. LOTMATCH_FY2526 -> CG_FY2526
    lotmatch_cg_rows: list[dict[str, Any]] = []
    if has_lotmatch:
        lm_mod = _load_pack("LOTMATCH_FY2526")
        lm_in = dict(ctx["lotmatch"])
        lm_in.setdefault("period", period_str)
        lm_in.setdefault("act", act_str)
        lm_res = lm_mod.run(lm_in)
        stages["LOTMATCH_FY2526"] = lm_res
        warnings.extend(_clean_stage_warnings(lm_res, "LOTMATCH_FY2526"))
        if lm_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_reasons(lm_res, "LOTMATCH_FY2526"), stages, warnings)
        cg_mod = _load_pack("CG_FY2526")
        lm_cg_in = cg_mod.from_lotmatch_result(
            lm_res,
            stt_paid=bool(ctx.get("lotmatch_stt_paid", True)),
            stt_paid_on_acquisition=ctx.get("lotmatch_stt_paid_on_acquisition"),
        )
        lotmatch_cg_rows = list(lm_cg_in.get("rows") or [])

    # 2. CG_FY2526 (lotmatch-derived rows + explicit cg_rows)
    if has_cg_rows or lotmatch_cg_rows:
        cg_mod = _load_pack("CG_FY2526")
        if has_cg_rows:
            cg_in = dict(ctx["cg_rows"])
            cg_in["rows"] = lotmatch_cg_rows + list(cg_in.get("rows") or [])
        else:
            cg_in = {"period": period_str, "act": act_str, "rows": lotmatch_cg_rows}
        cg_in.setdefault("period", period_str)
        cg_in.setdefault("act", act_str)
        cg_res = cg_mod.run(cg_in)
        stages["CG_FY2526"] = cg_res
        warnings.extend(_clean_stage_warnings(cg_res, "CG_FY2526"))
        if cg_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_reasons(cg_res, "CG_FY2526"), stages, warnings)
        res = cg_res["results"]
        _add_bucket_map(buckets, res.get("ici_capital_gains") or {})
        cf = res.get("carried_forward_loss") or {}
        cf_stcl += _d(cf.get("STCL"))
        cf_ltcl += _d(cf.get("LTCL"))

    # 3. CG_PROPERTY_FY2526
    if has_property:
        prop_mod = _load_pack("CG_PROPERTY_FY2526")
        prop_in = dict(ctx["properties"])
        prop_in.setdefault("period", period_str)
        prop_in.setdefault("act", act_str)
        prop_in.setdefault("residency", taxpayer_blk["residency"])
        prop_res = prop_mod.run(prop_in)
        stages["CG_PROPERTY_FY2526"] = prop_res
        warnings.extend(_clean_stage_warnings(prop_res, "CG_PROPERTY_FY2526"))
        if prop_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_reasons(prop_res, "CG_PROPERTY_FY2526"), stages, warnings)
        res = prop_res["results"]
        _add_bucket_map(buckets, res.get("ici_capital_gains") or {})
        cf = res.get("carried_forward_loss") or {}
        cf_stcl += _d(cf.get("STCL"))
        cf_ltcl += _d(cf.get("LTCL"))

    # 4. ESOP_RSU_FY2526
    if has_esop:
        esop_mod = _load_pack("ESOP_RSU_FY2526")
        esop_in = dict(ctx["esop_rsu"])
        esop_in.setdefault("period", period_str)
        esop_in.setdefault("act", act_str)
        esop_in.setdefault("taxpayer", taxpayer_blk)
        esop_res = esop_mod.run(esop_in)
        stages["ESOP_RSU_FY2526"] = esop_res
        warnings.extend(_clean_stage_warnings(esop_res, "ESOP_RSU_FY2526"))
        if esop_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_reasons(esop_res, "ESOP_RSU_FY2526"), stages, warnings)
        res = esop_res["results"]
        salary_perq_add += _d(res.get("perquisite_taxable"))
        cg_blk = res.get("capital_gains") or {}
        esop_buckets = cg_blk.get("buckets") or {}
        for b in ("STCG_NORMAL", "STCG_111A", "LTCG_112_NO_INDEX", "LTCG_112A"):
            buckets[b] += _d(esop_buckets.get(b))
        lr = cg_blk.get("loss_remaining") or {}
        cf_stcl += _d(lr.get("STCL"))
        cf_ltcl += _d(lr.get("LTCL"))

    # 5. CG_EXEMPT_FY2526 (ss. 54, 54B, 54EC, 54F reinvestment caps)
    if has_exempt:
        ex_mod = _load_pack("CG_EXEMPT_FY2526")
        ex_in = dict(ctx["exemptions"])
        ex_in.setdefault("period", period_str)
        ex_in.setdefault("act", act_str)
        ex_in.setdefault("taxpayer", taxpayer_blk)
        if "buckets" not in ex_in:
            ex_in["buckets"] = {b: _fmt(buckets[b]) for b in CG_BUCKETS if buckets[b] > ZERO}
        ex_res = ex_mod.run(ex_in)
        stages["CG_EXEMPT_FY2526"] = ex_res
        warnings.extend(_clean_stage_warnings(ex_res, "CG_EXEMPT_FY2526"))
        if ex_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_reasons(ex_res, "CG_EXEMPT_FY2526"), stages, warnings)
        rem = (ex_res["results"].get("remaining_taxable_by_bucket") or {})
        for b in CG_BUCKETS:
            if b in ex_in["buckets"]:
                buckets[b] = _d(rem.get(b))

    # 6. BFCL_FY2526 (s.74 brought-forward losses; NEVER touches VDA_115BBH)
    if has_bfcl:
        bf_mod = _load_pack("BFCL_FY2526")
        bf_in = dict(ctx["brought_forward_losses"])
        bf_in.setdefault("period", period_str)
        bf_in.setdefault("act", act_str)
        bf_in.setdefault("taxpayer", taxpayer_blk)
        if "current_year_gains" not in bf_in:
            bf_in["current_year_gains"] = {b: _fmt(buckets[b]) for b in CG_BUCKETS if buckets[b] > ZERO}
        bf_res = bf_mod.run(bf_in)
        stages["BFCL_FY2526"] = bf_res
        warnings.extend(_clean_stage_warnings(bf_res, "BFCL_FY2526"))
        if bf_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_reasons(bf_res, "BFCL_FY2526"), stages, warnings)
        after = bf_res["results"].get("after_set_off") or {}
        for b in CG_BUCKETS:
            buckets[b] = _d(after.get(b))
        totals = bf_res["results"].get("totals") or {}
        cf_stcl = _d(totals.get("carry_forward_stcl_total", _fmt(cf_stcl)))
        cf_ltcl = _d(totals.get("carry_forward_ltcl_total", _fmt(cf_ltcl)))

    # 7. VDA_FY2526 (s.115BBH flat 30%, strictly isolated from all capital losses)
    if has_vda:
        vda_mod = _load_pack("VDA_FY2526")
        vda_in = dict(ctx["vda"])
        vda_in.setdefault("period", period_str)
        vda_in.setdefault("act", act_str)
        vda_in.setdefault("taxpayer", taxpayer_blk)
        vda_res = vda_mod.run(vda_in)
        stages["VDA_FY2526"] = vda_res
        warnings.extend(_clean_stage_warnings(vda_res, "VDA_FY2526"))
        if vda_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_reasons(vda_res, "VDA_FY2526"), stages, warnings)
        vda_gain = _d((vda_res["results"].get("buckets") or {}).get(VDA_BUCKET))
        tds_194s = _d((vda_res["results"].get("credits") or {}).get("tds_194s_total"))

    return {
        "draft_only": True,
        "status": "CALCULATED_UNAPPROVED",
        "pack_family": "CAPITAL_GAINS_FY2526",
        "stages": stages,
        "warnings": warnings,
        "order_dependent": any(
            isinstance(w, dict) and w.get("code") == "ORDER_DEPENDENT" for w in warnings
        ),
        "ici_capital_gains": _merge_buckets_into_v11(buckets, vda_gain),
        "carry_forward_out": {"STCL": _fmt(cf_stcl), "LTCL": _fmt(cf_ltcl)},
        "salary_perquisite_add": _fmt(salary_perq_add),
        "tds_194s_credit": _fmt(tds_194s),
        "claims": dict(ALL_CLAIMS_FALSE),
    }
