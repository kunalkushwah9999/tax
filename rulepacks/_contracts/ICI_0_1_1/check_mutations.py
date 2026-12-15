"""Mutation harness for ICI_0_1_1 reference_model.py (stdlib only)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str]] = [
    (
        "M01_allow_wrong_ici_version",
        'if "ici_version" in doc and doc["ici_version"] != cfg["ici_version"]:',
        "if False:",
    ),
    (
        "M02_allow_both_regime_and_by_regime",
        'if has_single and has_dual:\n        _add(out, "REGIME_CONFLICT"',
        'if False and has_single and has_dual:\n        _add(out, "REGIME_CONFLICT"',
    ),
    (
        "M03_allow_missing_required_key",
        'if key not in node:\n            _add(out, "MISSING_KEY"',
        'if False:\n            _add(out, "MISSING_KEY"',
    ),
    (
        "M04_allow_unknown_key",
        'if key not in allowed:\n            _add(out, "UNKNOWN_KEY"',
        'if False:\n            _add(out, "UNKNOWN_KEY"',
    ),
    (
        "M05_allow_negative_zero_money",
        'return RE_MONEY.fullmatch(value) is not None and value != "-0.00"',
        "return RE_MONEY.fullmatch(value) is not None",
    ),
    (
        "M06_allow_negative_on_unsigned_field",
        'if amt < ZERO and not signed:\n        _add(out, "NEGATIVE_NOT_ALLOWED"',
        'if False:\n        _add(out, "NEGATIVE_NOT_ALLOWED"',
    ),
    (
        "M07_allow_ay_not_next_year",
        'if fy_start is not None and ay_start is not None and ay_start != fy_start + 1:',
        "if False:",
    ),
    (
        "M08_allow_ita1961_with_tax_year",
        'if period.get("tax_year") is not None:\n            _add(out, "BAD_PERIOD", "period.tax_year"',
        'if False:\n            _add(out, "BAD_PERIOD", "period.tax_year"',
    ),
    (
        "M09_allow_ita2025_with_income_fy",
        'if period.get(k) is not None:\n                _add(out, "BAD_PERIOD", _join("period", k)',
        'if False:\n                _add(out, "BAD_PERIOD", _join("period", k)',
    ),
    (
        "M10_disable_preceding_day_age_shift",
        'shift = timedelta(days=1) if c["age_attained_on_preceding_day"] else timedelta(days=0)',
        "shift = timedelta(days=0)",
    ),
    (
        "M11_allow_age_category_mismatch",
        'if taxpayer.get("age_category") in cfg["age_categories"] and taxpayer["age_category"] != expected:',
        "if False:",
    ),
    (
        "M12_allow_dob_after_period_end",
        'if period_end is not None:\n            _add(out, "DOB_AFTER_PERIOD_END"',
        'if False:\n            _add(out, "DOB_AFTER_PERIOD_END"',
    ),
    (
        "M13_allow_duplicate_special_bucket",
        'elif b in seen:\n            if not dup_rep:\n                _add(out, "DUPLICATE_BUCKET"',
        'elif False:\n            if not dup_rep:\n                _add(out, "DUPLICATE_BUCKET"',
    ),
    (
        "M14_allow_set_off_ambiguous",
        'if negatives and applied_count > 0:\n        _add(out, "SET_OFF_AMBIGUOUS"',
        'if False:\n        _add(out, "SET_OFF_AMBIGUOUS"',
    ),
    (
        "M15_allow_chapter_via_exceeds_sections",
        'if total > sec_sum:\n            _add(out, "CHAPTER_VIA_EXCEEDS_SECTIONS"',
        'if False:\n            _add(out, "CHAPTER_VIA_EXCEEDS_SECTIONS"',
    ),
    (
        "M16_allow_139_4_non_belated",
        'if sec == "139(4)" and tim is not None and tim != "BELATED":',
        "if False:",
    ),
    (
        "M17_allow_139_1_non_ontime",
        'if sec == "139(1)" and tim is not None and tim != "ON_TIME":',
        "if False:",
    ),
    (
        "M18_allow_139_5_non_revised",
        'if sec == "139(5)" and tim is not None and tim != "REVISED":',
        "if False:",
    ),
    (
        "M19_allow_belated_old_regime_available",
        'if tim == "BELATED" and old_avail == "AVAILABLE":',
        "if False:",
    ),
    (
        "M20_allow_filed_before_dob",
        'elif dob is not None and fd < dob:\n            _add(out, "FILED_BEFORE_DOB"',
        'elif False:\n            _add(out, "FILED_BEFORE_DOB"',
    ),
    (
        "M21_allow_duplicate_business_flag",
        'elif fl in seen_flags:\n                            _add(out, "DUPLICATE_FLAG"',
        'elif False:\n                            _add(out, "DUPLICATE_FLAG"',
    ),
    (
        "M22_allow_lossy_downgrade_flags",
        'if flags:\n            raise LossyDowngradeError(',
        'if False:\n            raise LossyDowngradeError(',
    ),
    (
        "M23_allow_lossy_downgrade_loss_remaining",
        'if Decimal(lr["STCL"]) > ZERO or Decimal(lr["LTCL"]) > ZERO:',
        "if False:",
    ),
    (
        "M24_allow_lossy_downgrade_bucket",
        'if Decimal(item["amount"]) > ZERO:\n                    raise LossyDowngradeError(',
        'if False:\n                    raise LossyDowngradeError(',
    ),
    (
        "M25_allow_duplicate_json_keys",
        'if k in out:\n            raise InputError("DUPLICATE_KEY"',
        'if False:\n            raise InputError("DUPLICATE_KEY"',
    ),
    (
        "M26_allow_json_floats",
        'raise InputError("BAD_NUMBER", "$", f"Float literal not permitted: {token!r}")',
        "return Decimal(token)",
    ),
    (
        "M27_skip_json_depth_limit",
        'if depth > max_depth:\n        raise InputError("BAD_JSON"',
        'if depth > max_depth + 100:\n        raise InputError("BAD_JSON"',
    ),
    (
        "M28_allow_claim_leak",
        "claims = {k: False for k in CLAIMS_KEYS}",
        "claims = {k: (k == 'approved') for k in CLAIMS_KEYS}",
    ),
]


def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="ici11_mut_") as tmp:
        wdir = Path(tmp) / "ICI_0_1_1"
        shutil.copytree(PACK_DIR, wdir)
        target = wdir / "reference_model.py"

        for name, old, new in MUTATIONS:
            if old not in src:
                print(f"MUTANT PATCH ERROR: {name} target not found", file=sys.stderr)
                return 2
            target.write_text(src.replace(old, new, 1), encoding="utf-8", newline="\n")
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(wdir), "-p", "test*.py", "--failfast"],
                cwd=str(wdir),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
            if proc.returncode != 0:
                killed += 1
            else:
                survivors.append(name)

    planted = len(MUTATIONS)
    if survivors:
        print(f"SURVIVING MUTANTS: {survivors}", file=sys.stderr)
    print(f"mutants planted: {planted}, killed: {killed}")
    return 0 if killed == planted else 1


if __name__ == "__main__":
    raise SystemExit(main())
