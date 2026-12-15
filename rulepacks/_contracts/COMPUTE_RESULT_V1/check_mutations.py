"""Mutation harness for COMPUTE_RESULT_V1 reference_model.py (stdlib only)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str]] = [
    (
        "M01_allow_claim_true",
        'if claims[k] is not False:\n                _err(errors, "CLAIM_FLAG_MUST_BE_FALSE"',
        'if False and claims[k] is not False:\n                _err(errors, "CLAIM_FLAG_MUST_BE_FALSE"',
    ),
    (
        "M02_allow_approved_status",
        'ALLOWED_STATUSES = ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED")',
        'ALLOWED_STATUSES = ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED", "APPROVED")',
    ),
    (
        "M03_skip_oversize_json_bytes_check",
        'if len(raw) > cfg["max_json_bytes"]:\n            raise InputError("BODY_TOO_LARGE"',
        'if False:\n            raise InputError("BODY_TOO_LARGE"',
    ),
    (
        "M04_skip_belated_reason_check",
        'if timeliness == "BELATED":\n        if reason != cfg["belated_suppression_code"]:',
        'if False and timeliness == "BELATED":\n        if reason != cfg["belated_suppression_code"]:',
    ),
    (
        "M05_skip_banned_belated_phrases",
        "for phrase in banned:\n                    if phrase in low:",
        "for phrase in []:\n                    if phrase in low:",
    ),
    (
        "M06_skip_order_dependent_open_q",
        'if code in ("ORDER_DEPENDENT", "READING_AMBIGUOUS"):\n                needs_open_q = True',
        'if False and code in ("ORDER_DEPENDENT", "READING_AMBIGUOUS"):\n                needs_open_q = True',
    ),
    (
        "M07_break_settlement_arithmetic",
        'if (parsed["total_tax"] - paid_dec) != (pay_dec - ref_dec):',
        "if False:",
    ),
    (
        "M08_allow_both_pay_and_refund_positive",
        "if pay_dec > ZERO and ref_dec > ZERO:",
        "if False and pay_dec > ZERO and ref_dec > ZERO:",
    ),
    (
        "M09_allow_null_taxes_paid_with_payable",
        'if net_payable is not None:\n            _err(\n                errors,\n                "SETTLEMENT_WITHOUT_TAXES_PAID",',
        'if False and net_payable is not None:\n            _err(\n                errors,\n                "SETTLEMENT_WITHOUT_TAXES_PAID",',
    ),
    (
        "M10_skip_comparison_diff_check",
        'if diff_dec != expected_diff:\n                _err(\n                    errors,\n                    "COMPARISON_DIFF_MISMATCH",',
        'if False and diff_dec != expected_diff:\n                _err(\n                    errors,\n                    "COMPARISON_DIFF_MISMATCH",',
    ),
    (
        "M11_flip_cheaper_regime_branch",
        'if new_tax < old_tax:\n                exp_cheaper = "NEW"',
        'if new_tax < old_tax:\n                exp_cheaper = "OLD"',
    ),
    (
        "M12_allow_suppressed_with_cheaper_regime",
        'if cheaper is not None:\n            _err(\n                errors,\n                "SUPPRESSED_COMPARISON_NOT_NULL",',
        'if False and cheaper is not None:\n            _err(\n                errors,\n                "SUPPRESSED_COMPARISON_NOT_NULL",',
    ),
    (
        "M13_skip_must_suppress_for_belated",
        'must_suppress = timeliness == "BELATED" or mode != "DUAL" or not inputs_complete or not both_calc',
        'must_suppress = False',
    ),
    (
        "M14_allow_empty_scope_blocked",
        'if doc["status"] == "SCOPE_BLOCKED":\n            if len(scope_blocked) == 0:',
        'if doc["status"] == "SCOPE_BLOCKED":\n            if False:',
    ),
    (
        "M15_allow_calculated_with_blocked_pack",
        'if any_reg_blocked or any_pack_blocked:\n                _err(\n                    errors,\n                    "STATUS_BLOCK_CONFLICT",',
        'if False:\n                _err(\n                    errors,\n                    "STATUS_BLOCK_CONFLICT",',
    ),
    (
        "M16_allow_duplicate_step_id",
        'if sid in seen_steps:\n                    _err(errors, "DUPLICATE_STEP_ID"',
        'if False and sid in seen_steps:\n                    _err(errors, "DUPLICATE_STEP_ID"',
    ),
    (
        "M17_allow_manifest_pack_mismatch",
        'if manifest_pairs and pack_pairs and set(manifest_pairs) != set(pack_pairs):',
        "if False:",
    ),
    (
        "M18_allow_duplicate_json_keys",
        'if k in out:\n            raise InputError("DUPLICATE_KEY"',
        'if False and k in out:\n            raise InputError("DUPLICATE_KEY"',
    ),
    (
        "M19_allow_json_float",
        'raise InputError("BAD_NUMBER", "$", f"JSON float literal not permitted: {token!r}")',
        "return Decimal(token)",
    ),
    (
        "M20_allow_json_nan",
        'raise InputError("BAD_NUMBER", "$", f"JSON non-finite constant not permitted: {token!r}")',
        "return token",
    ),
    (
        "M21_allow_bad_utf8_ignore",
        'text = raw.decode("utf-8", errors="strict")',
        'text = raw.decode("utf-8", errors="ignore")',
    ),
    (
        "M22_skip_json_depth_limit",
        'if depth > max_depth:\n        raise InputError("BAD_JSON"',
        'if depth > max_depth + 100:\n        raise InputError("BAD_JSON"',
    ),
    (
        "M23_allow_unknown_field",
        'if k not in exp_set:\n            _err(errors, "UNKNOWN_FIELD"',
        'if False:\n            _err(errors, "UNKNOWN_FIELD"',
    ),
    (
        "M24_skip_missing_required_key",
        'if k not in obj:\n            _err(errors, "MISSING_FIELD"',
        'if False:\n            _err(errors, "MISSING_FIELD"',
    ),
    (
        "M25_skip_disclaimer_check",
        'if comp["disclaimer"] != cfg["disclaimer_text"]:',
        "if False:",
    ),
    (
        "M26_drop_openapi_null_results_normalization",
        'if env["results"] is None:\n            env["results"] = {"_scope_blocked_results_null": True}',
        'if False and env["results"] is None:\n            env["results"] = {}',
    ),
    (
        "M27_allow_empty_nonempty_strings",
        'if len(val) == 0:\n        _err(errors, "EMPTY_STRING"',
        'if False:\n        _err(errors, "EMPTY_STRING"',
    ),
    (
        "M28_allow_duplicate_open_q_id",
        'if qid in seen_oq:\n                    _err(errors, "DUPLICATE_OPEN_Q_ID"',
        'if False and qid in seen_oq:\n                    _err(errors, "DUPLICATE_OPEN_Q_ID"',
    ),
    (
        "M29_allow_single_new_with_old",
        'if old_obj is not None:\n                _err(errors, "UNEXPECTED_REGIME"',
        'if False:\n                _err(errors, "UNEXPECTED_REGIME"',
    ),
    (
        "M30_allow_suppressed_with_nonempty_reason_check_removed",
        'if not isinstance(reason, str) or not RE_SUPPRESSION.fullmatch(reason):',
        "if False:",
    ),
    (
        "M31_skip_period_check",
        'if doc["period"] != cfg["period"]:',
        "if False:",
    ),
    (
        "M32_skip_sha256_len_check",
        'if len(val) != length or not RE_SHA256.fullmatch(val):',
        "if False:",
    ),
]


def main() -> int:
    src_text = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="cr_mut_") as tmp:
        work_dir = Path(tmp) / "COMPUTE_RESULT_V1"
        shutil.copytree(PACK_DIR, work_dir)
        target = work_dir / "reference_model.py"

        for name, old, new in MUTATIONS:
            if old not in src_text:
                print(f"MUTANT PATCH ERROR: {name} target not found", file=sys.stderr)
                return 2
            mutated = src_text.replace(old, new, 1)
            target.write_text(mutated, encoding="utf-8", newline="\n")
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(work_dir), "-p", "test*.py", "--failfast"],
                cwd=str(work_dir),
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
