# ITRFORM_SELECT_FY2526 M1 - HANDOFF (DRAFT_UNAPPROVED)

## 1. How to Run
```text
python3 -I -B -m unittest discover -s rulepacks/ITRFORM_SELECT_FY2526 -p 'test*.py' -v
python3 -I -B integration/engine/pack_intake.py rulepacks/ITRFORM_SELECT_FY2526
python3 -I -B rulepacks/ITRFORM_SELECT_FY2526/check_mutations.py
python3 -I -B rulepacks/ITRFORM_SELECT_FY2526/make_manifest.py --check
```
Runtime entrypoints in `rulepacks/ITRFORM_SELECT_FY2526/reference_model.py`:
- `run(doc, params=None, readings=None) -> dict` (`compute` alias)
- `run_json(raw_json, params=None, readings=None) -> dict`
- `from_return_input(return_input, context=None) -> dict`
- `to_ici_part(result, template_ici=None) -> dict`

## 2. How to Extend to Another Tax Year
1. Add `rulepacks/ITRFORM_SELECT_FY2526/params/FY2026-27.json` updating `P_EXPECTED_PERIOD`, `P_EXPECTED_ACT` (`ITA_2025` when notified forms transition), Rule 12 limits (`L_ITR1_4_*`), and `44AD`/`44ADA`/`44AE` limits (`L_44AD_*`, `L_44ADA_*`, `L_44AE_*`).
2. Pass `params=new_params` into `run(...)` without editing Python logic unless CBDT adds a brand-new exclusion category or form code.

## 3. Downstream Integration & Adapters
- `recommended_form` selects minimum complexity along `["ITR-1", "ITR-4", "ITR-2", "ITR-3"]`, while `eligible_forms` returns every legally valid form and `excluded_forms` itemizes exact exclusion codes per disallowed form.
- `from_return_input(return_input, context=None)` maps `RETURN_INPUT_V1` (`income_fy` `"2025-26"` or `"FY2025-26"`, `taxpayer.type="INDIVIDUAL"`, `screening.*` booleans) and fails closed with `SCOPE_BLOCKED` (`UPSTREAM_TOTAL_INCOME_REQUIRED` or `INFORMATION_REQUIRED_FOR_FORM_SELECTION`) whenever disambiguating values (`total_income`, `business_mode`, `ltcg_112a_amount`/`has_other_capital_gains`) are absent.

## 4. Known Traps & Invariants
1. **Strict exclusivity:** `ITR-1` (no business) and `ITR-4` (presumptive business only) can never co-exist in `eligible_forms`. `ITR-3` is always present for valid `INDIVIDUAL` profiles.
2. **Bool-as-int guard:** `bool` subclasses `int` in Python; `house_property_count` and `goods_carriages_count` explicitly reject booleans (`INVALID_INTEGER`).
3. **Notification 45/2026 & s.194N (`RD-ITR-01`, `RD-ITR-02`):** Modelled as ADR-011 readings at `NEEDS_VERIFICATION` emitting `ORDER_DEPENDENT` only when the alternate reading changes `recommended_form`.

## 5. Top Items for Lead / CA Review
1. **`OQ-ITR-01` (`RD-ITR-01`):** Human verification of bare Gazette text for CBDT Notification No. 45/2026 (`house_property_count <= 2` in ITR-1 and ITR-4).
2. **`OQ-ITR-02` (`RD-ITR-02`):** Confirm whether Rule 12(1)(ca) allows `s.194N` TDS in presumptive ITR-4 returns or forces ITR-3.
3. **`OQ-ITR-03` (`112A` zero net / loss non-CF):** Confirm edge treatment when `has_capital_gains=true`, `ltcg_112a_amount=0.00`, and no loss carry-forward is claimed.
