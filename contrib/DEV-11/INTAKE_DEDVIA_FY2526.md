# Intake Report: DEDVIA_FY2526 (0.2.0 M2)

Date: 2026-12-16   Pack Owner: `DEV-01`   Assessed By: `DEV-11` (`neon/work`)   Decision: **HOLD / BLOCKED ON GATE FAILURE** (M2 `80EEB` NOT wired; `DEDVIA_FY2526` untouched)

## 1. Gate Outcome Summary

Re-running `integration\engine\pack_intake.py` against `rulepacks/DEDVIA_FY2526` (`pack_version: 0.2.0`, `milestone: M2`, `DRAFT_UNAPPROVED`, all `6` claim flags `false`) exits with code `1` (`FAIL`), even though the pack's own unit suite (`235` tests), mutation suite (`115/115`), and manifest check (`44` files) pass cleanly. Per repo ownership (`R18` / `F-A`) and Step 4b intake policy, `rulepacks/DEDVIA_FY2526/**` was NOT edited and M2 `80EEB` wiring in `ASSEMBLER_FY2526` is held until upstream remediation lands on `main`.

## 2. Verbatim `pack_intake.py` Output (`EXIT=1`)

Command:
```cmd
python -I -B integration\engine\pack_intake.py rulepacks\DEDVIA_FY2526
```

Verbatim output:
```text
PACK INTAKE: DEDVIA_FY2526 -> FAIL
CHECK                  | STATUS | DETAIL
-----------------------+--------+-----------------------------------------
1_LAYOUT               | PASS   | all 13 files + examples (valid=14, invalid=14)
2_PACK_JSON_CLAIMS     | PASS   | id=DEDVIA_FY2526 v=0.2.0 DRAFT_UNAPPROVED claims=6 (all false)
3_MANIFEST_BOTH_WAYS   | PASS   | both-ways verified: 44 files == 44 manifest entries
4_CITATIONS_READING    | PASS   | 40 cited param/reading items verified
5_NO_FLOAT_OR_NET_EXEC | FAIL   | check_mutations.py:258 bare float literal without '# not money'; check_mutations.py:261 bare float literal without '# not money'; test_pack.py:896 bare float literal without '# not money'; test_pack.py:917 bare float literal without '# not money'; test_pack.py:920 bare float literal without '# not money'
6_RUN_HOSTILE_INPUTS   | FAIL   | invalid/I04_duplicate_key.input.json wrongly CALCULATED_UNAPPROVED
7_OUTPUT_CONTRACTS     | PASS   | valid=14, CR=0, ICI01=0, deps=[], claims=false
READING-LEVEL HISTOGRAM: PRIMARY_TEXT_READ=0, EXCERPT=4, SECONDARY_SOURCE=28, OFFICIAL_SUMMARY_READ=3, MEMORY_ONLY=0, NEEDS_VERIFICATION=5
```

## 3. Standalone Pack Checks (`PASS`)

| Check | Command (`python -I -B ...`) | Observed Result |
|---|---|---|
| Pack unit tests | `-m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | `Ran 235 tests in 6.235s` -> `OK` |
| Manifest verification | `rulepacks\DEDVIA_FY2526\make_manifest.py --check` | `manifest OK: 44 file(s)` |
| Mutation suite | `rulepacks\DEDVIA_FY2526\check_mutations.py` | `baseline (unmutated copy): PASS in 7.2s`; `planted 115, killed 115, survived 0, patch errors 0` |

## 4. Root Causes & Remediation Split

1. **`5_NO_FLOAT_OR_NET_EXEC` (`DEV-01` pack test/mutation tooling):** Test/timing float literals in `rulepacks/DEDVIA_FY2526/check_mutations.py:258,261` and `rulepacks/DEDVIA_FY2526/test_pack.py:896,917,920` lack trailing `# not money` comments required by `pack_intake.py` / `scan_repo.py` AST float checks. (`runtime reference_model.py` has no bare float violations.)
2. **`6_RUN_HOSTILE_INPUTS` (`I04_duplicate_key.input.json` vs `pack_intake.py` dict parsing):** `examples/invalid/I04_duplicate_key.input.json` places duplicate `"ici_version": "0.1.0"` lines at top-level JSON text to test raw duplicate-key rejection. In `pack_intake.py`, Gate 6 reads `examples/invalid/*.json` through `json.loads(..., parse_float=Decimal)` without `object_pairs_hook`, which collapses duplicate keys into a normal Python dict before calling `run(doc)`, causing `run(idoc)` to return `CALCULATED_UNAPPROVED`.
3. **Wire Status (`ASSEMBLER_FY2526`):** Already-wired Stage A `DEDVIA_FY2526` behavior (`run_all_tests.py` `16/16` suites) remains intact and untouched. New M2 `80EEB` (`deductions.chapter_via.claims["80EEB"]` + context) is NOT wired into `ASSEMBLER_FY2526` / `RETURN_INPUT_V1` while `pack_intake.py` fails (`overall_ok: false`).
4. **Proposed Routing (`DEV-01` + `DEV-11` `U5`):**
   - `DEV-01`: Add `# not money` to timing/benchmark floats in `rulepacks/DEDVIA_FY2526/{check_mutations.py,test_pack.py}` (or convert to integer milliseconds/nanoseconds).
   - `DEV-11` (candidate `U5` hardening in `integration/engine/pack_intake.py`): Parse `examples/invalid/*.json` with strict duplicate-key detection first (or call `run_json` when available on duplicate-key/float raw-text fixtures) so text-level duplicate-key invalid fixtures are handled accurately without false failures.
