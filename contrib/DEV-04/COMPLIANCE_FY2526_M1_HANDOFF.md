# COMPLIANCE_FY2526 M1 - HANDOFF (DRAFT_UNAPPROVED)

## 1. How to Run
```text
python3 -I -B -m unittest discover -s rulepacks/COMPLIANCE_FY2526 -p 'test*.py' -v
python3 -I -B rulepacks/COMPLIANCE_FY2526/check_mutations.py
python3 -I -B rulepacks/COMPLIANCE_FY2526/make_manifest.py --check
```
Entrypoints in `rulepacks/COMPLIANCE_FY2526/reference_model.py`: `run`, `run_json`, `compute`, `from_return_input`, `to_ici_part`.

## 2. Extending to Another Year
Add `params/FY2026-27.json` (and update `sources.json`), updating `P_EXPECTED_PERIOD`, `P_EXPECTED_ACT`, `L_AY_START_DATE`, `L_FY_END_DATE`, `L_234C_SCHEDULE_STANDARD`, `L_234C_SCHEDULE_PRESUMPTIVE`, and `L_BASIC_EXEMPTION_BY_REGIME_AGE`. Zero Python code edits needed.

## 3. Adapters & Contracts
- `from_return_input(return_input, tax_summary)`: maps `RETURN_INPUT_V1` dates (`due_date`, `filing_date`) and `credits` (`tds`, `tcs`) cleanly; returns `UPSTREAM_TAX_INPUT_MISSING` (`SCOPE_BLOCKED`) when upstream `tax_summary` is omitted.
- `to_ici_part(result, template_ici=None)`: passes `ICI 0.1` documents untouched or returns compliance totals summary fragment (`all claims false`).

## 4. Known Traps & Top 3 Review Items
1. **Rule 119A part-month boundaries:** Checked end-to-end across month-end (`Jul 31 -> Aug 31 = 1m`, `Sep 1 = 2m`), mid-month (`Sep 15 -> Oct 15 = 1m`, `Oct 16 = 2m`), and `Apr 1` (`234B`), plus downward floor to whole multiples of Rs `100` (`0.01 -> 0.00`, `99.99 -> 0.00`, `100.00 -> 100.00`).
2. **`OQ-COMP-01` (`RD-COMP-01`):** CA review required on *Prannoy Roy* SC stop-clock vs ITD strict reading for Self-Assessment Tax paid after `due_date` and before `filing_date`.
3. **`OQ-COMP-02` / `OQ-COMP-03`:** Confirm `234F` voluntary filing below BEL (`TI <= BEL`) and `s.234B(2)` SAT allocation order (`tax shortfall` vs `interest first`).
