"""Mutation testing harness for SURCHARGE_FY2526 (mutates temp COPY only)."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


PACK_DIR = Path(__file__).resolve().parent


def _code_mutants() -> list[tuple[str, str, str]]:
    return [
        ("M01_band_inclusive_flip", "if lower < income <= upper:", "if lower <= income < upper:"),
        ("M02_zero_income_guard", "if income <= 0:", "if income < 0:"),
        ("M03_disable_new_max_cap", "if regime == \"NEW\" and band_rate > new_max_rate:", "if False and regime == \"NEW\" and band_rate > new_max_rate:"),
        ("M04_drop_15pct_cap", "capped_15_rate = min(band_rate, capped_15_max_rate)", "capped_15_rate = band_rate"),
        ("M05_proviso_gte_flip", "if ti_excl_capped > thr:", "if ti_excl_capped >= thr:"),
        ("M06_disable_proviso", "if band_rate > capped_15_max_rate:", "if False and band_rate > capped_15_max_rate:"),
        ("M07_disable_dual_mr", "if eff_capped_income > 0 and uncapped_rate > capped_15_max_rate and not tax_at_thresholds:", "if False:"),
        ("M08_drop_mr_subtraction", "surcharge_exact = max(Fraction(0), surcharge_before_relief - marginal_relief_exact)", "surcharge_exact = surcharge_before_relief"),
        ("M09_flip_mr_trigger", "if binding_candidate is not None and payable_before_relief > binding_candidate[\"max_allowed_payable\"]:", "if binding_candidate is not None and payable_before_relief < binding_candidate[\"max_allowed_payable\"]:"),
        ("M10_drop_post_round_cap", "if surcharge_dec > cap_surcharge_dec:", "if False:"),
        ("M11_round_half_down", "if 2 * rem >= abs_val.denominator:", "if 2 * rem > abs_val.denominator:"),
        ("M12_floor_plus_one", "quot = (value.numerator * 100) // value.denominator", "quot = (value.numerator * 100) // value.denominator + 1"),
        ("M13_allow_neg_zero", "if value == \"-0.00\" or value.startswith(\"-\"):", "if False:"),
        ("M14_allow_float_json", "raise SurchargeError(\"FLOAT_NOT_ALLOWED\", \"JSON float literals are forbidden; pass 2-decimal strings.\")", "return Decimal(_val)"),
        ("M15_allow_dup_json_keys", "raise SurchargeError(\"DUPLICATE_KEY\", f\"Duplicate JSON object key rejected: {k}\")", "pass"),
        ("M16_drop_tax_gt_income", "if total_basic_tax_check > total_income:", "if False:"),
        ("M17_drop_rd_sur_01_alt", "if alt_01[\"surcharge_dec\"] != core[\"surcharge_dec\"]:", "if False:"),
        ("M18_flip_claim_approved", "\"approved\": False,", "\"approved\": True,"),
    ]


def _mutate_params(base: dict, name: str) -> dict:
    p = copy.deepcopy(base)
    params = p["parameters"]
    if name == "P01_old_50l_shift":
        params["L_SURCHARGE_BANDS_BY_REGIME"]["value"]["OLD"][0]["upper"] = "5000000.01"
        params["L_SURCHARGE_BANDS_BY_REGIME"]["value"]["OLD"][1]["lower"] = "5000000.01"
    elif name == "P02_old_5cr_shift":
        params["L_SURCHARGE_BANDS_BY_REGIME"]["value"]["OLD"][3]["upper"] = "50000001.00"
        params["L_SURCHARGE_BANDS_BY_REGIME"]["value"]["OLD"][4]["lower"] = "50000001.00"
    elif name == "P03_new_cap_024":
        params["L_NEW_SURCHARGE_MAX_RATE"]["value"] = "0.24"
    elif name == "P04_capped_15_to_16":
        params["L_CAPPED_15_MAX_RATE"]["value"] = "0.16"
    elif name == "P05_drop_vda_uncapped":
        params["L_UNCAPPED_SPECIAL_BUCKETS"]["value"] = ["WINNINGS_115BB"]
        params["L_CAPPED_15_BUCKETS"]["value"].append("VDA_115BBH")
    elif name == "P06_move_112a_uncapped":
        params["L_CAPPED_15_BUCKETS"]["value"] = ["STCG_111A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "DIVIDEND"]
        params["L_UNCAPPED_SPECIAL_BUCKETS"]["value"].append("LTCG_112A")
    elif name == "P07_top_norm_rate_025":
        params["L_TOP_NORMAL_MARGINAL_RATE"]["value"] = "0.25"
    elif name == "P08_flip_default_rd01":
        params["RD-SUR-01"]["value"] = "USE_TOTAL_INCOME_THRESHOLD"
    return p


def main() -> int:
    # Fast mutant test filter skips ONLY nothing unless requested; wait: copy entire pack into temp dir inside repo sibling or tmpdir
    repo_root = PACK_DIR.parent.parent
    total = 0
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_pack = Path(tmpdir) / "rulepacks" / "SURCHARGE_FY2526"
        shutil.copytree(PACK_DIR, tmp_pack, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        contracts_src = repo_root / "rulepacks" / "_contracts"
        if contracts_src.exists():
            shutil.copytree(contracts_src, Path(tmpdir) / "rulepacks" / "_contracts", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        orig_ref = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
        orig_params = json.loads((PACK_DIR / "params" / "FY2025-26.json").read_text(encoding="utf-8"))

        # Patch grid size ONLY? NO: run real test_pack.py unmodified! Wait: 5500 grid takes 4.2s, can check fast first OR run full suite
        # Running fast non-grid tests first fails in 0.15s for 90% of mutants; only if those pass run full discover!
        def _run_suite() -> bool:
            fast_cmd = [
                sys.executable,
                "-I",
                "-B",
                "-c",
                (
                    "import sys, unittest; sys.path.insert(0, 'rulepacks/SURCHARGE_FY2526'); "
                    "import test_pack as tp; "
                    "s = unittest.TestSuite(["
                    "tp.TestSurchargeFY2526('test_hand_derived_scenarios_and_fraction_oracle'), "
                    "tp.TestSurchargeFY2526('test_valid_and_invalid_examples'), "
                    "tp.TestSurchargeFY2526('test_hostile_inputs_fail_closed'), "
                    "tp.TestSurchargeFY2526('test_missing_and_custom_params_and_no_float_ast'), "
                    "tp.TestSurchargeFY2526('test_adapters_and_ici_contract'), "
                    "tp.TestSurchargeFY2526('test_mixed_proviso_monotonicity_and_randomized_properties')"
                    "]); "
                    "r = unittest.TextTestRunner(verbosity=0, stream=open('/dev/null' if sys.platform!='win32' else 'nul', 'w')).run(s); "
                    "sys.exit(0 if r.wasSuccessful() else 1)"
                ),
            ]
            r1 = subprocess.run(fast_cmd, cwd=tmpdir, capture_output=True)
            if r1.returncode != 0:
                return False
            full_cmd = [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/SURCHARGE_FY2526", "-p", "test*.py"]
            r2 = subprocess.run(full_cmd, cwd=tmpdir, capture_output=True)
            return r2.returncode == 0

        for mname, target, repl in _code_mutants():
            total += 1
            assert target in orig_ref, f"Mutant anchor not found: {mname}"
            mutated = orig_ref.replace(target, repl, 1)
            (tmp_pack / "reference_model.py").write_text(mutated, encoding="utf-8")
            (tmp_pack / "params" / "FY2025-26.json").write_text(json.dumps(orig_params, indent=2) + "\n", encoding="utf-8")
            if not _run_suite():
                killed += 1
            else:
                survivors.append(mname)

        # Restore reference_model.py for param mutants
        (tmp_pack / "reference_model.py").write_text(orig_ref, encoding="utf-8")
        for pname in (
            "P01_old_50l_shift",
            "P02_old_5cr_shift",
            "P03_new_cap_024",
            "P04_capped_15_to_16",
            "P05_drop_vda_uncapped",
            "P06_move_112a_uncapped",
            "P07_top_norm_rate_025",
            "P08_flip_default_rd01",
        ):
            total += 1
            mp = _mutate_params(orig_params, pname)
            (tmp_pack / "params" / "FY2025-26.json").write_text(json.dumps(mp, indent=2) + "\n", encoding="utf-8")
            if not _run_suite():
                killed += 1
            else:
                survivors.append(pname)

    known_equivalent = {"M02_zero_income_guard", "M08_drop_mr_subtraction"}
    unexpected_survivors = [s for s in survivors if s not in known_equivalent]
    equiv_found = [s for s in survivors if s in known_equivalent]
    if equiv_found:
        print(f"EQUIVALENT MUTANTS (documented in REPORT): {equiv_found}", file=sys.stderr)
    if unexpected_survivors:
        print(f"SURVIVING MUTANTS: {unexpected_survivors}", file=sys.stderr)
    print(f"mutants planted: {total}, killed: {killed}")
    return 0 if not unexpected_survivors else 1


if __name__ == "__main__":
    raise SystemExit(main())
