"""In-memory mutation suite for TRADER_FY2526 (parameter and code mutants)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
from typing import Any, Callable


PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
sys.path.insert(0, str(PACK_DIR))
import reference_model as model  # noqa: E402


ROR = {"taxpayer_type": "INDIVIDUAL", "residency": "ROR"}
HUF = {"taxpayer_type": "HUF", "residency": "ROR"}

PROBES: list[tuple[str, dict[str, Any], str, dict[str, Any]]] = [
    ("T_SEPARATE_BUCKETS", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "100000.00"}], "intraday_equity_trades": [{"id": "E1", "pnl": "-40000.00"}]}, "CALCULATED_UNAPPROVED", {"business_net": "100000.00", "speculative_net": "-40000.00", "total_turnover": "140000.00"}),
    ("T_FNO_ABS_LOSS_TO", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "200000.00"}, {"id": "F2", "instrument": "FUTURES", "pnl": "-350000.00"}]}, "CALCULATED_UNAPPROVED", {"business_net": "-150000.00", "total_turnover": "550000.00"}),
    ("T_1CR_EXACT_NO_AUD", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "10000000.00"}], "cash_receipts_exceed_5pct": True}, "CALCULATED_UNAPPROVED", {"tax_audit_44ab_required": False}),
    ("T_1CR_PLUS_AUD", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "10000000.01"}], "cash_receipts_exceed_5pct": True}, "CALCULATED_UNAPPROVED", {"tax_audit_44ab_required": True}),
    ("T_10CR_EXACT_NO_AUD", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "100000000.00"}]}, "CALCULATED_UNAPPROVED", {"tax_audit_44ab_required": False}),
    ("T_10CR_PLUS_AUD", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "100000000.01"}]}, "CALCULATED_UNAPPROVED", {"tax_audit_44ab_required": True}),
    ("T_RD01_OPT", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "O1", "instrument": "OPTIONS", "pnl": "5000000.00", "option_sale_premium": "96000000.00"}]}, "CALCULATED_UNAPPROVED", {"total_turnover": "5000000.00", "tax_audit_44ab_required": False, "order_dependent": True, "alternative_turnover": "101000000.00"}),
    ("T_RD02_OH", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "300000.00"}], "intraday_equity_trades": [{"id": "E1", "pnl": "100000.00"}], "expenses": {"common_overhead": "10000.00"}}, "CALCULATED_UNAPPROVED", {"business_net": "292500.00", "speculative_net": "97500.00", "order_dependent": True, "alternative_total": "295000.00"}),
    ("T_NEG_ZERO", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "-0.00"}]}, "SCOPE_BLOCKED", {"reason_codes": ["NEGATIVE_ZERO_FORBIDDEN"]}),
    ("T_OPT_FUT_BAD", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "1000.00", "option_sale_premium": "500.00"}]}, "SCOPE_BLOCKED", {"reason_codes": ["INCONSISTENT_TRADE_FIELD"]}),
    ("T_HUF_BAD", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": HUF, "fno_trades": []}, "SCOPE_BLOCKED", {"reason_codes": ["UNSUPPORTED_TAXPAYER_TYPE"]}),
    ("T_EXP_RESIDUAL", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "100.00"}], "intraday_equity_trades": [{"id": "E1", "pnl": "200.00"}], "expenses": {"common_overhead": "1.00"}}, "CALCULATED_UNAPPROVED", {"business_net": "99.67", "speculative_net": "199.33"}),
    ("T_EXP_HALF_UP", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "fno_trades": [{"id": "F1", "instrument": "FUTURES", "pnl": "100.00"}], "intraday_equity_trades": [{"id": "E1", "pnl": "100.00"}], "expenses": {"common_overhead": "0.01"}}, "CALCULATED_UNAPPROVED", {"business_net": "99.99", "speculative_net": "100.00"}),
]


def _check_all(fn: Callable[..., dict[str, Any]], params_doc: dict[str, Any]) -> bool:
    for _, inp, exp_st, exp_map in PROBES:
        out = fn(inp, params=params_doc)
        if out.get("status") != exp_st:
            return False
        if exp_st == "CALCULATED_UNAPPROVED":
            r = out["results"]
            for k, v in exp_map.items():
                if r.get(k) != v:
                    return False
        else:
            if out.get("reason_codes") != exp_map["reason_codes"]:
                return False
    return True


def _run_src_mutant(src_text: str, base_params: dict[str, Any]) -> bool:
    ns: dict[str, Any] = {"__file__": str(PACK_DIR / "reference_model.py"), "__name__": "mutant_trader"}
    exec(compile(src_text, "mutant_trader.py", "exec"), ns)
    return _check_all(ns["run"], base_params)


def main() -> int:
    base_params = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
    if not _check_all(model.run, base_params):
        print("MUTATION HARNESS ERROR: baseline failed")
        return 1
    base_src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    mutants: list[tuple[str, Callable[[], bool]]] = []

    def add_param(mid: str, pid: str, val: Any) -> None:
        def _f() -> bool:
            p = copy.deepcopy(base_params)
            p["parameters"][pid]["value"] = val
            return not _check_all(model.run, p)
        mutants.append((mid, _f))

    add_param("M01_STD_LIMIT_LOW", "L_44AB_TURNOVER_STD", "5000000.00")
    add_param("M02_STD_LIMIT_HIGH", "L_44AB_TURNOVER_STD", "20000000.00")
    add_param("M03_DIG_LIMIT_LOW", "L_44AB_TURNOVER_DIGITAL", "50000000.00")
    add_param("M04_DIG_LIMIT_HIGH", "L_44AB_TURNOVER_DIGITAL", "200000000.00")
    add_param("M05_SPEC_SEP_FALSE", "L_SPECULATIVE_SEPARATE", False)
    add_param("M06_RD01_DEFAULT_PREM", "RD-TRAD-01", "ABS_PNL_PLUS_SALE_PREMIUM")
    add_param("M07_RD02_DEFAULT_EQ", "RD-TRAD-02", "EQUAL_SPLIT")
    add_param("M08_ALLOW_HUF", "P_ALLOWED_TAXPAYER_TYPES", ["INDIVIDUAL", "HUF"])
    add_param("M09_PERIOD_2425", "P_EXPECTED_PERIOD", "FY2024-25")

    replacements = [
        ("M10_FNO_SIGNED_TO", "fno_turnover += abs(pnl)", "fno_turnover += pnl"),
        ("M11_INTRA_SIGNED_TO", "intra_turnover += abs(pnl)", "intra_turnover += pnl"),
        ("M12_AUDIT_GT_TO_GTE", "audit_req = total_turnover > audit_limit", "audit_req = total_turnover >= audit_limit"),
        ("M13_AUDIT_NEVER", "audit_req = total_turnover > audit_limit", "audit_req = False"),
        ("M14_AGGREGATE_SPEC", "fno_net = fno_gross_pnl - fno_exp", "fno_net = fno_gross_pnl + intra_gross_pnl - fno_exp"),
        ("M15_DROP_FNO_EXP", "fno_exp = parsed[\"fno_direct\"] + fno_common", "fno_exp = parsed[\"fno_direct\"]"),
        ("M16_DROP_INTRA_EXP", "intra_exp = parsed[\"intraday_direct\"] + intra_common", "intra_exp = parsed[\"intraday_direct\"]"),
        ("M17_EQUAL_NO_REMAINDER", "intra_common = common - fno_common", "intra_common = fno_common"),
        ("M18_SWAP_44AB_LIMITS", "audit_limit = parsed[\"44ab_std\"] if parsed[\"cash_exceeds_5pct\"] else parsed[\"44ab_dig\"]", "audit_limit = parsed[\"44ab_dig\"] if parsed[\"cash_exceeds_5pct\"] else parsed[\"44ab_std\"]"),
        ("M19_NEG_ZERO_ALLOWED", "if value == \"-0.00\":\n        raise TraderError(\"NEGATIVE_ZERO_FORBIDDEN\", f\"{field} must not be '-0.00'.\")", "if False:\n        pass"),
        ("M20_OPT_ON_FUT_ALLOWED", "if inst != \"OPTIONS\":\n                raise TraderError(\"INCONSISTENT_TRADE_FIELD\", \"option_sale_premium only valid on OPTIONS.\")", "if False:\n                pass"),
        ("M21_RD01_ALWAYS_ZERO", "if tr[\"instrument\"] == \"OPTIONS\" and rd01 == \"ABS_PNL_PLUS_SALE_PREMIUM\":", "if False:"),
        ("M22_RD02_NO_ORDER_DEP", "if out_02[\"business_net\"] != primary[\"business_net\"] or out_02[\"speculative_net\"] != primary[\"speculative_net\"]:", "if False:"),
        ("M23_RD01_NO_ORDER_DEP", "if out_01[\"total_turnover\"] != primary[\"total_turnover\"] or out_01[\"audit_required\"] != primary[\"audit_required\"]:", "if False:"),
        ("M24_ROUND_FLOOR", "paise = (2 * num + den) // (2 * den)", "paise = num // den"),
        ("M25_ROUND_CEIL", "paise = (2 * num + den) // (2 * den)", "paise = (num + den - 1) // den"),
        ("M26_IGNORE_FNO_LOSS", "fno_gross_pnl += pnl", "fno_gross_pnl += max(Decimal(\"0.00\"), pnl)"),
        ("M27_IGNORE_INTRA_LOSS", "intra_gross_pnl += pnl", "intra_gross_pnl += max(Decimal(\"0.00\"), pnl)"),
        ("M28_MISSING_FNO_EXP_SUB", "spec_net = intra_gross_pnl - intra_exp", "spec_net = intra_gross_pnl + intra_exp"),
    ]
    for mid, old, new in replacements:
        def _mk(old_s: str = old, new_s: str = new) -> Callable[[], bool]:
            def _fn() -> bool:
                assert old_s in base_src, f"Target missing: {old_s!r}"
                return not _run_src_mutant(base_src.replace(old_s, new_s, 1), base_params)
            return _fn
        mutants.append((mid, _mk()))

    killed = 0
    survivors: list[str] = []
    for mid, fn in mutants:
        if fn():
            killed += 1
        else:
            survivors.append(mid)
    print(f"MUTATION REPORT (TRADER_FY2526): planted={len(mutants)}, killed={killed}, survivors={len(survivors)}")
    if survivors:
        print("SURVIVORS:", ", ".join(survivors))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
