"""Mutation harness for PACK_MANIFEST_V1 reference_model.py (stdlib only)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str]] = [
    (
        "M01_allow_wrong_manifest_version",
        'if doc["manifest_version"] != cfg["manifest_version"]:',
        "if False:",
    ),
    (
        "M02_allow_wrong_period",
        'if doc["period"] != cfg["period"]:',
        "if False:",
    ),
    (
        "M03_allow_wrong_ay",
        'if doc["assessment_year"] != cfg["assessment_year"]:',
        "if False:",
    ),
    (
        "M04_allow_bad_top_status",
        'if doc["status"] not in cfg["allowed_statuses"]:',
        "if False:",
    ),
    (
        "M05_allow_claim_flag_true",
        'if node[k] is not False:\n            _err(errors, "CLAIM_FLAG_MUST_BE_FALSE"',
        'if False:\n            _err(errors, "CLAIM_FLAG_MUST_BE_FALSE"',
    ),
    (
        "M06_allow_adr012_order_swap",
        'if rank < last_rank:\n                    _err(\n                        errors,\n                        "ADR012_ORDER_VIOLATION",',
        'if False:\n                    _err(\n                        errors,\n                        "ADR012_ORDER_VIOLATION",',
    ),
    (
        "M07_allow_duplicate_singleton_stage",
        'if stage in seen_singletons:\n                        _err(errors, "DUPLICATE_STAGE"',
        'if False:\n                        _err(errors, "DUPLICATE_STAGE"',
    ),
    (
        "M08_allow_bad_order_index",
        'if isinstance(oi, bool) or not isinstance(oi, int) or oi != idx:',
        "if False:",
    ),
    (
        "M09_allow_order_index_bool",
        "if isinstance(oi, bool) or not isinstance(oi, int) or oi != idx:",
        "if not isinstance(oi, int) or oi != idx:",
    ),
    (
        "M10_allow_duplicate_contract_id",
        'elif pid in seen_ids:\n                _err(errors, "DUPLICATE_PACK_ID", f"{p}.pack_id"',
        'elif False:\n                _err(errors, "DUPLICATE_PACK_ID", f"{p}.pack_id"',
    ),
    (
        "M11_skip_entrypoint_sha_check",
        'elif _sha256_file(ep_path, chunk_bytes) != entry["entrypoint_sha256"]:',
        "elif False:",
    ),
    (
        "M12_allow_bundle_sha_tamper",
        'if doc["bundle_sha256"] != expected_bundle:',
        "if False:",
    ),
    (
        "M13_allow_path_traversal",
        'if ".." in val or "\\\\" in val or ":" in val or val.startswith("/") or "//" in val:',
        "if False:",
    ),
    (
        "M14_allow_bad_entrypoint_fn",
        'if item["entrypoint_fn"] not in cfg["allowed_entrypoints"]:',
        "if False:",
    ),
    (
        "M15_allow_bad_contract_version",
        'if item["contract_version"] not in cfg["allowed_contract_versions"]:',
        "if False:",
    ),
    (
        "M16_allow_entry_period_mismatch",
        'if item["period"] != doc["period"]:',
        "if False:",
    ),
    (
        "M17_allow_unknown_field",
        'if k not in allowed:\n            _err(errors, "UNKNOWN_FIELD"',
        'if False:\n            _err(errors, "UNKNOWN_FIELD"',
    ),
    (
        "M18_allow_missing_field",
        'if k not in node:\n            _err(errors, "MISSING_FIELD"',
        'if False:\n            _err(errors, "MISSING_FIELD"',
    ),
    (
        "M19_skip_sha256_validation",
        'if not isinstance(val, str) or len(val) != length or not RE_SHA256.fullmatch(val):',
        "if False:",
    ),
    (
        "M20_skip_tampered_file_hash_check",
        'if _sha256_file(pack_dir / rel, chunk_bytes) != listed_local[rel]:',
        "if False:",
    ),
    (
        "M21_skip_unpinned_disk_file_check",
        'for extra in sorted(disk_local - set(listed_local)):\n        _err(errors, "UNPINNED_DISK_FILE"',
        'for extra in []:\n        _err(errors, "UNPINNED_DISK_FILE"',
    ),
    (
        "M22_skip_pack_json_claim_check",
        'if not isinstance(claims_obj, dict) or any(v is not False for v in claims_obj.values()):',
        "if False:",
    ),
    (
        "M23_allow_duplicate_json_keys",
        'if k in out:\n            raise InputError("DUPLICATE_KEY"',
        'if False:\n            raise InputError("DUPLICATE_KEY"',
    ),
    (
        "M24_allow_json_floats",
        'raise InputError("BAD_NUMBER", "$", f"Float literal not allowed: {token!r}")',
        "return float(token)  # not money",
    ),
    (
        "M25_skip_json_depth_limit",
        'if depth > max_depth:\n        raise InputError("BAD_JSON"',
        'if depth > max_depth + 100:\n        raise InputError("BAD_JSON"',
    ),
    (
        "M26_skip_empty_contracts_bounds",
        'if len(contracts) < cfg["min_entries"] or len(contracts) > cfg["max_entries"]:',
        "if False:",
    ),
]


def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="pm_mut_") as tmp:
        wdir = Path(tmp) / "PACK_MANIFEST_V1"
        shutil.copytree(PACK_DIR, wdir)
        target = wdir / "reference_model.py"

        for name, old, new in MUTATIONS:
            if src.count(old) != 1 and name not in ("M10_allow_duplicate_contract_id", "M11_allow_duplicate_pipeline_id"):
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
