"""In-memory semantic mutation checker for ASSEMBLER_FY2526 (stdlib only)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import types

PACK_DIR = Path(__file__).resolve().parent
REF_PATH = PACK_DIR / "reference_model.py"
ROOT = PACK_DIR.parent.parent

# Each tuple: (name, old_substring, new_substring)
MUTANTS: list[tuple[str, str, str]] = [
    ("01_belated_not_suppressed", 'if filing_timeliness == "BELATED":', 'if filing_timeliness == "NEVER_BELATED":'),
    ("02_belated_cheaper_leaked", '"cheaper_regime": None,\n            "difference_rupees": None,\n            "recommendation_suppressed": True,\n            "suppression_reason": cfg["belated_suppression_code"]', '"cheaper_regime": "OLD",\n            "difference_rupees": "1.00",\n            "recommendation_suppressed": False,\n            "suppression_reason": cfg["belated_suppression_code"]'),
    ("03_skip_age_preceding_day", 'ref_day = period_end + timedelta(days=1) if cfg["preceding_day_rule"] else period_end', 'ref_day = period_end'),
    ("04_wrong_super_senior_cmp", 'if age >= cfg["age_super_senior"]:', 'if age > cfg["age_super_senior"]:'),
    ("05_wrong_senior_cmp", 'if age >= cfg["age_senior"]:', 'if age > cfg["age_senior"]:'),
    ("06_skip_residency_gate", 'if tp["residency"] not in cfg["allowed_residencies"]:', 'if tp["residency"] in cfg["allowed_residencies"] and False:'),
    ("07_skip_unknown_income_gate", 'if comp["income_completeness"] == "UNKNOWN"', 'if comp["income_completeness"] == "UNKNOWN_NEVER"'),
    ("08_skip_screening_flags", 'if scr.get(flag) is True:', 'if scr.get(flag) is True and False:'),
    ("09_skip_unmodelled_income", 'if ri_doc.get("unmodelled_income") is not None:', 'if ri_doc.get("unmodelled_income") is not None and False:'),
    ("10_skip_incomplete_ded_suppression", 'if not inputs_complete:\n        return {\n            "cheaper_regime": None,', 'if False and not inputs_complete:\n        return {\n            "cheaper_regime": None,'),
    ("11_wrong_cheaper_direction", 'cheaper = "NEW" if new_tax < old_tax else ("OLD" if old_tax < new_tax else "EQUAL")', 'cheaper = "OLD" if new_tax < old_tax else ("NEW" if old_tax < new_tax else "EQUAL")'),
    ("12_wrong_settlement_sign", 'diff = tot - paid', 'diff = paid - tot'),
    ("13_skip_null_credits_check", 'if all(credits_in.get(k) is None for k in ("tds", "tcs", "advance_tax", "self_assessment_tax")):', 'if False:'),
    ("14_skip_80tta_auto", 'if age_cat == "BELOW_60" and sav > ZERO:', 'if False and age_cat == "BELOW_60" and sav > ZERO:'),
    ("15_skip_80ttb_auto", 'elif age_cat in ("SENIOR", "SUPER_SENIOR") and (sav + fd) > ZERO:', 'elif False and (sav + fd) > ZERO:'),
    ("16_drop_80ttb_fd", 'claims["80TTB"] = {"interest_income": _money_str(sav + fd), "proof": "UNKNOWN"}', 'claims["80TTB"] = {"interest_income": _money_str(sav), "proof": "UNKNOWN"}'),
    ("17_break_hp_aggregation", '"house_property": {"net": hp_res["aggregation_amount"]}', '"house_property": {"net": hp_res["net"]}'),
    ("18_skip_order_dependent_oq", 'if ded_env is not None and any(w["code"] in ("ORDER_DEPENDENT", "READING_AMBIGUOUS") and w.get("pack_id") == "DEDVIA_FY2526" for w in all_warnings):', 'if False:'),
    ("19_wrong_oq_alt_tax", '"alternative_amount": alt_tax,', '"alternative_amount": used_tax,'),
    ("20_flip_claims_true", 'def _false_claims() -> dict[str, bool]:\n    return {k: False for k in CLAIMS_KEYS}', 'def _false_claims() -> dict[str, bool]:\n    return {k: (k == "approved") for k in CLAIMS_KEYS}'),
    ("21_accept_bom", 'if raw.startswith(b"\\xef\\xbb\\xbf"):', 'if False:'),
    ("22_accept_duplicate_key", 'if k in out:\n            raise PackInputError("INPUT_DUPLICATE_KEY"', 'if False:\n            raise PackInputError("INPUT_DUPLICATE_KEY"'),
    ("23_accept_float", 'parse_float=_reject_float,', 'parse_float=None,'),
    ("24_accept_unknown_wrapper_key", 'if unknown:\n        raise PackInputError("INPUT_UNKNOWN_FIELD"', 'if False:\n        raise PackInputError("INPUT_UNKNOWN_FIELD"'),
    ("25_accept_lta_unblocked", 'if (lta > ZERO and "lta_details" not in row) or (other_ex > ZERO and not has_ret_ext):', 'if False:'),
    ("26_break_salexemp_std_only", 'return _finalize_cr(\n            status="SCOPE_BLOCKED",', 'return _finalize_cr(\n            status="CALCULATED_UNAPPROVED",'),
    ("27_skip_salperq_gross_feed", '        gross_val = (\n            gross_override_by_emp[emp["id"]]\n            if gross_override_by_emp is not None and emp["id"] in gross_override_by_emp\n            else emp["gross_salary_before_standard_deduction"]\n        )', '        gross_val = emp["gross_salary_before_standard_deduction"]'),
    ("28_skip_salperq_stage_block", 'if perq_env["status"] != "CALCULATED_UNAPPROVED":', 'if False:'),
    ("29_skip_salperq_order_dep", 'if any(bool(rb.get("order_dependent")) for rb in (p_res.get("by_regime") or {}).values()):', 'if False:'),
    ("30_skip_salexemp_m2_forward", '        for key in SALEXEMP_M2_FIELDS:\n            if key in ext:\n                row[key] = copy.deepcopy(ext[key])', '        for key in SALEXEMP_M2_FIELDS:\n            if False and key in ext:\n                row[key] = copy.deepcopy(ext[key])'),
    ("31_skip_hpos_unmodelled_cat", '    if unmodelled_category is not None:\n        out["unmodelled_category"] = unmodelled_category', '    if False and unmodelled_category is not None:\n        out["unmodelled_category"] = unmodelled_category'),
    ("32_drop_workings_inputs", '                    "inputs": {\n                        "base_salary_total": str(base_tot),\n                    },', '                    "inputs": {},'),
    ("33_drop_workings_parameters", '                    "parameters": _select_step_params(\n                        "SALPERQ_FY2526",\n                        ("fund_excess_threshold", "meal_exempt_per_meal", "gift_exempt_threshold"),\n                        cat,\n                    ),', '                    "parameters": [],'),
    ("34_drop_workings_hpos_dual", '            if isinstance(hpos_map, Mapping) and hpos_map:\n                h_items = [(reg, hpos_map[reg]) for reg in ("NEW", "OLD") if reg in hpos_map]', '            if False and isinstance(hpos_map, Mapping) and hpos_map:\n                h_items = []'),
    ("35_drop_workings_pii_redacted", '                            "parameters": _select_step_params("SALEXEMP_FY2526", param_keys, cat),\n                            "pii_redacted": True,', '                            "parameters": _select_step_params("SALEXEMP_FY2526", param_keys, cat),\n                            "pii_redacted": False,'),
    ("36_corrupt_dedvia_ti_after", '                ti_after = max(ZERO, gti_val - Decimal(blk["chapter_via_allowed"]))', '                ti_after = gti_val'),
    ("37_skip_pre_ici_in_setoff", '                if isinstance(pre_doc, Mapping):\n                    pre_blk = pre_doc["by_regime"][reg] if "by_regime" in pre_doc and reg in pre_doc["by_regime"] else pre_doc', '                if False and isinstance(pre_doc, Mapping):\n                    pre_blk = blk'),
    ("38_drop_liab_workings_outputs", '                                "outputs": {\n                                    "slab_tax": r["tax_on_normal_income"],', '                                "outputs": {\n                                    "slab_tax": ZERO_STR,'),
]


def _run_probe(mod: types.ModuleType, cache: dict[str, object]) -> None:
    golden = cache["golden"]
    cases = {c["case_id"]: c for c in golden}

    # Check key golden cases
    for cid, reg, exp in (
        ("G09", "NEW", "73400.00"),
        ("G10", "NEW", "73410.00"),
        ("G17", "OLD", "34840.00"),
        ("G18", "OLD", "0.00"),
        ("G19", "OLD", "20800.00"),
        ("G20", "OLD", "33800.00"),
        ("G21", "OLD", "10400.00"),
        ("G22", "OLD", "20800.00"),
    ):
        r = mod.run_golden_case(cases[cid])
        assert r["status"] == "CALCULATED_UNAPPROVED", cid
        assert r["by_regime"][reg]["total_tax"] == exp, (cid, r["by_regime"][reg]["total_tax"], exp)
        assert r["by_regime"][reg]["taxes_paid"] is None, cid
        assert all(v is False for v in r["claims"].values()), cid

    # Scope blocked checks
    for cid, sc in (("G26", "RESIDENCY_NOT_SUPPORTED"), ("G27", "PRODUCT_SCOPE_UNSUPPORTED"), ("G28", "ITR1_INELIGIBLE"), ("G29", "INFORMATION_REQUIRED")):
        r = mod.run_golden_case(cases[cid])
        assert r["status"] == "SCOPE_BLOCKED", cid
        assert sc in [x["code"] for x in r["scope_blocked"]], cid

    # G30 provisional
    r30 = mod.run_golden_case(cases["G30"])
    assert not r30["inputs_complete"] and r30["comparison"]["recommendation_suppressed"]

    # V01, V02 (DUAL settlement & cheaper), V03 (BELATED R16), V05 (HP loss), V08 (ORDER_DEPENDENT)
    r1 = mod.run_json(cache["v01"])
    assert r1["comparison"]["cheaper_regime"] == "NEW"
    assert r1["by_regime"]["NEW"]["net_tax_payable"] == "0.00" and r1["by_regime"]["NEW"]["refund_due"] == "50000.00"

    r2 = mod.run_json(cache["v02"])
    assert r2["comparison"]["cheaper_regime"] == "OLD"

    r3 = mod.run_json(cache["v03"])
    assert r3["comparison"]["recommendation_suppressed"] is True and r3["comparison"]["cheaper_regime"] is None

    r5 = mod.run_json(cache["v05"])
    assert r5["by_regime"]["NEW"]["gross_total_income"] == "1425000.00"

    r8 = mod.run_json(cache["v08"])
    assert r8["open_questions"][0]["amount_used"] == "56680.00"
    assert r8["open_questions"][0]["alternative_amount"] == "55640.00"

    # Unmodelled LTA blocked
    ri_lta = json.loads(cache["v01"].decode("utf-8"))
    ri_lta["salary_by_employer"][0]["lta_claimed"] = "10000.00"
    assert mod.run(ri_lta)["status"] == "SCOPE_BLOCKED"

    # SALPERQ 17(2)(vii) NPS excess, ADR-011 meals/gifts, and ESOP block
    r13 = mod.run_json(cache["v13"])
    assert r13["status"] == "CALCULATED_UNAPPROVED" and r13["by_regime"]["OLD"]["total_tax"] == "179400.00"
    r14 = mod.run_json(cache["v14"])
    assert r14["status"] == "CALCULATED_UNAPPROVED" and r14["by_regime"]["NEW"]["total_tax"] == "99680.00"
    assert any(q["id"] == "OQ-PERQ-NEW" for q in r14["open_questions"])
    r15 = mod.run_json(cache["v15"])
    assert r15["status"] == "SCOPE_BLOCKED" and r15["scope_blocked"][0]["code"] == "ESOP_RSU_USE_ESOP_PACK"
    r16 = mod.run_json(cache["v16"])
    assert r16["status"] == "CALCULATED_UNAPPROVED" and r16["by_regime"]["NEW"]["total_tax"] == "67600.00" and r16["by_regime"]["OLD"]["total_tax"] == "192500.00"
    r17 = mod.run_json(cache["v17"])
    assert r17["status"] == "CALCULATED_UNAPPROVED" and r17["by_regime"]["NEW"]["total_tax"] == "97500.00" and r17["by_regime"]["OLD"]["total_tax"] == "195000.00"
    r18 = mod.run_json(cache["v18"])
    assert r18["status"] == "SCOPE_BLOCKED" and "WINNINGS_115BBJ_ONLINE_GAMING" in r18["scope_blocked"][0]["reason"]

    # U3 explainability / workings reconciliation checks (on V17 DUAL + V02 DUAL + V18 SCOPE_BLOCKED)
    for res_w in (r2, r17):
        steps = res_w["workings"]
        by_n = {s["pack_id"]: s["values"] for s in steps if s["regime"] == "NEW"}
        by_o = {s["pack_id"]: s["values"] for s in steps if s["regime"] == "OLD"}
        assert "HPOS_FY2526" in by_n and "HPOS_FY2526" in by_o
        assert len(by_n["SALPERQ_FY2526"]["inputs"]) > 0 and len(by_n["SALPERQ_FY2526"]["parameters"]) > 0
        assert all(s["values"].get("pii_redacted") is True for s in steps)
        assert by_o["DEDVIA_FY2526"]["outputs"]["total_income_after_dedvia"] == by_o["LIABILITY_FY2526"]["inputs"]["total_income_before_rounding"]
        assert by_n["LIABILITY_FY2526"]["outputs"]["slab_tax"] == res_w["by_regime"]["NEW"]["slab_tax"]
        if res_w is r17:
            assert by_o["SETOFF_FY2526"]["inputs"]["hp_net"] == "-200000.00"

    # Hostile checks
    assert mod.run_json(cache["i01"])["status"] == "INPUT_REJECTED"
    assert mod.run_json(b"\xef\xbb\xbf" + cache["v01"])["status"] == "INPUT_REJECTED"
    assert mod.run_json(cache["v01"].decode("utf-8").replace('"1200000.00"', "1200000.0"))["status"] == "INPUT_REJECTED"
    dup = cache["v01"].decode("utf-8")[:-2] + ', "regime": "NEW"}'
    assert mod.run_json(dup)["status"] == "INPUT_REJECTED"


def main() -> int:
    source = REF_PATH.read_text(encoding="utf-8")
    cache = {
        "golden": json.loads((ROOT / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"))["cases"],
        "v01": (PACK_DIR / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_bytes(),
        "v02": (PACK_DIR / "examples" / "valid" / "V02_on_time_dual_old_lower_hra_nps.json").read_bytes(),
        "v03": (PACK_DIR / "examples" / "valid" / "V03_belated_r16_suppressed.json").read_bytes(),
        "v05": (PACK_DIR / "examples" / "valid" / "V05_hp_let_out_loss_setoff_cf.json").read_bytes(),
        "v08": (PACK_DIR / "examples" / "valid" / "V08_order_dependent_80g_80gg_adr011.json").read_bytes(),
        "v13": (PACK_DIR / "examples" / "valid" / "V13_salperq_nps_excess_17_2_vii.json").read_bytes(),
        "v14": (PACK_DIR / "examples" / "valid" / "V14_salperq_meals_gifts_adr011.json").read_bytes(),
        "v15": (PACK_DIR / "examples" / "valid" / "V15_scope_blocked_salperq_esop.json").read_bytes(),
        "v16": (PACK_DIR / "examples" / "valid" / "V16_salexemp_m2_lta_gratuity_form16.json").read_bytes(),
        "v17": (PACK_DIR / "examples" / "valid" / "V17_hpos_m3_two_sop_aggregate_200k.json").read_bytes(),
        "v18": (PACK_DIR / "examples" / "valid" / "V18_scope_blocked_hpos_unmodelled_osrc.json").read_bytes(),
        "i01": (PACK_DIR / "examples" / "invalid" / "I01_unknown_wrapper_key.json").read_bytes(),
    }

    planted = len(MUTANTS)
    killed = 0
    survived: list[str] = []

    for name, old, new in MUTANTS:
        assert old in source, f"Mutant target missing in source: {name}"
        mutated = source.replace(old, new, 1)
        mod = types.ModuleType(f"asm_mutant_{name}")
        mod.__file__ = str(REF_PATH)
        try:
            exec(compile(mutated, str(REF_PATH), "exec"), mod.__dict__)
            _run_probe(mod, cache)
            survived.append(name)
        except BaseException:
            killed += 1

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
