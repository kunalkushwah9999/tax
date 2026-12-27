"""H14 mutation checker for OSRC_FY2526 (20 mutants)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PACK_DIR = Path(__file__).resolve().parent

MUTANTS = [
    ("O01_gift_lt_instead_le", "gift_taxable = ZERO if exempt_gift or gifts <= gift_thr else gifts", "gift_taxable = ZERO if exempt_gift or gifts < gift_thr else gifts", "test_all_12_scenarios_exact"),
    ("O02_gift_excess_only", "gift_taxable = ZERO if exempt_gift or gifts <= gift_thr else gifts", "gift_taxable = ZERO if exempt_gift or gifts <= gift_thr else gifts - gift_thr", "test_all_12_scenarios_exact"),
    ("O03_ignore_marriage_exempt", "gift_taxable = ZERO if exempt_gift or gifts <= gift_thr else gifts", "gift_taxable = ZERO if gifts <= gift_thr else gifts", "test_all_12_scenarios_exact"),
    ("O04_fp_use_old_cap_for_new", 'fp_cap = Decimal(str(_p(pdoc, "L_FAMILY_PENSION_CAP" if regime == "NEW" else "L_FAMILY_PENSION_CAP_OLD")))', 'fp_cap = Decimal(str(_p(pdoc, "L_FAMILY_PENSION_CAP_OLD")))', "test_all_12_scenarios_exact"),
    ("O05_fp_use_new_cap_for_old", 'fp_cap = Decimal(str(_p(pdoc, "L_FAMILY_PENSION_CAP" if regime == "NEW" else "L_FAMILY_PENSION_CAP_OLD")))', 'fp_cap = Decimal(str(_p(pdoc, "L_FAMILY_PENSION_CAP")))', "test_all_12_scenarios_exact"),
    ("O06_fp_drop_frac_min", "fp_ded = _q(min(fam_pen / fp_den, fp_cap)) if fam_pen > ZERO else ZERO", "fp_ded = _q(fp_cap) if fam_pen > ZERO else ZERO", "test_all_12_scenarios_exact"),
    ("O07_fp_drop_cap", "fp_ded = _q(min(fam_pen / fp_den, fp_cap)) if fam_pen > ZERO else ZERO", "fp_ded = _q(fam_pen / fp_den) if fam_pen > ZERO else ZERO", "test_all_12_scenarios_exact"),
    ("O08_zero_enh_ded", "enh_ded = _q(enh_int * enh_rate)", "enh_ded = ZERO", "test_all_12_scenarios_exact"),
    ("O09_drop_deemed_div", "normal_total = fp_net + gift_taxable + enh_net + deemed_div", "normal_total = fp_net + gift_taxable + enh_net", "test_all_12_scenarios_exact"),
    ("O10_drop_115bb", "if w115bb > ZERO:", "if False:", "test_all_12_scenarios_exact"),
    ("O11_drop_115bbj", "if w115bbj > ZERO:", "if False:", "test_all_12_scenarios_exact"),
    ("O12_swap_bb_bucket_name", '{"bucket": "WINNINGS_115BB", "amount": _fmt(w115bb), "tax": _fmt(w115bb * rate_bb)}', '{"bucket": "WINNINGS_115BB", "amount": _fmt(w115bb), "tax": "0.00"}', "test_all_12_scenarios_exact"),
    ("O13_zero_bbj_tax", '{"bucket": "ONLINE_GAMES_115BBJ", "amount": _fmt(w115bbj), "tax": _fmt(w115bbj * rate_bbj)}', '{"bucket": "ONLINE_GAMES_115BBJ", "amount": _fmt(w115bbj), "tax": "0.00"}', "test_all_12_scenarios_exact"),
    ("O14_bypass_immovable_block", "if immov:", "if False:", "test_blocks_immovable_gift_unknown_period_bad_inputs"),
    ("O15_allow_unknown_keys", "if unknown:", "if False:", "test_blocks_immovable_gift_unknown_period_bad_inputs"),
    ("O16_allow_bad_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":', "if False:", "test_blocks_immovable_gift_unknown_period_bad_inputs"),
    ("O17_allow_bad_regime", 'if regime not in ("NEW", "OLD"):', "if False:", "test_blocks_immovable_gift_unknown_period_bad_inputs"),
    ("O18_allow_bad_immov_bool", "if not isinstance(immov, bool):", "if False:", "test_blocks_immovable_gift_unknown_period_bad_inputs"),
    ("O19_allow_bad_exempt_bool", "if not isinstance(exempt_gift, bool):", "if False:", "test_blocks_immovable_gift_unknown_period_bad_inputs"),
    ("O20_fake_approved_claim", '"approved": False,', '"approved": True,', "test_all_12_scenarios_exact"),
]


def _run(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / "test_pack.py")], capture_output=True, text=True, timeout=30)


def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "OSRC_FY2526"
        shutil.copytree(PACK_DIR, work, ignore=shutil.ignore_patterns("__pycache__"))
        if _run(work).returncode != 0:
            print("BASELINE FAILED")
            return 1
        print("BASELINE: PASS")
        if _run(work).returncode != 0:
            print("NOOP KILLED")
            return 1
        print("NOOP: SURVIVED")
        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in src, f"Anchor missing for {mid}"
            (work / "reference_model.py").write_text(src.replace(old, new, 1), encoding="utf-8")
            if _run(work).returncode != 0:
                killed += 1
                print(f"KILLED {mid} by {attr}")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
