# U0.2 Handoff - SALEXEMP_FY2526 M2 Wiring (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Run

```cmd
python -I -B integration\engine\pack_intake.py rulepacks\SALEXEMP_FY2526
python -I -B integration\run_all_tests.py
python -I -B rulepacks\ASSEMBLER_FY2526\check_mutations.py
python -I -B integration\scan_repo.py
```

## 2. Wiring Notes

- Pass M2 schedules through wrapper key `"salary_exemptions": [{"id": "EMP_1", "lta_details": ..., "gratuity_details": ..., "form16_details": ..., ...}]`; `ASSEMBLER` rejects unknown employer IDs (`INPUT_CONFLICTING_FIELDS`) and unknown sub-keys (`INPUT_UNKNOWN_FIELD`) fail-closed.
- `ASSEMBLER` workings for `SALEXEMP_FY2526` now emit all M2 `s.10` exemption totals (`lta_exempt`, `gratuity_exempt`, `leave_encashment_exempt`, `commuted_pension_exempt`, `vrs_exempt`, `total_s10_exempt`, `gross_after_exemptions`) alongside `hra_exempt`, `standard_deduction`, `professional_tax`, and `salary_net`.
- `RETURN_INPUT_V1/proposals/v1_1/` now validates `salary_exemptions_ext` as an un-frozen additive draft (`T6`).

## 3. Next Steps in U0

1. `U0.3`: Verify `HPOS_FY2526` M3 (`v0.3.0`) wiring (2-SOP `200000.00` aggregate cap + `unmodelled_category` forwarding + `V17` vector).
2. `U0.4`: Write `contrib/DEV-11/INTAKE_DEDVIA_FY2526.md` documenting `DEDVIA_FY2526` M2 `pack_intake.py` failure verbatim without editing `DEDVIA_FY2526`.
