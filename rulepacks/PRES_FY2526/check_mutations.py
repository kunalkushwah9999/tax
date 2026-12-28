"""In-memory mutation suite for PRES_FY2526 (parameter and code mutants)."""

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
RNOR = {"taxpayer_type": "INDIVIDUAL", "residency": "RNOR"}
NR = {"taxpayer_type": "INDIVIDUAL", "residency": "NON_RESIDENT"}

PROBE_VECTORS: list[tuple[str, dict[str, Any], str, dict[str, Any]]] = [
    ("P_44AD_DIG", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "1000000.00", "cash_receipts": "0.00"}, "CALCULATED_UNAPPROVED", {"business_net": "60000.00"}),
    ("P_44AD_CASH", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "0.00", "cash_receipts": "1000000.00"}, "CALCULATED_UNAPPROVED", {"business_net": "80000.00"}),
    ("P_44AD_2CR_EXACT", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "0.00", "cash_receipts": "20000000.00"}, "CALCULATED_UNAPPROVED", {"business_net": "1600000.00"}),
    ("P_44AD_OVER_2CR_CASH", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "18000000.00", "cash_receipts": "2000000.01"}, "SCOPE_BLOCKED", {"reason_codes": ["TURNOVER_ABOVE_LIMIT"]}),
    ("P_44AD_3CR_5PCT", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "28500000.00", "cash_receipts": "1500000.00"}, "CALCULATED_UNAPPROVED", {"business_net": "1830000.00"}),
    ("P_44AD_OVER_5PCT_25M", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "23749999.99", "cash_receipts": "1250000.01"}, "SCOPE_BLOCKED", {"reason_codes": ["TURNOVER_ABOVE_LIMIT"]}),
    ("P_44AD_LOW_DECL", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "1000000.00", "cash_receipts": "0.00", "declared_profit": "59999.99"}, "SCOPE_BLOCKED", {"reason_codes": ["PRESUMPTIVE_EXIT_NOT_MODELLED"]}),
    ("P_44AD_OPTOUT", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "1000000.00", "cash_receipts": "0.00", "opt_out": True}, "SCOPE_BLOCKED", {"reason_codes": ["PRESUMPTIVE_EXIT_NOT_MODELLED"]}),
    ("P_44AD_EXCLUDED", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "1000000.00", "cash_receipts": "0.00", "excluded_business_44ad_6": True}, "SCOPE_BLOCKED", {"reason_codes": ["INELIGIBLE_44AD_BUSINESS"]}),
    ("P_44ADA_50L_RNOR", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": RNOR, "scheme": "44ADA", "digital_receipts": "4000000.00", "cash_receipts": "1000000.00"}, "CALCULATED_UNAPPROVED", {"business_net": "2500000.00", "itr_form_hint": "ITR-3"}),
    ("P_44ADA_75L_EXACT", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44ADA", "digital_receipts": "7125000.00", "cash_receipts": "375000.00"}, "CALCULATED_UNAPPROVED", {"business_net": "3750000.00"}),
    ("P_44ADA_NR_BLOCKED", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": NR, "scheme": "44ADA", "digital_receipts": "1000000.00", "cash_receipts": "0.00"}, "SCOPE_BLOCKED", {"reason_codes": ["NON_RESIDENT_INELIGIBLE_PRESUMPTIVE"]}),
    ("P_44AE_LIGHT_5M", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AE", "vehicles": [{"id": "V1", "vehicle_kind": "LIGHT", "months_owned": 5}]}, "CALCULATED_UNAPPROVED", {"business_net": "37500.00"}),
    ("P_44AE_12MT_BND", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AE", "vehicles": [{"id": "L12", "vehicle_kind": "LIGHT", "gross_vehicle_weight_tons": "12.00", "months_owned": 12}, {"id": "H12", "vehicle_kind": "HEAVY", "gross_vehicle_weight_tons": "12.01", "months_owned": 10}]}, "CALCULATED_UNAPPROVED", {"business_net": "210100.00", "order_dependent": True}),
    ("P_44AE_10_CARS", {"period": "FY2025-26", "act": "ITA_1961", "regime": "DUAL", "taxpayer": ROR, "scheme": "44AE", "vehicles": [{"id": f"C{i}", "vehicle_kind": "LIGHT", "months_owned": 1} for i in range(1, 11)]}, "CALCULATED_UNAPPROVED", {"business_net": "75000.00"}),
    ("P_44AE_HEAVY_12_BAD", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AE", "vehicles": [{"id": "H0", "vehicle_kind": "HEAVY", "gross_vehicle_weight_tons": "12.00", "months_owned": 1}]}, "SCOPE_BLOCKED", {"reason_codes": ["INCONSISTENT_VEHICLE_WEIGHT"]}),
    ("P_44AE_11_CARS", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AE", "vehicles": [{"id": "C1", "vehicle_kind": "LIGHT", "months_owned": 6}], "max_vehicles_owned_during_year": 11}, "SCOPE_BLOCKED", {"reason_codes": ["TURNOVER_ABOVE_LIMIT"]}),
    ("P_RD01_SUBPAISA", {"period": "FY2025-26", "act": "ITA_1961", "regime": "NEW", "taxpayer": ROR, "scheme": "44AD", "digital_receipts": "100.05", "cash_receipts": "0.00"}, "CALCULATED_UNAPPROVED", {"business_net": "6.00", "order_dependent": True, "alternative_total": "6.01"}),
]


def _run_probes(params_doc: dict[str, Any]) -> bool:
    for _, inp, exp_st, exp_map in PROBE_VECTORS:
        out = model.run(inp, params=params_doc)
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
    ns: dict[str, Any] = {"__file__": str(PACK_DIR / "reference_model.py"), "__name__": "mutant_pres"}
    exec(compile(src_text, "mutant_pres.py", "exec"), ns)
    for _, inp, exp_st, exp_map in PROBE_VECTORS:
        out = ns["run"](inp, params=base_params)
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


def main() -> int:
    base_params = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
    if not _run_probes(base_params):
        print("MUTATION HARNESS ERROR: baseline probes failed!")
        return 1

    base_src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    mutants: list[tuple[str, Callable[[], bool]]] = []

    def add_param_mut(mid: str, pid: str, new_val: Any) -> None:
        def _fn() -> bool:
            p = copy.deepcopy(base_params)
            p["parameters"][pid]["value"] = new_val
            return not _run_probes(p)
        mutants.append((mid, _fn))

    add_param_mut("M01_44AD_DIG_RATE_08", "L_44AD_DIGITAL_RATE", "0.08")
    add_param_mut("M02_44AD_CASH_RATE_06", "L_44AD_CASH_RATE", "0.06")
    add_param_mut("M03_44AD_STD_LIMIT_1CR", "L_44AD_MAX_TURNOVER_STD", "10000000.00")
    add_param_mut("M04_44AD_DIG_LIMIT_2CR", "L_44AD_MAX_TURNOVER_DIGITAL", "20000000.00")
    add_param_mut("M05_44ADA_RATE_08", "L_44ADA_RATE", "0.08")
    add_param_mut("M06_44ADA_STD_LIMIT_25L", "L_44ADA_MAX_RECEIPTS_STD", "2500000.00")
    add_param_mut("M07_44ADA_DIG_LIMIT_50L", "L_44ADA_MAX_RECEIPTS_DIGITAL", "5000000.00")
    add_param_mut("M08_44AE_MAX_CAR_9", "L_44AE_MAX_CARRIAGES", 9)
    add_param_mut("M09_44AE_MAX_CAR_11", "L_44AE_MAX_CARRIAGES", 11)
    add_param_mut("M10_44AE_HEAVY_RATE_750", "L_44AE_HEAVY_RATE_PER_TON_MONTH", "750.00")
    add_param_mut("M11_44AE_LIGHT_RATE_10000", "L_44AE_LIGHT_RATE_PER_MONTH", "10000.00")
    add_param_mut("M12_44AE_WEIGHT_THRESH_15", "L_44AE_HEAVY_WEIGHT_THRESHOLD_TONS", "15.00")
    add_param_mut("M13_CASH_SHARE_04", "L_CASH_SHARE_CEILING_RATE", "0.04")
    add_param_mut("M14_CASH_SHARE_06", "L_CASH_SHARE_CEILING_RATE", "0.06")
    add_param_mut("M15_ITR4_ALLOW_RNOR", "L_ITR4_RESIDENCIES", ["ROR", "RNOR"])
    add_param_mut("M16_RES_ALLOW_NR", "L_44AD_44ADA_RESIDENT_ONLY", ["ROR", "RNOR", "NON_RESIDENT"])
    add_param_mut("M17_RD01_DEFAULT_CEIL", "RD-PRES-01", "CEILING_PAISE")
    add_param_mut("M18_RD02_DEFAULT_CEIL", "RD-PRES-02", "CEIL_WHOLE_TON")

    src_replacements = [
        ("M19_CASH_LTE_TO_LT", "cash_share_frac <= p[\"cash_share_limit\"]", "cash_share_frac < p[\"cash_share_limit\"]"),
        ("M20_TURNOVER_GT_TO_GTE", "if total > ceiling:", "if total >= ceiling:"),
        ("M21_DECLARED_LT_FLOOR", "if declared_top is not None and declared_top < floor_dec:", "if False and declared_top is not None and declared_top < floor_dec:"),
        ("M22_44AD_SWAP_RATES", "Fraction(digital) * p[\"44ad_digital_rate\"] + Fraction(cash) * p[\"44ad_cash_rate\"]", "Fraction(digital) * p[\"44ad_cash_rate\"] + Fraction(cash) * p[\"44ad_digital_rate\"]"),
        ("M23_HEAVY_THRESH_GTE", "if gvw <= p_map[\"44ae_heavy_thresh\"]:", "if gvw < p_map[\"44ae_heavy_thresh\"]:"),
        ("M24_OPTOUT_BYPASSED", "if _parse_bool(doc.get(\"opt_out\", False), \"opt_out\") or _parse_bool(doc.get(\"opted_out_prior_5y\", False), \"opted_out_prior_5y\"):", "if False and _parse_bool(doc.get(\"opt_out\", False), \"opt_out\"):"),
        ("M25_EXCLUDED_44AD6_BYPASSED", "if scheme == \"44AD\":\n            raise PresumptiveError(\"INELIGIBLE_44AD_BUSINESS\", \"Business excluded under s.44AD(6) cannot use 44AD.\")", "if scheme == \"44AD\":\n            pass"),
        ("M26_44AE_CARRIAGES_GTE", "if max_owned > p[\"44ae_max_carriages\"]:", "if max_owned >= p[\"44ae_max_carriages\"]:"),
        ("M27_NO_WARNING_ORDER_DEP", "if out_01[\"net\"] != primary[\"net\"]:", "if False:"),
        ("M28_RNOR_ITR4_REGRESS", "itr_hint = \"ITR-4\" if parsed[\"residency\"] in parsed[\"itr4_residencies\"] else \"ITR-3\"", "itr_hint = \"ITR-4\""),
    ]
    for mid, old, new in src_replacements:
        def _mk(old_s: str = old, new_s: str = new) -> Callable[[], bool]:
            def _fn() -> bool:
                assert old_s in base_src, f"Target missing for mutation: {old_s!r}"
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

    print(f"MUTATION REPORT (PRES_FY2526): planted={len(mutants)}, killed={killed}, survivors={len(survivors)}")
    if survivors:
        print("SURVIVORS:", ", ".join(survivors))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
