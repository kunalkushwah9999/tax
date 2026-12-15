# DEV-11 S2.1 Report: Promote & Harden `HPOS_FY2526` and `LIABILITY_FY2526`

- **Date:** 2026-12-15
- **Owner:** `DEV-11` (`neon/work`)
- **Promoted Packs:** `rulepacks/HPOS_FY2526/`, `rulepacks/LIABILITY_FY2526/`
- **Also Updated (`integration`):** `integration/scan_repo.py` (`PRIMARY_TEXT_NO_DATE` now recognizes `checked_on` alongside `date_read` so `HPOS_FY2526`, `LIABILITY_FY2526`, and `ICI_0_1` source schemas remain intact) + `integration/MANIFEST.sha256`
- **Status:** `DRAFT_UNAPPROVED` (all claim flags strictly `false`; calculation arithmetic unchanged across every golden/property vector)
- **Seal Check:** `git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`

## 1. Fixes Applied During Promotion (`DEV-01` / `DEV-04` QA Defects & Layout)

1. **`HPOS_FY2526/` (`39` files + `MANIFEST.sha256`):**
   - Added standard pack-layout files: `SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `reference_model.py` (`run`, `run_json`, `compute`), `scenarios.json` (`23`), `examples/valid` (`15`), `examples/invalid` (`8`), `make_manifest.py`, `MANIFEST.sha256`.
   - Fixed `reference_impl.py` (`json.load(..., parse_float=Decimal)`).
   - Fixed `sources.json` (`url: null` removing `drive:` reference, normalized `OFFICIAL_SUMMARY_READ` -> `SECONDARY_SOURCE` with `[official summary]` retained in `note` per `DEF-002`).
   - Updated `check_mutations.py` so `mutation_results.json` is written only when an output path argument is passed (`LIABILITY` parity).
   - Added `test_pack_layout_and_real_ici_wiring` wiring live `HPOS` outputs into frozen `ICI_0_1`.
2. **`LIABILITY_FY2526/` (`40` files + `MANIFEST.sha256`):**
   - Added standard pack-layout files: `SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `reference_model.py`, `scenarios.json` (`22`), `examples/valid` (`15`), `examples/invalid` (`7`), `make_manifest.py`, `MANIFEST.sha256`.
   - Fixed `reference_impl.py` (`importlib.util.spec_from_file_location` sharing `sys.modules["ici_check"]` cleanly without non-stdlib top-level import; `json.load(..., parse_float=Decimal)`).
   - Moved hardcoded `1900`/`2200`/`100` span bounds from `ici_check.py` into `rules.json` under `R-LIAB-01` parameters (`span_start_min`, `span_start_max`, `span_modulo`) and added `parse_float=Decimal`.
   - Replaced raw JSON float `1200000.0` in `V-LIAB-078` / `ici_examples.json` (`I02`) with JSON integer `1200000` (testing `BAD_MONEY` while float `1.5` stays tested in `test_pack.py`), annotated test floats with `# not money`, and normalized `sources.json` (`url: null` for `drive:` entries, `OFFICIAL_SUMMARY_READ` -> `SECONDARY_SOURCE` per `DEF-002`).
   - Added `test_pack_layout_and_ici_parity` proving vendored `ici_check.validate` matches frozen `ICI_0_1` across all 17 valid and 22 invalid examples.

## 2. Exact Commands Run & Results

| Check | Command (`python -I -B ...` from `<repo>`) | Observed Result |
|---|---|---|
| `HPOS_FY2526` tests | `-m unittest discover -s rulepacks\HPOS_FY2526 -p "test*.py"` | `Ran 96 tests in 0.194s`, `OK` |
| `HPOS_FY2526` mutations | `rulepacks\HPOS_FY2526\check_mutations.py` | `mutants planted: 42, killed: 42` |
| `HPOS_FY2526` manifest | `rulepacks\HPOS_FY2526\make_manifest.py --check` | `manifest OK: 39 file(s)` |
| `LIABILITY_FY2526` tests | `-m unittest discover -s rulepacks\LIABILITY_FY2526 -p "test*.py"` | `Ran 35 tests in 0.235s`, `OK` |
| `LIABILITY_FY2526` mutations | `rulepacks\LIABILITY_FY2526\check_mutations.py` | `mutants planted 63, killed 63, survived []` |
| `LIABILITY_FY2526` manifest | `rulepacks\LIABILITY_FY2526\make_manifest.py --check` | `manifest OK: 40 file(s)` |
| `integration` tests + mutations | `unittest discover -s integration\tests` & `check_mutations.py` | `Ran 20 tests`, `OK`; `mutants planted: 30, killed: 30` |
| `PACK_MANIFEST_V1` live 4-pack binding | `verify_repo_bindings` across 6 contracts + 4 rulepacks | `LIVE 4-PACK + 6-CONTRACT BINDING OK: True` (`[]`) |
| Repo hygiene scanner | `integration\scan_repo.py` | `scan_repo: CLEAN (0 findings)` |

## 3. Gaps & What I Did NOT Do

- See `rulepacks/HPOS_FY2526/GAPS.md` (`G-HPOS-01`..`G-HPOS-03`) and `rulepacks/LIABILITY_FY2526/GAPS.md` (`G-LIAB-01`..`G-LIAB-04`).
- **What I did NOT do:**
  - Did NOT alter calculation formulas or tax numbers in `HPOS_FY2526` or `LIABILITY_FY2526`.
  - Did NOT modify `SETOFF_FY2526` discoverability or build `SALEXEMP_FY2526` / `ASSEMBLER_FY2526` yet (`S2.2` / `S3`).
  - Did NOT obtain independent CA sign-off.
