"""Mutation testing harness for ITRFORM_SELECT_FY2526 (mutates temp COPY only)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


PACK_DIR = Path(__file__).resolve().parent


def _code_mutants() -> list[tuple[str, str, str]]:
    return [
        ("M01_total_income_strict_gt", 'if total_income > limits["max_total_income"]:', 'if total_income >= limits["max_total_income"]:'),
        ("M02_agro_strict_gt", 'if profile["agricultural_income"] > limits["max_agro_income"]:', 'if profile["agricultural_income"] >= limits["max_agro_income"]:'),
        ("M03_112a_strict_gt", 'elif profile["ltcg_112a_amount"] > limits["max_112a"]:', 'elif profile["ltcg_112a_amount"] >= limits["max_112a"]:'),
        ("M04_drop_residency_check", 'if residency not in limits["simplified_residencies"]:', 'if False:'),
        ("M05_drop_hp_limit", 'if profile["house_property_count"] > hp_limit:', 'if profile["house_property_count"] > 10:'),
        ("M06_allow_other_cg_in_itr1", 'if profile["has_other_capital_gains"]:', 'if False:'),
        ("M07_drop_lottery_exclusion", 'if profile["has_lottery_or_horse_race"]:', 'if False:'),
        ("M08_drop_vda_exclusion", 'if profile["has_vda_income"]:', 'if False:'),
        ("M09_drop_vda_biz_itr2_excl", 'if profile["vda_is_business"]:', 'if False:'),
        ("M10_drop_115bbe_exclusion", 'if profile["has_special_rate_115bbe"]:', 'if False:'),
        ("M11_drop_biz_itr2_excl", 'itr2_reasons.append("BUSINESS_OR_PROFESSION_PRESENT")', 'pass'),
        ("M12_allow_non_presump_in_itr4", 'if bmode in limits["regular_only_modes"]:', 'if False:'),
        ("M13_flip_44ad_cap_gt", 'if profile["turnover"] > cap:', 'if profile["turnover"] >= cap:'),
        ("M14_flip_44ada_cap_gt", 'cap = limits["44ada_digital"] if profile["cash_receipts_within_5pct"] else limits["44ada_std"]', 'cap = limits["44ada_digital"] if False else limits["44ada_std"]'),
        ("M15_flip_44ae_carriages_gt", 'if profile["carriages"] > limits["44ae_max_carriages"]:', 'if profile["carriages"] >= limits["44ae_max_carriages"]:'),
        ("M16_allow_itr4_without_biz", 'itr4_reasons.append("NO_PRESUMPTIVE_BUSINESS_OR_PROFESSION")', 'pass'),
        ("M17_drop_194n_itr1_excl", 'itr1_reasons.append("TDS_194N_EXCLUDES_ITR1")', 'pass'),
        ("M18_flip_form_precedence", 'FORM_PRECEDENCE = ("ITR-1", "ITR-4", "ITR-2", "ITR-3")', 'FORM_PRECEDENCE = ("ITR-3", "ITR-2", "ITR-4", "ITR-1")'),
        ("M19_fullmatch_to_match", 'if not MONEY_RE.fullmatch(value):', 'if not MONEY_RE.match(value):'),
        ("M20_bool_as_int", 'if isinstance(value, bool) or not isinstance(value, int):', 'if not isinstance(value, int):'),
        ("M21_flip_claims_approved", '"approved": False,', '"approved": True,'),
        ("M22_allow_dup_keys", 'raise ItrSelectError("DUPLICATE_KEY", f"Duplicate JSON object key rejected: {k}")', 'pass'),
    ]


def _mutate_params(base: dict, pname: str) -> dict:
    p = copy.deepcopy(base)
    params = p["parameters"]
    if pname == "P01_50l_shift":
        params["L_ITR1_4_MAX_TOTAL_INCOME"]["value"] = "4999999.00"
    elif pname == "P02_agro_shift":
        params["L_ITR1_4_MAX_AGRO_INCOME"]["value"] = "4999.00"
    elif pname == "P03_112a_shift":
        params["L_ITR1_4_MAX_112A_LTCG"]["value"] = "100000.00"
    elif pname == "P04_44ad_std_shift":
        params["L_44AD_MAX_TURNOVER_STD"]["value"] = "30000000.00"
    elif pname == "P05_44ad_dig_shift":
        params["L_44AD_MAX_TURNOVER_DIGITAL"]["value"] = "25000000.00"
    elif pname == "P06_44ada_dig_shift":
        params["L_44ADA_MAX_RECEIPTS_DIGITAL"]["value"] = "7000000.00"
    elif pname == "P07_44ae_carriages_9":
        params["L_44AE_MAX_CARRIAGES"]["value"] = 9
    elif pname == "P08_flip_rd01_default":
        params["RD-ITR-01"]["value"] = "ONE_HOUSE_PROPERTY"
    return p


def main() -> int:
    repo_root = PACK_DIR.parent.parent
    total = 0
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_pack = Path(tmpdir) / "rulepacks" / "ITRFORM_SELECT_FY2526"
        shutil.copytree(PACK_DIR, tmp_pack, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        contracts_src = repo_root / "rulepacks" / "_contracts"
        if contracts_src.exists():
            shutil.copytree(contracts_src, Path(tmpdir) / "rulepacks" / "_contracts", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        orig_ref = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
        orig_params = json.loads((PACK_DIR / "params" / "FY2025-26.json").read_text(encoding="utf-8"))

        def _run_suite() -> bool:
            cmd = [
                sys.executable,
                "-I",
                "-B",
                "-c",
                (
                    "import sys, unittest; "
                    "suite = unittest.defaultTestLoader.discover('rulepacks/ITRFORM_SELECT_FY2526', pattern='test*.py'); "
                    "res = unittest.TextTestRunner(verbosity=0, failfast=True, stream=open('/dev/null' if sys.platform!='win32' else 'nul', 'w')).run(suite); "
                    "sys.exit(0 if res.wasSuccessful() else 1)"
                ),
            ]
            proc = subprocess.run(cmd, cwd=tmpdir, capture_output=True)
            return proc.returncode == 0

        for mname, target, repl in _code_mutants():
            total += 1
            assert target in orig_ref, f"Mutant anchor missing: {mname}"
            (tmp_pack / "reference_model.py").write_text(orig_ref.replace(target, repl, 1), encoding="utf-8")
            (tmp_pack / "params" / "FY2025-26.json").write_text(json.dumps(orig_params, indent=2) + "\n", encoding="utf-8")
            if not _run_suite():
                killed += 1
            else:
                survivors.append(mname)

        (tmp_pack / "reference_model.py").write_text(orig_ref, encoding="utf-8")
        for pname in (
            "P01_50l_shift",
            "P02_agro_shift",
            "P03_112a_shift",
            "P04_44ad_std_shift",
            "P05_44ad_dig_shift",
            "P06_44ada_dig_shift",
            "P07_44ae_carriages_9",
            "P08_flip_rd01_default",
        ):
            total += 1
            (tmp_pack / "params" / "FY2025-26.json").write_text(json.dumps(_mutate_params(orig_params, pname), indent=2) + "\n", encoding="utf-8")
            if not _run_suite():
                killed += 1
            else:
                survivors.append(pname)

    if survivors:
        print(f"SURVIVING MUTANTS: {survivors}", file=sys.stderr)
    print(f"mutants planted: {total}, killed: {killed}")
    return 0 if not survivors else 1


if __name__ == "__main__":
    raise SystemExit(main())
