# S1.1 Report - RETURN_INPUT_V1 Contract (`rulepacks/_contracts/RETURN_INPUT_V1/`)

Date: 2026-12-15 IST
Mode: A (`<repo>`, branch `neon/work`, base `origin/main` `220c374`)

## 1. What was built

Delivered the `RETURN_INPUT_V1` Stage A whole-return input contract (`54` files total under `rulepacks/_contracts/RETURN_INPUT_V1/`, plus S1.1 report and handoff under `contrib/DEV-11/`): Draft 2020-12 JSON Schema (`return_input.schema.json` carrying all parameters under `x-parameters`), offline stdlib-only validator/envelope/golden-mapper (`reference_model.py`: `validate`, `validate_json`, `parse_strict_json`, `compute`, `from_golden_case`), `16` valid examples, `24` invalid examples, `5` scenario suites (`scenarios.json`), `6` unittest methods covering all `30` golden cases (`G01..G30`), HPOS/DEDVIA shapes, hostile JSON/Python attacks, `40` seeded determinism trials, `29/29` killed mutants, and verified SHA-256 manifest (`53` listed files).

## 2. Files added

- `rulepacks/_contracts/RETURN_INPUT_V1/` (`54` files):
  - `SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `sources.json`, `pack.json`, `return_input.schema.json`, `reference_model.py`, `scenarios.json`, `test_pack.py`, `check_mutations.py`, `make_manifest.py`, `MANIFEST.sha256`
  - `examples/valid/V01..V16` (`16` JSON fixtures)
  - `examples/invalid/I01..I24` (`24` JSON fixtures)
- `contrib/DEV-11/`:
  - `contrib/DEV-11/S1_1_RETURN_INPUT_REPORT.md`
  - `contrib/DEV-11/S1_1_RETURN_INPUT_HANDOFF.md`

## 3. PRE-EXISTING files modified

- `contrib/DEV-11/PROGRESS.md` — marked `S1.1` done with test/mutant/manifest counts and set `NEXT ACTION` to `S1.2`.

Zero pre-existing repo or baseline files modified outside `contrib/DEV-11/` and the new contract folder.

## 4. Tests

| suite | command | run | passed | failed | skipped | result |
|---|---|---|---|---|---|---|
| `RETURN_INPUT_V1` (NEW) | `python -I -B -m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1 -p "test*.py"` | 6 | 6 | 0 | 0 | PASS (`OK`, `0.040s`; covers `16` valid, `24` invalid, `30` golden cases `G01..G30`, HPOS/DEDVIA edges, hostile inputs, `40` seeded trials) |
| `RETURN_INPUT_V1` manifest | `python -I -B rulepacks\_contracts\RETURN_INPUT_V1\make_manifest.py --check` | 53 files | 53 | 0 | 0 | PASS (`manifest OK`, and `integration/make_manifest.py --check` `53` files OK) |
| `HPOS` scratch input cross-check | one-shot read-only check on unpacked `HPOS` `vectors.json` | 71 | 66 valid pass | 5 invalid rejected | 0 | PASS (`66/66` valid HPOS vectors validate with 0 `ERROR`s; `5` invalid HPOS inputs rejected identically) |
| `integration/tests` | `python -I -B -m unittest discover -s integration\tests -p "test*.py"` | 20 | 20 | 0 | 0 | PASS (`OK`, `1.355s`) |
| `ICI_0_1` | `python -I -B -m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | 51 | 51 | 0 | 0 | PASS (`OK`, `0.285s`) |
| `DEDVIA_FY2526` | `python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | 211 | 211 | 0 | 0 | PASS (`OK`, `2.294s`) |
| `SETOFF_FY2526` | `python -I -B rulepacks\SETOFF_FY2526\test_pack.py` | 164 | 164 | 0 | 0 | PASS (`164/164`, sandbox DUAL p95 `0.659 ms`) |
| `DEV-03/ICI_PEER_CHECK` | `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py` | 17 | 17 | 0 | 0 | PASS (`17` vectors, `12/12` self-tests) |
| `app` (S1) | `python -I app\tests\run_all.py` | 181 | 127 | 1 | 53 | Matches S0 baseline (`T-HYG-03` + `53` `SKIPPED_NO_JDK`, `0.4s`) |

## 5. Mutation checks

| target | command | planted | killed | survived | result |
|---|---|---|---|---|---|
| `RETURN_INPUT_V1` (NEW) | `python -I -B rulepacks\_contracts\RETURN_INPUT_V1\check_mutations.py` | 29 | 29 | 0 | PASS (`mutants planted: 29, killed: 29`) |

## 6. How to reproduce

From `<repo>` in `cmd.exe`:
- `python -I -B -m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1 -p "test*.py"`
- `python -I -B rulepacks\_contracts\RETURN_INPUT_V1\check_mutations.py`
- `python -I -B rulepacks\_contracts\RETURN_INPUT_V1\make_manifest.py --check`
- `python -I -B integration\scan_repo.py rulepacks\_contracts\RETURN_INPUT_V1`

## 7. Decisions

See `rulepacks/_contracts/RETURN_INPUT_V1/DECISIONS.md` (`D-RI-01`..`D-RI-05`): unified closed Stage A contract (`house_properties`, `other_sources`, optional `salary` & `chapter_via`, `credits`, `filing`) + pure `from_golden_case()` converter; `fact_status` gates `null` values; cross-check `interest.*` vs `other_sources`; schema-backed `x-parameters` with zero hardcoded legal/policy limits in Python.

## 8. Open questions

See `rulepacks/_contracts/RETURN_INPUT_V1/OPEN_QUESTIONS.md`:
- `OQ-RI-01`: `interest.*` vs `other_sources.interest_savings/deposits` overlap (double-counting `Rs 50,000.00` would overstate 30% + 4% tax by `Rs 15,600.00`; Option A enforces equality when confirmed).
- `OQ-RI-02`: `filing.return_type == "UNKNOWN"` vs `"BELATED"` (`R16`: suppresses vs warns on regime savings; golden arithmetic cases default to `UNKNOWN`).
- `OQ-RI-03`: Summary `deductions` vs `DEDVIA_FY2526` `chapter_via` proof defaults (`proof = "UNKNOWN"` yields `Rs 0.00` supportable vs `Rs 1,50,000.00` claimed `80C` = `Rs 46,800.00` tax delta under OLD 30% + cess until UI proof capture).

## 9. Gaps

See `rulepacks/_contracts/RETURN_INPUT_V1/GAPS.md` (`G-RI-01`..`G-RI-05`):
- `H` (`G-RI-01`): `RETURN_INPUT_V1` is not yet wired into downstream pack adapters (`S2`), and golden arithmetic cases have 0 of 30 independent CA approvals.
- `M` (`G-RI-02`..`G-RI-04`): statutory citations stay `NEEDS_VERIFICATION`/`MEMORY_ONLY` (`ITA_2025` `UNMAPPED`); UI progressive disclosure (`S6`) and Stage B extensions (`S9`) remain future steps.
- `L` (`G-RI-05`): golden test loads `taxdesk/golden_cases_v0.json` via repo root / cwd.

## 10. Claims check

All `claims` flags in `pack.json` and `compute()` output remain `false`; `status` stays `DRAFT_UNAPPROVED` / `CALCULATED_UNAPPROVED`.
Self-scan output:

```
python -I -B integration\scan_repo.py rulepacks\_contracts\RETURN_INPUT_V1
scan_repo: CLEAN (0 findings)
```

## 11. Seal check

Checked cleanly before S1.1 commit (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`, protected paths empty; verified again at push).

## 12. What I did NOT do

- Did not start `S1.2` (`COMPUTE_RESULT_V1`) or build `S2` pack adapters/engine host yet.
- Did not inspect primary statute texts externally (legal reading levels marked honestly as `NEEDS_VERIFICATION` / `MEMORY_ONLY`).
- Did not touch `taxdesk/`, `legacy/`, `qa/`, `.github/`, `team/`, root files, `ICI_0_1/`, `DEDVIA_FY2526/`, or `SETOFF_FY2526/`.
