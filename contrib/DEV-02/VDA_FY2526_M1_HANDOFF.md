# VDA_FY2526 M1 Handoff (DEV-02)

## 1. How to Run
- Pure Python 3 stdlib (`rulepacks/VDA_FY2526/reference_model.py`).
- Entry points: `run(doc, params=None, readings=None)`, `compute(...)`, `run_json(text_or_bytes)`. Returns `CALCULATED_UNAPPROVED` or `SCOPE_BLOCKED`.
- Test command: `python3 -I -B -m unittest discover -s rulepacks/VDA_FY2526 -p 'test*.py' -v`
- Manifest check: `python3 -I -B rulepacks/VDA_FY2526/make_manifest.py --check`
- Mutation check: `python3 -I -B rulepacks/VDA_FY2526/check_mutations.py`

## 2. How to Extend to Another Tax Year
- Add `params/FY<next>.json` updating `P_EXPECTED_PERIOD`, `P_FY_START`, `P_FY_END`, `L_VDA_RATE_115BBH`, and `s.194S` / `ITA_2025` parameters without code edits.

## 3. Adapters (`reference_model.py`, Section 8)
- `from_return_input(return_input)`: Inspects `screening.vda_income`. Since `RETURN_INPUT_V1` v1.0 has no VDA exchange statement schedule, flags `missing_vda_details=True` so `run()` fails closed with `VDA_LEDGER_MISSING`.
- `to_ici_part(result, template_ici=None, add_tds_credit=True)`: Writes `VDA_115BBH` identically into `heads.capital_gains.special` (both `NEW` and `OLD` in `DUAL` documents per `ICI 0.1.1 PC-14`) and increments `credits.tds` cleanly.

## 4. Known Traps & Top 3 Review Priorities
1. **Strict transfer-level loss quarantine:** Loss on one transfer (`BTC_PM`) NEVER offsets positive gain on another transfer (`BTC_AM`) - verify CA agreement with exchange fee/lot grouping rules (`OQ-VDA-01`).
2. **INR-only boundary:** Foreign-currency VDA rows fail closed (`FOREIGN_CURRENCY_NOT_MODELLED`); `Rule 115` FX conversion belongs upstream.
3. **Non-transfer income excluded:** Mining, staking, airdrops, gifts, and hard forks block cleanly (`VDA_NON_TRANSFER_NOT_MODELLED`) and await CA review (`OQ-VDA-02`).
