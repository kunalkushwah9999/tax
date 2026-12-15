# SALPERQ_FY2526 M1 Handoff (DEV-01)

- Pack: `rulepacks/SALPERQ_FY2526` (`v0.1.0`, `DRAFT_UNAPPROVED`, 0 of 30 golden cases approved, all `claims.* == false`).
- Zip: `DEV-01_SALPERQ_FY2526_M1_r1.zip`.

## 1. How to Run
```bash
python3 -I -B -m unittest discover -s rulepacks/SALPERQ_FY2526 -p "test*.py"
python3 -I -B rulepacks/SALPERQ_FY2526/check_mutations.py
python3 -I -B rulepacks/SALPERQ_FY2526/make_manifest.py --check
```

## 2. How to Extend to Another Tax Year (or Rules 2026 Thresholds)
1. Copy `params/FY2025-26.json` to `params/TY2026-27.json` (do NOT edit Python logic).
2. Update `supported_period`, `supported_act` (`ITA_2025`), `meal_exempt_per_meal` / `gift_exempt_threshold` / `fund_excess_threshold`, and populate verified statutory citations before removing `UNMAPPED`.

## 3. Adapters and Integration Contract with SALEXEMP_FY2526
- `from_return_input(return_input: dict) -> dict`: pure adapter from `RETURN_INPUT_V1` (`employer_nps_80ccd2`, `screening.deferred_esop_tax`).
- `to_ici_part(result: dict, return_input: dict | None = None, params: dict | None = None) -> dict`: emits `ICI_0_1` fragment (`heads.salary.net`) or full validated `ICI_0_1` doc.
- Engine wiring contract (for DEV-11 integration step): `SALPERQ` emits `results.by_regime[reg].salary_by_employer[]` containing `taxable_perquisite`, `perquisites_17_2`, and `gross_salary_before_standard_deduction` ready to pass directly into `SALEXEMP_FY2526`. Verified end-to-end in read-only sibling test `test_integration_salexemp.py` (`skipped` cleanly when isolated outside repo).

## 4. Known Traps
- `meal_exemption_allowed_new=false` and `gift_taxable_whole_above_threshold=true` trigger `order_dependent: true` + `alternative_total` per ADR-011; integration engine must surface `alternative_total` and `ORDER_DEPENDENT_READING` warnings rather than silently picking one figure.
- Passing `has_accretion_17_2_viia: true`, ESOP/RSU flags/names, or any other `other_perquisites` cleanly blocks execution (`SCOPE_BLOCKED`).

## 5. Pre-Existing Files Changed
None! `SALPERQ_FY2526` is a brand-new standalone pack; zero pre-existing files (including `SALEXEMP_FY2526`) were modified.

## 6. Three Most Important Things for Reviewer to Check
1. `OPEN_QUESTIONS.md` (`OQ-PERQ-01..04`): Rules 1962 (`50`/`5,000`) vs draft 2026 (`200`/`15,000`) applicability for AY2026-27, NEW-regime meal voucher disallowance, and gift whole-vs-excess reading.
2. Contract field mapping (`results.by_regime[reg].salary_by_employer[].gross_salary_before_standard_deduction` and `perquisites_17_2`) before DEV-11 wires `SALPERQ -> SALEXEMP` in `ASSEMBLER`/`engine`.
3. Scope block precedence (`ESOP_RSU_USE_ESOP_PACK` before `PERQUISITE_NOT_MODELLED`) and absence of runtime coupling to `SALEXEMP`.
