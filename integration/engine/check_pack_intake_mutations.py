"""Semantic mutation checks for integration/engine/pack_intake.py (>= 20 mutants)."""
from __future__ import annotations

import importlib.util
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
INTAKE_PATH = ENGINE_DIR / "pack_intake.py"

MUTATIONS = [
    ("01_skip_layout_empty_check", 'elif p.stat().st_size == 0:', 'elif False:'),
    ("02_skip_valid_example_dir_check", 'if not jsons:', 'if False:'),
    ("03_allow_approved_status", 'if doc.get("status") != "DRAFT_UNAPPROVED":', 'if False:'),
    ("04_allow_true_claim_flag", 'if cv is not False:', 'if False:'),
    ("05_allow_duplicate_json_key", 'if k in out:', 'if False:'),
    ("06_allow_float_json_in_pack", 'raise IntakeError(f"Forbidden JSON float literal: {token!r}")', 'return 0'),
    ("07_allow_manifest_crlf", 'if b"\\r" in raw:', 'if False:'),
    ("08_skip_manifest_digest_compare", 'elif hashlib.sha256(target.read_bytes()).hexdigest() != digest:', 'elif False:'),
    ("09_skip_reverse_unlisted_files", 'unlisted = sorted(disk_files - listed_rel_to_pack)', 'unlisted = []'),
    ("10_skip_missing_act_2025", 'has_2025 = any(k in lb for k in ("ita_2025", "act_2025", "IT_ACT_2025"))', 'has_2025 = True'),
    ("11_skip_reading_level_check", 'if not rl:\n                        rl = r.get("reading_level")\n                    if rl in ALLOWED_READING_LEVELS:', 'if not rl:\n                        rl = r.get("reading_level")\n                    if True:'),
    ("12_allow_unknown_source_reading", 'bad.append(f"sources[{idx}] bad reading level {rl!r}")', 'pass'),
    ("13_allow_network_import", 'if root_mod in BANNED_NETWORK_MODULES or (not is_test_or_tool and root_mod in BANNED_RUNTIME_PROCESS_MODULES):', 'if False:'),
    ("14_allow_eval_import_call", 'if fn.id in ("eval", "__import__") or (not is_test_or_tool and fn.id in BANNED_DYNAMIC_CALLS):', 'if False:'),
    ("15_allow_unwaived_float_literal", 'elif isinstance(node, ast.Constant) and isinstance(node.value, float):\n                line_txt = lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else ""\n                if "# not money" not in line_txt:', 'elif isinstance(node, ast.Constant) and isinstance(node.value, float):\n                line_txt = ""\n                if False:'),
    ("16_allow_hostile_calculated_unapproved", 'if st not in ("INPUT_REJECTED", "SCOPE_BLOCKED", "ERROR"):', 'if False:'),
    ("17_allow_invalid_example_calculated", 'if isinstance(iout, dict) and iout.get("status") == "CALCULATED_UNAPPROVED":', 'if False:'),
    ("18_skip_compute_result_validate", 'if not ok_cr:', 'if False:'),
    ("19_skip_ici01_validate", 'if f_errs:', 'if False:'),
    ("20_ignore_runtime_claims_true", 'contract_issues.extend(cviol)', 'pass'),
    ("21_ignore_hostile_exception", 'hostile_issues.append(f"{hname} raised {type(exc).__name__}")', 'pass'),
    ("22_allow_manifest_symlink", 'if p.is_symlink():\n            problems.append(f"symlink forbidden on disk:', 'if False:\n            problems.append(f"symlink forbidden on disk:'),
    ("23_allow_unsorted_manifest", 'if std_order and std_order != sorted(std_order):', 'if False:'),
    ("24_skip_invalid_strict_json", '            try:\n                idoc = _parse_json_strict(ipath)', '            try:\n                idoc = json.loads(ipath.read_text(encoding="utf-8"), parse_float=Decimal)'),
]


def _load_fresh(mod_name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    orig_bytes = INTAKE_PATH.read_bytes()
    orig_src = orig_bytes.decode("utf-8")

    # Baseline check first
    base_res = unittest.TextTestRunner(verbosity=0, stream=io.StringIO()).run(
        unittest.TestLoader().discover(str(ENGINE_DIR), pattern="test_pack_intake.py")
    )
    if not base_res.wasSuccessful():
        print("Baseline test_pack_intake.py failed!", file=sys.stderr)
        return 1

    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        ign = shutil.ignore_patterns("__pycache__", "*.pyc")
        tmp_repo = Path(td)
        shutil.copytree(REPO_ROOT / "rulepacks", tmp_repo / "rulepacks", ignore=ign)
        shutil.copytree(REPO_ROOT / "integration", tmp_repo / "integration", ignore=ign)
        shutil.copytree(REPO_ROOT / "contrib", tmp_repo / "contrib", ignore=ign)

        tmp_engine = tmp_repo / "integration" / "engine"
        tmp_intake = tmp_engine / "pack_intake.py"

        # Load test module cleanly with its module namespace bound to temp pack_intake
        sys.path.insert(0, str(tmp_engine))
        tpi_mod = _load_fresh("mut_test_pack_intake", tmp_engine / "test_pack_intake.py")

        for idx, (name, old, new) in enumerate(MUTATIONS):
            assert old in orig_src, f"Mutant target missing: {name}"
            mut_src = orig_src.replace(old, new, 1)
            tmp_intake.write_bytes(mut_src.encode("utf-8"))
            try:
                mut_pi = _load_fresh(f"mut_pi_{idx}", tmp_intake)
                # Bind test module functions directly to mutated pack_intake
                tpi_mod.evaluate_pack = mut_pi.evaluate_pack
                tpi_mod.format_report_table = mut_pi.format_report_table
                tpi_mod.STANDARD_HOSTILE_INPUTS = mut_pi.STANDARD_HOSTILE_INPUTS
                suite = unittest.TestSuite([
                    tpi_mod.PackIntakeGateTests("test_gate_failures_on_mutated_temp_pack_copies"),
                ])
                res = unittest.TextTestRunner(verbosity=0, stream=io.StringIO()).run(suite)
                if not res.wasSuccessful():
                    killed += 1
                else:
                    survived.append(name)
            finally:
                tmp_intake.write_bytes(orig_bytes)

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
