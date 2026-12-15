# DEV-11 S1.3 Report: `ICI_0_1_1` Contract

- **Date:** 2026-12-15
- **Owner:** `DEV-11` (`neon/work`)
- **Contract Directory:** `rulepacks/_contracts/ICI_0_1_1/`
- **Status:** `DRAFT_UNAPPROVED` (0 of 30 golden cases and 0 of 12 ITR-form cases independently CA approved; all 8 claim flags strictly `false`; frozen `rulepacks/_contracts/ICI_0_1/` untouched)
- **Seal Check:** `git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`

## 1. Deliverables Built (49 files + MANIFEST.sha256)

- Documentation & Metadata: `SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `pack.json`, `sources.json`
- Schema & Reference Bridge: `ici_0_1_1.schema.json` (with `x-parameters`), `reference_model.py` (`parse_strict_json`, `validate`, `validate_json`, `upgrade_from_0_1`, `downgrade_to_0_1`, `compute`, `run`, `run_json`), `make_manifest.py`
- Vectors & Tests: `scenarios.json` (14 hand-derived vectors), `examples/valid/V01..V16` (16 valid fixtures), `examples/invalid/I01..I20` (20 invalid fixtures), `test_pack.py` (8 test methods including 0.1->0.1.1 lossless upgrade across all 17 valid frozen `ICI_0_1` examples, `LossyDowngradeError` safety checks, Fraction oracle, leap-day age attainment checks, hostile JSON/Python attacks, and 40-trial seeded property tests), `check_mutations.py` (28 single-change mutants)

## 2. Exact Commands Run & Results

| Check | Command (`python -I -B ...` from `<repo>`) | Observed Result |
|---|---|---|
| `ICI_0_1_1` unit/oracle/interop tests | `-m unittest discover -s rulepacks\_contracts\ICI_0_1_1 -p "test*.py"` | `Ran 8 tests in 0.058s`, `OK` (all 17 valid `ICI_0_1` examples upgraded & re-verified cleanly) |
| `ICI_0_1_1` mutation harness | `rulepacks\_contracts\ICI_0_1_1\check_mutations.py` | `mutants planted: 28, killed: 28` |
| Manifest generate & verify (local) | `rulepacks\_contracts\ICI_0_1_1\make_manifest.py --check` | `manifest OK: 49 file(s)` |
| Manifest verify (central tool) | `integration\make_manifest.py --dir rulepacks\_contracts\ICI_0_1_1 --check` | `manifest OK: 49 file(s)` |
| Repo hygiene scanner | `integration\scan_repo.py` | `scan_repo: CLEAN (0 findings)` |
| `integration` tests | `-m unittest discover -s integration\tests -p "test*.py"` | `Ran 20 tests in 1.409s`, `OK` |
| `RETURN_INPUT_V1` tests | `-m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1 -p "test*.py"` | `Ran 6 tests in 0.040s`, `OK` |
| `COMPUTE_RESULT_V1` tests | `-m unittest discover -s rulepacks\_contracts\COMPUTE_RESULT_V1 -p "test*.py"` | `Ran 7 tests in 0.124s`, `OK` |
| `ICI_0_1` tests (frozen) | `-m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | `Ran 51 tests in 0.282s`, `OK` |
| `DEDVIA_FY2526` tests | `-m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | `Ran 211 tests in 2.263s`, `OK` |
| `SETOFF_FY2526` tests | `rulepacks\SETOFF_FY2526\test_pack.py` | `TESTS: passed 164/164` (`p95 0.654 ms` single-thread compute only; NOT VM claim) |

## 3. Peer-Check Items Resolved & Guarded (`DEV-03`)

- **Filing context & belated guard (`PC-04`, `PC-05`, `R16`):** `filing_context` checks strict `return_section` <-> `filing_timeliness` coupling (`139(4)` -> `BELATED`) and rejects `regime_option.OLD == "AVAILABLE"` under `BELATED` returns.
- **Lossless pass-through (`PC-02`, `PC-03`, `PC-06`, `PC-08`, `PC-11`, `PC-17`):** Adds optional `capital_gains.loss_remaining`, `business_profession.flags`, `STCG_NORMAL`, `ONLINE_GAMES_115BBJ`, and `document_id`/`parent_document_id`/`provenance`.
- **Fail-closed downgrade guard:** `downgrade_to_0_1()` strips pure metadata when safe and raises `LossyDowngradeError` (`LOSSY_DOWNGRADE`) rather than silently dropping non-zero `loss_remaining`, active business flags, or `0.1.1`-only buckets.

## 4. Gaps & What I Did NOT Do

- See `rulepacks/_contracts/ICI_0_1_1/GAPS.md` (`G-ICI11-01`..`G-ICI11-04`).
- **What I did NOT do:**
  - Did NOT modify frozen `rulepacks/_contracts/ICI_0_1/` or upgrade `DEDVIA_FY2526` / `SETOFF_FY2526` in place (`S2`/`S3` scope).
  - Did NOT run `app\tests\run_all.py` again on this pure-contract step (baseline already recorded in `S1_2`; no files in `app/` touched).
  - Did NOT obtain independent CA sign-off or measure performance on the Oracle VM.
