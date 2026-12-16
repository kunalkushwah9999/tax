# U3 Handoff - Explainable Step Workings Model (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. Workings Step Structure (Schema-Compatible Inside `COMPUTE_RESULT_V1`)

Each element in `result["workings"]` preserves the closed `COMPUTE_RESULT_V1` `workingStep` top-level keys (`step_id`, `pack_id`, `regime`, `rule_id`, `label`, `values`) and preserves all legacy scalar fields inside `values`, while adding:
- `values.inputs`: `{field: "0.00", ...}` (strict ASCII money strings entering that step)
- `values.outputs`: `{field: "0.00", ...}` (strict ASCII money strings exiting that step)
- `values.parameters`: `[{"id": str, "value": str, "citations": [str, ...], "reading_level": str}, ...]`
- `values.pii_redacted`: `true`

Stages appear sequentially (`W-0001..`): `SALPERQ_FY2526 -> SALEXEMP_FY2526 -> HPOS_FY2526 (NEW, OLD) -> SETOFF_FY2526 -> [DEDVIA_FY2526] -> LIABILITY_FY2526`.

## 2. How to Verify

```cmd
python -I -B -m unittest discover -s rulepacks\ASSEMBLER_FY2526 -p "test*.py"
python -I -B rulepacks\ASSEMBLER_FY2526\check_mutations.py
python -I -B integration\run_all_tests.py
```

## 3. Next Task

- **`U4` — Local Pre-Push Gate:** Build `integration\prepush.py` and `integration\prepush.cmd` checking clean git status, `taxdesk` seal, `run_all_tests`, `scan_repo`, all pack/contract `make_manifest --check`, and `DEV-11` path boundaries, with unit tests and `>= 20` mutants.
