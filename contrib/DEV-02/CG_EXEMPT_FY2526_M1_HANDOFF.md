# CG_EXEMPT_FY2526 M1 Handoff (DEV-02)

## 1. How to Run
- Pure Python 3 stdlib (`rulepacks/CG_EXEMPT_FY2526/reference_model.py`).
- Entry points: `run(doc, params=None, readings=None)`, `compute(...)`, `run_json(text_or_bytes)`.
- Test command: `python3 -I -B -m unittest discover -s rulepacks/CG_EXEMPT_FY2526 -p 'test*.py' -v`
- Manifest check: `python3 -I -B rulepacks/CG_EXEMPT_FY2526/make_manifest.py --check`
- Mutation check: `python3 -I -B rulepacks/CG_EXEMPT_FY2526/check_mutations.py`

## 2. How to Extend to Another Tax Year
- Add `params/FY<next>.json` updating period/dates, statutory ceilings (`L_54_MAX_COST_CAP`, `L_54F_MAX_COST_CAP`, `L_54EC_MAX_CAP`), time windows, and supported section list.

## 3. Adapters (`reference_model.py`, Section 8)
- `from_return_input(return_input)`: Flags `missing_exempt_details=True` (`EXEMPTION_SCHEDULE_MISSING`) whenever `screening.capital_gains=true` without an exemption claim array.
- `to_ici_part(result, template_ici=None)`: Patches `heads.capital_gains` with `remaining_taxable_by_bucket` across `SINGLE` and `DUAL` ICI 0.1.0 documents.

## 4. Known Traps & Top 3 Review Priorities
1. **Post-filing lock-in NOT tracked:** 3-year lock-in (`54`/`54B`/`54F`), 5-year lock-in (`54EC`), and unutilized CGAS reversal in year +2/+3 are NOT tracked across years (`tracking_post_filing_lockin=false`).
2. **Rs 10 Cr cap ordering on `s.54F`:** Cap is applied to house cost *before* proportionate division `(gain * min(cost, 10Cr) / net_consideration)` per Finance Act 2023.
3. **`RD-CGX-01` & `RD-CGX-02`:** Pre-sale construction start (`STRICT_POST_TRANSFER_ONLY` vs `ALLOW_PRE_SALE_IF_WITHIN_3Y`) and multi-bucket `54EC` Rs 50L allocation priority need CA verification (`OPEN_QUESTIONS`).
