# CG_FY2526 M1 Handoff (DEV-02)

- Pack: `rulepacks/CG_FY2526` (`v0.1.0`, `DRAFT_UNAPPROVED`, 0 of 30 golden cases approved, all `claims.* == false`).
- Zip: `DEV-02_CG_FY2526_M1_r1.zip`.

## 1. How to Run
```bash
python3 -I -B -m unittest discover -s rulepacks/CG_FY2526 -p "test*.py"
python3 -I -B rulepacks/CG_FY2526/check_mutations.py
python3 -I -B rulepacks/CG_FY2526/make_manifest.py --check
```

## 2. How to Extend to Another Tax Year
1. Copy `params/FY2025-26.json` to `params/TY2026-27.json` (do NOT edit Python logic).
2. Update `period`, `PP_FY_START_DATE` / `PP_FY_END_DATE`, `L_112A_EXEMPTION_LIMIT`, holding periods, and verify Income-tax Act 2025 section numbers before removing `UNMAPPED`.

## 3. Adapters & Pipeline Ownership (`ADR-012`)
- `from_lotmatch_result(lotmatch_env, stt_paid=True, stt_paid_on_acquisition=None) -> dict`: converts `LOTMATCH_FY2526` matched pairs cleanly into `CG_FY2526` rows.
- `from_return_input(return_input: dict) -> dict`: converts `RETURN_INPUT_V1` (`capital_gains_rows` optional payload; emits `CAPITAL_GAINS_INPUT_MISSING` when `screening.capital_gains == true` without rows).
- `to_ici_part(result: dict, template_ici: dict | None = None) -> dict`: populates `ICI 0.1.0` `heads.capital_gains` (`normal_rate`, `special[]` with post-exemption `LTCG_112A`) and optionally writes `STCL`/`LTCL` into `set_off.carry_forward_out`.
- `CG_FY2526` owns ALL intra-head capital-loss set-off (`s.70`). `LIABILITY_FY2526` owns resident basic-exemption shortfall absorption against 111A/112/112A.

## 4. Known Traps & Three Most Important Review Items
1. **Four ADR-011 readings (`RD-CG-01..04`):** intra-head set-off order (`ASSESSEE_BENEFICIAL` vs `REVERSE_BUCKET_ORDER`), s.112A Rs 1,25,000 exemption timing (`LOSS_BEFORE_112A_EXEMPTION` matching Schedule CG vs `EXEMPTION_112A_BEFORE_LOSS`), omitted acquisition STT on `LISTED_EQUITY` (`ASSUME_ELIGIBLE_112A` vs `CONSERVATIVE_112_NO_INDEX`), and leap-year calendar-months vs days.
2. **`brought_forward_losses` guard:** per `ADR-012` M1, non-empty brought-forward losses block with `BROUGHT_FORWARD_UNSUPPORTED` (`BFCL_FY2526` handles them in M2).
3. **Downstream `SETOFF_FY2526` boundary:** check `SETOFF_FY2526` tolerance for non-zero `heads.capital_gains.normal_rate` during Stage B wiring (`WIRING_PLAN.md` / `G-CG-04`).
