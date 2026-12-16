# U0.4 Handoff - DEDVIA_FY2526 M2 Intake Audit (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Reproduce

```cmd
python -I -B integration\engine\pack_intake.py rulepacks\DEDVIA_FY2526 --json
python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"
python -I -B rulepacks\DEDVIA_FY2526\check_mutations.py
python -I -B rulepacks\DEDVIA_FY2526\make_manifest.py --check
```

## 2. Unblock Criteria Before M2 (`80EEB`) Wiring

1. `DEV-01` adds `# not money` on non-money benchmark/test float literals in `rulepacks/DEDVIA_FY2526/{check_mutations.py,test_pack.py}` (and updates `DEDVIA_FY2526/MANIFEST.sha256`).
2. `pack_intake.py` `6_RUN_HOSTILE_INPUTS` either detects raw-text duplicate-key invalid fixtures (such as `I04_duplicate_key.input.json`) via strict JSON parsing / `run_json` before judging dict-level `run(doc)` fallback (`U5` hardening candidate), OR `pack_intake` re-run exits `0` (`PASS`).

## 3. Next Task

- **`U2` — `ASSEMBLER` Coverage Matrix:** Generate and commit `contrib/DEV-11/COVERAGE_MATRIX.md` + generator script + regression test across all `30` golden + `12` ITR cases.
