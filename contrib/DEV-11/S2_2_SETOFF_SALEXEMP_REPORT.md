# DEV-11 S2.2 Report: `SETOFF_FY2526` Adapter/Discovery + `SALEXEMP_FY2526` Head Pack

- **Date:** 2026-12-15
- **Owner:** `DEV-11` (`neon/work`)
- **Packages Touched:** `rulepacks/SETOFF_FY2526/`, `rulepacks/SALEXEMP_FY2526/` (new)
- **Status:** `DRAFT_UNAPPROVED` (all claim flags strictly `false`; 0 of 30 golden cases independently CA approved)
- **Seal Check:** `git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`

## 1. Deliverables

1. **`SETOFF_FY2526/` (`r3` Contract & Unittest Fixes):**
   - Added real `ICI 0.1` <-> `A6` request/document bridge (`_run_ici_0_1`) in `reference_model.py` preserving all untouched `SETOFF` calculation math and `A6` API behavior while reproducing frozen `ICI_0_1/examples/valid/V08 -> V09` byte-for-byte and rejecting `I13` with `SET_OFF_AMBIGUOUS`.
   - Added `SetoffUnittestSuite` (`unittest.TestCase`) in `test_pack.py` so `python -I -B -m unittest discover -s rulepacks\SETOFF_FY2526 -p "test*.py"` discovers and runs all `164` checks plus real `ICI_0_1` contract tests, annotated preexisting test-harness random/timeout float literals with `# not money`, and updated `MANIFEST.sha256` (`17` lines).
2. **`SALEXEMP_FY2526/` (`43` files + `MANIFEST.sha256`):**
   - Built standard salary head pack covering multi-employer aggregation with single taxpayer `s.16(ia)` standard deduction (`NEW 75000.00`, `OLD 50000.00`), `s.16(iii)` professional tax (`OLD` cap `2500.00`), `s.10(13A)` Rule 2A HRA exemption (`OLD` only), clamping at `0.00`, and `SCOPE_BLOCKED` on `has_unmodelled_exemptions_or_perquisites`.
   - All legal amounts live in `rules.json` with `ITA_1961` + `ITA_2025: UNMAPPED` citations and honest `MEMORY_ONLY`/`PRIMARY_TEXT_READ` reading levels.

## 2. Exact Commands Run & Results

| Check | Command (`python -I -B ...` from `<repo>`) | Observed Result |
|---|---|---|
| `SETOFF_FY2526` contract probe | `rulepacks\SETOFF_FY2526\contract_probe.py` | `PROBE RESULT: OK` (`V08` reproduces `V09` exactly; `I13` -> `SET_OFF_AMBIGUOUS`) |
| `SETOFF_FY2526` unittest discover | `-m unittest discover -s rulepacks\SETOFF_FY2526 -p "test*.py"` | `Ran 2 tests in 3.465s`, `OK` (`164/164` + real `ICI_0_1` contract suite) |
| `SETOFF_FY2526` mutations | `rulepacks\SETOFF_FY2526\check_mutations.py` | `MUTATION: planted 54, killed 54, survivors: none` |
| `SALEXEMP_FY2526` unittest/oracle/golden | `-m unittest discover -s rulepacks\SALEXEMP_FY2526 -p "test*.py"` | `Ran 6 tests in 0.029s`, `OK` (`14` valid, `16` invalid, `14` scenarios, Fraction oracle, all `30` golden cases + `ICI_0_1`, `40` seeded trials) |
| `SALEXEMP_FY2526` mutations | `rulepacks\SALEXEMP_FY2526\check_mutations.py` | `mutants planted: 25, killed: 25` |
| `SALEXEMP_FY2526` manifest | `make_manifest.py --check` & `integration\make_manifest.py --check` | `manifest OK: 43 file(s)` (both tools) |
| `PACK_MANIFEST_V1` 5-pack + 6-contract | `verify_repo_bindings` across `HPOS`, `SALEXEMP`, `SETOFF`, `DEDVIA`, `LIABILITY` + 6 contracts | `LIVE 5-PACK + 6-CONTRACT BINDING OK: True` |
| Other packs & tools regressions | `HPOS` (`96`), `DEDVIA` (`211`), `LIABILITY` (`35`), `integration` (`20`) | All `OK` (`0` failures) |
| Repo hygiene scanner | `integration\scan_repo.py` | `scan_repo: CLEAN (0 findings)` |

## 3. Gaps & What I Did NOT Do

- See `rulepacks/SALEXEMP_FY2526/GAPS.md` (`G-SAL-01`..`G-SAL-03`) and `rulepacks/SETOFF_FY2526/GAPS.md`.
- **What I did NOT do:**
  - Did NOT modify `SETOFF_FY2526` core set-off rules or numeric outputs.
  - Did NOT wire end-to-end pipeline orchestration or run all 30 golden cases end-to-end yet (`S3` `ASSEMBLER_FY2526` scope).
  - Did NOT obtain independent CA sign-off or measure performance on the Oracle VM.
