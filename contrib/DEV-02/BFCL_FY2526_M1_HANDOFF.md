# BFCL_FY2526 M1 Handoff (DEV-02)

## 1. How to Run
- Pure Python 3 stdlib only (`rulepacks/BFCL_FY2526/reference_model.py`).
- Compute from Python dict: `run(doc, params=None, readings=None)` (alias `compute(...)`), or strict UTF-8 JSON bytes/str: `run_json(text_or_bytes)`. Never raises; returns `status="SCOPE_BLOCKED"` on validation/scope errors or `"CALCULATED_UNAPPROVED"` on valid inputs.
- Test command (in-repo or fresh zip unpack): `python3 -I -B -m unittest discover -s rulepacks/BFCL_FY2526 -p 'test*.py' -v`
- Manifest verify: `python3 -I -B rulepacks/BFCL_FY2526/make_manifest.py --check`
- Mutation check: `python3 -I -B rulepacks/BFCL_FY2526/check_mutations.py`

## 2. How to Extend to Another Tax Year
- Add a new `params/FY<next>.json` updating `P_EXPECTED_PERIOD`, `P_CURRENT_ASSESSMENT_YEAR`, `L_BFCL_CARRY_FORWARD_YEARS`, target buckets, and readings. No code edits needed unless `s.74` / `s.80` / `ITA_2025` s.111 rules structurally change (e.g., if FY2026-27 runs under `ITA_2025`).

## 3. Adapters (`reference_model.py`, Section 8)
- `from_return_input(return_input: dict) -> dict`: Extracts `taxpayer` and `period`/`act`. Since `RETURN_INPUT_V1` v1.0 carries only `screening.brought_forward_losses: bool` without an itemized BFCL schedule, sets `missing_bfcl_details=True` when flagged so `run()` fails closed with `BROUGHT_FORWARD_LEDGER_MISSING`.
- `to_ici_part(result: dict, template_ici: dict | None = None) -> dict`: Patches `heads.capital_gains` and `set_off.{applied, carry_forward_out}` in both `SINGLE` and `by_regime` `DUAL` ICI 0.1.0 shapes.

## 4. Known Traps & Top 3 Review Priorities
1. **`RD-BFCL-01` (`BELATED` return s.80 handling):** Defaults to strict statutory disallowance (`DISALLOW_BELATED`) while populating `ALLOW_PROVISIONAL` in `workings.alternative_total["BFCL:RD-BFCL-01"]` (`MEMORY_ONLY` / `NEEDS_VERIFICATION` `OQ-BFCL-01`).
2. **`RD-BFCL-03` (`RESTRICTED_LTCL_FIRST` vs `OLDEST_AY_FIRST_FIFO`):** When Year-8 expiring `STCL` (`AY2018-19`) and newer `LTCL` (`AY2024-25`) compete for limited LTCG (`BF-14`), saving expiring Year-8 `STCL` preserves Rs 1,00,000 of total carry-forward; CA sign-off needed on ITR utility parity (`OQ-BFCL-02`).
3. **`s.112A` Rs 1.25L threshold vs BFCL ordering:** Confirm pipeline order between `CG_FY2526` s.112A exemption and `BFCL_FY2526` absorption on `LTCG_112A` (`OQ-BFCL-03` / `G-BFCL-03`).
