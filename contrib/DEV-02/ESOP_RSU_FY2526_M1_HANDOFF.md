# ESOP_RSU_FY2526 M1 Handoff (DEV-02)

## 1. How to Run
- Pure Python 3 stdlib (`rulepacks/ESOP_RSU_FY2526/reference_model.py`).
- Entry points: `run(doc, params=None, readings=None)`, `compute(...)`, `run_json(text_or_bytes)`.
- Test command: `python3 -I -B -m unittest discover -s rulepacks/ESOP_RSU_FY2526 -p 'test*.py' -v`
- Manifest check: `python3 -I -B rulepacks/ESOP_RSU_FY2526/make_manifest.py --check`
- Mutation check: `python3 -I -B rulepacks/ESOP_RSU_FY2526/check_mutations.py`

## 2. How to Extend to Another Tax Year
- Add `params/FY<next>.json` updating `P_EXPECTED_PERIOD`, `P_FY_START`, `P_FY_END`, `L_112A_EXEMPT_THRESHOLD`, and `L_HOLDING_MONTHS_*`.

## 3. Adapters (`reference_model.py`, Section 8)
- `from_return_input(return_input)`: Fails closed with `STARTUP_DEFERRAL_NOT_MODELLED` when `screening.deferred_esop_tax=true`, and with `ESOP_SCHEDULE_MISSING` when `capital_gains` or `unlisted_equity` are true without ESOP schedule data.
- `to_ici_part(result, template_ici=None, add_perquisite_to_salary=True)`: Adds `results.perquisite_taxable` to `heads.salary.net` and writes `STCG_NORMAL`, `STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`, and `carry_forward_out`.

## 4. Known Traps & Top 3 Review Priorities
1. **`s.112A` double-count avoidance (`apply_112a_exemption`):** Upstream orchestrators combining `CG_FY2526` and `ESOP_RSU_FY2526` MUST set `apply_112a_exemption=False` so Rs 1,25,000 exemption is applied once across aggregate `LTCG_112A`.
2. **Foreign/Unlisted FMV & Currency:** Pack never computes FMV or FX rates; `UNLISTED_INDIA` and `FOREIGN_SHARE` fail closed without INR values and non-empty `valuation_source_note`.
3. **Startup Deferral Blocked:** Eligible `80-IAC` startup ESOP deferrals u/s `192(1C)` always fail closed (`STARTUP_DEFERRAL_NOT_MODELLED`).
