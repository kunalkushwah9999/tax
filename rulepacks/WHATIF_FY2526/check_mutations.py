"""In-memory mutation suite for WHATIF_FY2526 (parameter and code mutants)."""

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


BASE_INP = {"regime": "NEW", "amount": "100.00", "sub": {"x": "50.00"}}


def _fake_compute(doc: dict[str, Any]) -> dict[str, Any]:
    amt = doc["amount"]
    reg = doc["regime"]
    if reg == "OLD":
        amt = str(max(0, int(amt.split(".")[0]) - 20)) + "." + amt.split(".")[1]
    return {
        "status": "CALCULATED_UNAPPROVED",
        "results": {"net_tax_payable": amt, "gross_tax_before_credits": "200.00", "regime": reg},
    }


def _fake_net_eq_gross(doc: dict[str, Any]) -> dict[str, Any]:
    sub_x = doc.get("sub", {}).get("x", "0.00") if isinstance(doc.get("sub"), dict) else "0.00"
    total = int(doc["amount"].split(".")[0]) + int(sub_x.split(".")[0])
    s = f"{total}.00"
    return {
        "status": "CALCULATED_UNAPPROVED",
        "results": {"net_tax_payable": s, "gross_tax_before_credits": s, "regime": doc["regime"]},
    }


PROBES: list[tuple[str, dict[str, Any], Callable[..., dict[str, Any]] | None, str, dict[str, Any]]] = [
    ("W_ID_AND_ADD", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [
        {"id": "ID", "kind": "IDENTITY", "changes": []},
        {"id": "A1", "kind": "INCOME_MOVE", "changes": [{"op": "ADD_MONEY", "path": ["amount"], "amount": "25.00"}]},
        {"id": "SET_OLD", "kind": "CUSTOM", "changes": [{"op": "SET", "path": ["regime"], "value": "OLD"}]},
    ]}, _fake_compute, "CALCULATED_UNAPPROVED", {"base": "100.00", "supp": False, "deltas": [("ID", "0.00"), ("A1", "25.00"), ("SET_OLD", "-20.00")]}),
    ("W_MOVE_AND_DELETE", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [
        {"id": "MV", "kind": "CUSTOM", "changes": [{"op": "MOVE_MONEY", "from_path": ["sub", "x"], "to_path": ["amount"], "amount": "20.00"}]},
        {"id": "DEL", "kind": "CUSTOM", "changes": [{"op": "DELETE", "path": ["sub"]}]},
    ]}, _fake_net_eq_gross, "CALCULATED_UNAPPROVED", {"base": "150.00", "supp": False, "deltas": [("MV", "0.00"), ("DEL", "-50.00")]}),
    ("W_BELATED_SUPP", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "BELATED", "base_input": BASE_INP, "scenarios": [
        {"id": "SW", "kind": "REGIME_SWITCH", "changes": [{"op": "SET", "path": ["regime"], "value": "OLD"}]},
        {"id": "ADD", "kind": "CUSTOM", "changes": [{"op": "ADD_MONEY", "path": ["amount"], "amount": "10.00"}]},
    ]}, _fake_compute, "CALCULATED_UNAPPROVED", {"base": "100.00", "supp": True, "deltas": [("SW", None), ("ADD", "10.00")]}),
    ("W_REVISED_RD02", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "REVISED", "original_return_timely": True, "base_input": BASE_INP, "scenarios": [
        {"id": "SW", "kind": "REGIME_SWITCH", "changes": [{"op": "SET", "path": ["regime"], "value": "OLD"}]},
    ]}, _fake_net_eq_gross, "CALCULATED_UNAPPROVED", {"base": "150.00", "supp": True, "order_dependent": True, "reading_warn": "RD-WHAT-02"}),
    ("W_CAP_10_OK", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [{"id": f"S{i}", "changes": []} for i in range(10)]}, _fake_compute, "CALCULATED_UNAPPROVED", {"base": "100.00"}),
    ("W_CAP_11_BLK", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [{"id": f"S{i}", "changes": []} for i in range(11)]}, _fake_compute, "SCOPE_BLOCKED", {"reason_codes": ["TOO_MANY_SCENARIOS"]}),
    ("W_RD01_METRIC", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [{"id": "A", "changes": [{"op": "ADD_MONEY", "path": ["amount"], "amount": "10.00"}]}]}, _fake_compute, "CALCULATED_UNAPPROVED", {"base": "100.00", "order_dependent": True, "alternative_total": "200.00"}),
    ("W_MOVE_SHORT", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [{"id": "BAD", "changes": [{"op": "MOVE_MONEY", "from_path": ["sub", "x"], "to_path": ["amount"], "amount": "50.01"}]}]}, _fake_compute, "SCOPE_BLOCKED", {"reason_codes": ["INSUFFICIENT_SOURCE_AMOUNT"]}),
    ("W_DUNDER_BAD", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [{"id": "BAD", "changes": [{"op": "SET", "path": ["__dict__"], "value": "x"}]}]}, _fake_compute, "SCOPE_BLOCKED", {"reason_codes": ["INVALID_PATCH_PATH"]}),
    ("W_PRECOMPUTED_ONLY", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [{"id": "S1", "changes": []}], "precomputed": {"base": {"net_tax_payable": "40.00"}, "by_scenario": {"S1": {"net_tax_payable": "35.00"}}}}, None, "CALCULATED_UNAPPROVED", {"base": "40.00", "deltas": [("S1", "-5.00")]}),
    ("W_NO_COMPUTE_BLK", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": []}, None, "SCOPE_BLOCKED", {"reason_codes": ["COMPUTE_CALLABLE_REQUIRED"]}),
    ("W_BAD_TIMELINESS", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "LATE_ISH", "base_input": BASE_INP, "scenarios": []}, _fake_compute, "SCOPE_BLOCKED", {"reason_codes": ["INVALID_FILING_TIMELINESS"]}),
    ("W_BAD_OP", {"period": "FY2025-26", "act": "ITA_1961", "filing_timeliness": "ON_TIME", "base_input": BASE_INP, "scenarios": [{"id": "BAD", "changes": [{"op": "NOP", "path": ["amount"]}]}]}, _fake_compute, "SCOPE_BLOCKED", {"reason_codes": ["INVALID_CHANGE_OP"]}),
]


