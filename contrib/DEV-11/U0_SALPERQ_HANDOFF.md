# U0.1 Handoff - SALPERQ_FY2526 Wiring (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Run

```cmd
python -I -B integration\engine\pack_intake.py rulepacks\SALPERQ_FY2526
python -I -B integration\run_all_tests.py
python -I -B rulepacks\ASSEMBLER_FY2526\check_mutations.py
python -I -B integration\scan_repo.py
```

## 2. Wiring Details & Next-Step Traps

- `SALPERQ_FY2526` executes before `SALEXEMP_FY2526` (`integration/engine/config.json` `order_index: 0`) via `ASSEMBLER_FY2526`.
- Direct `RETURN_INPUT_V1` (`1.0`) callers automatically run `SALPERQ_FY2526.from_return_input(ri_doc)`, which turns `employer_nps_80ccd2 > 750000.00` into s.17(2)(vii) taxable perquisites and preserves exact existing numbers when `<= 750000.00`.
- Wrapper `{return_input, salary_perquisites: [...]}` forwards full `rpf`/`nps`/`superannuation`, `free_meals`, `gift_vouchers`, `other_perquisites`, and `esop_or_rsu_claimed` through `ASSEMBLER` and `/api/v1/compute` without changing `RETURN_INPUT_V1` `1.0` or `app/api/openapi.json`.
- **Envelope merge invariant:** When `NEW` and `OLD` `free_meals` perquisites differ, `ASSEMBLER` invokes `SALEXEMP_FY2526` once per regime and merges the two outputs into a single `SALEXEMP_FY2526` envelope because `COMPUTE_RESULT_V1` rejects duplicate `pack_id` entries in `packs[]`.
- **ADR-011 propagation:** `SALPERQ` emits `"ORDER_DEPENDENT_READING"`; `ASSEMBLER._evaluate_salperq_order_dependent()` recomputes downstream tax under flipped `SALPERQ` reading params and emits `"ORDER_DEPENDENT"` + `OQ-PERQ-{NEW,OLD}` in `open_questions[]`.

## 3. Next Steps in U0

1. Commit 2 (`U0.2`): Re-verify `SALEXEMP_FY2526` M2 wiring (`lta_details`, `gratuity_details`, `leave_encashment_details`, `commuted_pension_details`, `vrs_details`, `form16_details`, `employment_period`, workings & `v1.1` draft).
2. Commit 3 (`U0.3`): Re-verify `HPOS_FY2526` M3 wiring (`2-SOP 200k` end-to-end vector, `unmodelled_category` forwarding).
3. Commit 4 (`U0.4`): Record `DEDVIA_FY2526` M2 `pack_intake.py` FAIL verbatim in `contrib/DEV-11/INTAKE_DEDVIA_FY2526.md` without modifying `DEDVIA_FY2526`.