def _check_all(fn: Callable[..., dict[str, Any]], params_doc: dict[str, Any]) -> bool:
    for _, inp, cfn, exp_st, exp in PROBES:
        try:
            out = fn(inp, compute=cfn, params=params_doc)
        except Exception:
            return False
        if out.get("status") != exp_st:
            return False
        if exp_st == "CALCULATED_UNAPPROVED":
            r = out["results"]
            if r["advisory_label"] != "DRAFT - not reviewed by a CA":
                return False
            if "base" in exp and r["base_tax_payable"] != exp["base"]:
                return False
            if "supp" in exp and r["recommendation_suppressed"] != exp["supp"]:
                return False
            if "deltas" in exp and [(x["id"], x["delta_tax_payable"]) for x in r["scenarios"]] != exp["deltas"]:
                return False
            if "order_dependent" in exp and r["order_dependent"] != exp["order_dependent"]:
                return False
            if "alternative_total" in exp and r["alternative_total"] != exp["alternative_total"]:
                return False
            if "reading_warn" in exp and exp["reading_warn"] not in [w.get("reading_id") for w in out.get("warnings", [])]:
                return False
        else:
            if out.get("reason_codes") != exp["reason_codes"]:
                return False
    return True


def _run_src_mutant(src_text: str, base_params: dict[str, Any]) -> bool:
    ns: dict[str, Any] = {"__file__": str(PACK_DIR / "reference_model.py"), "__name__": "mutant_whatif"}
    exec(compile(src_text, "mutant_whatif.py", "exec"), ns)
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

    add_param("M01_MAX_SCENARIOS_9", "L_MAX_SCENARIOS", 9)
    add_param("M02_MAX_SCENARIOS_15", "L_MAX_SCENARIOS", 15)
    add_param("M03_BELATED_ALLOWED", "L_TIMELY_OPT_OUT_STATUSES", ["ON_TIME", "BELATED"])
    add_param("M04_RD01_DEFAULT_GROSS", "RD-WHAT-01", "GROSS_TAX_BEFORE_CREDITS")
    add_param("M05_RD02_DEFAULT_ALLOW", "RD-WHAT-02", "ALLOW_REVISED_IF_ORIG_TIMELY")
    add_param("M06_PERIOD_2425", "P_EXPECTED_PERIOD", "FY2024-25")
    add_param("M07_DROP_ADV_LABEL", "P_ADVISORY_LABEL", "APPROVED")

    repls = [
        ("M08_DELTA_REVERSED", "delta = sc_amt - base_amt", "delta = base_amt - sc_amt"),
        ("M09_CAP_GTE_TO_GT", "if len(sc_list) > max_scenarios:", "if len(sc_list) >= max_scenarios:"),
        ("M10_SUPPRESS_NEVER", "if suppression_active and is_reg_switch:", "if False and is_reg_switch:"),
        ("M11_SUPPRESS_ALWAYS_TRUE", "suppression_active = not allow_switch", "suppression_active = False"),
        ("M12_SKIP_DUNDER_GUARD", "if not isinstance(seg, str) or not seg or len(seg) > 64 or seg.startswith(\"__\"):", "if not isinstance(seg, str):"),
        ("M13_MOVE_ALLOW_OVERDRAW", "if src_dec < amt:", "if False:"),
        ("M14_MOVE_SWAP_SUB_ADD", "_set_at_path(mutated, fp, _fmt_signed(src_dec - amt))", "_set_at_path(mutated, fp, _fmt_signed(src_dec + amt))"),
        ("M15_ADD_SUBTRACT", "nxt_dec = cur_dec + amt", "nxt_dec = cur_dec - amt"),
        ("M16_SKIP_DELETE", "cur.pop(path[-1], None)", "pass"),
        ("M17_RD01_NO_ORDER_DEP", "if out_01[\"base_tax_payable\"] != primary[\"base_tax_payable\"] or p_deltas != a_deltas:", "if False:"),
        ("M18_RD02_NO_ORDER_DEP", "if out_02[\"allow_regime_switch\"] != primary[\"allow_regime_switch\"]:", "if False:"),
        ("M19_COMPUTE_REQ_BYPASSED", "if compute_fn is None:\n        if not isinstance(precomputed, dict)", "if False:\n        if not isinstance(precomputed, dict)"),
        ("M20_WRONG_REG_MATCH", "is_reg_switch = sc[\"kind\"] == \"REGIME_SWITCH\" or (", "is_reg_switch = False and ("),
        ("M21_IGNORE_CHANGES_LIST", "mutated = _apply_changes(base_input, sc[\"changes\"], parsed[\"max_abs\"], parsed[\"max_digits\"])", "mutated = copy.deepcopy(base_input)"),
        ("M22_GROSS_KEYS_IGNORED", "keys = GROSS_METRIC_KEYS + NET_METRIC_KEYS if rd01 == \"GROSS_TAX_BEFORE_CREDITS\" else NET_METRIC_KEYS", "keys = NET_METRIC_KEYS"),
        ("M23_REC_SUPP_HARDCODE_FALSE", "\"recommendation_suppressed\": primary[\"suppression_active\"],", "\"recommendation_suppressed\": False,"),
        ("M24_BAD_TIMELINESS_OK", "if not isinstance(timeliness, str) or timeliness not in allowed_tl:", "if False:"),
        ("M25_BAD_OP_OK", "if op not in VALID_OPS:", "if False:"),
        ("M26_SET_SKIPPED", "_set_at_path(mutated, p, ch[\"value\"])", "pass"),
    ]
    for mid, old, new in repls:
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
    print(f"MUTATION REPORT (WHATIF_FY2526): planted={len(mutants)}, killed={killed}, survivors={len(survivors)}")
    if survivors:
        print("SURVIVORS:", ", ".join(survivors))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
