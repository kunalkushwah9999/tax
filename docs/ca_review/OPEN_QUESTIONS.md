# OPEN QUESTIONS - CA Review Kit (`docs/ca_review/`)

All statutory ambiguities surfaced by `rulepacks/` under `ADR-011` require an independent Chartered Accountant ruling before any parameter or ordering can leave `DRAFT_UNAPPROVED` / `NEEDS_VERIFICATION`. Notice: exact runtime numbers from the 30 golden cases are also emitted dynamically into `ca_summary.html` / `ca_summary.json`.

## 1. Deductions (`DEDVIA_FY2526` - `NEEDS_VERIFICATION`)

1. **`RD-01` (`VDA_IN_DEDUCTION_BASE`, `SPECIAL_RATE_BASE_READING`):** Can Chapter VI-A deductions be claimed against virtual digital asset income (`s.115BBH`)?
   - Default (`VDA_EXCLUDED`): **Rs 1,00,000.00** (`DV-RDG-01-01`)
   - Alternative (`VDA_IN_BASE`): **Rs 1,50,000.00** (`DV-RDG-01-01`, diff Rs 50,000.00)
2. **`RD-02` (`ORDER_80G_80GG`, `ORDER_DEPENDENT`):** Between `80G` and `80GG`, which deduction is computed first?
   - Default (`80GG_FIRST`): **Rs 94,000.00** (`DV-RDG-02-01`)
   - Alternative (`80G_FIRST`): **Rs 1,00,000.00** (`DV-RDG-02-01`, diff Rs 6,000.00)
3. **`RD-03` (`ALLOCATION_80G_QUALIFYING_LIMIT`, `ORDER_DEPENDENT`):** When 100% and 50% qualifying-limit donations exceed the 10% limit, which class absorbs the limit first?
   - Default (`HUNDRED_FIRST`): **Rs 1,10,000.00** (`DV-RDG-03-01`)
   - Alternative (`FIFTY_FIRST`): **Rs 70,000.00** (`DV-RDG-03-01`, diff Rs 40,000.00)
4. **`RD-04` (`ALLOCATION_80D_PREVENTIVE_AGGREGATE`, `ORDER_DEPENDENT`):** How is the Rs 5,000.00 aggregate preventive check-up limit allocated across self-family and parents?
   - Default (`OPTIMAL`): **Rs 40,000.00** (`DV-RDG-04-01`)
   - Alternative (`SELF_FAMILY_FIRST`): **Rs 35,000.00** (`DV-RDG-04-01`, diff Rs 5,000.00)
5. **`RD-05` (`BASE_80CCD1_NOT_EMPLOYEE`, `SELF_EMPLOYED_BASE_READING`):** For a non-employee, is the 20% `80CCD(1)` cap computed on GTI including or excluding special-rate income?
   - Confirm statutory base (`GTI` default vs `DEDUCTION_BASE` alternative).

## 2. Inter-Head Set-Off & Carry-Forward (`SETOFF_FY2526` - `NEEDS_VERIFICATION`)

6. **`Q1` (`ABSORPTION_ORDER`, `ORDER_DEPENDENT`):** Does normal-rate income absorb losses before special-rate capital gains (`NORMAL_RATE_FIRST`) or vice versa (`SPECIAL_RATE_FIRST`)?
   - Old regime salary Rs 12,00,000 + loss + STCG (`E1`): Default tax **Rs 1,92,500.00** vs Alternative **Rs 2,02,500.00** (diff Rs 10,000.00 before cess).
   - New regime salary Rs 14,00,000 + loss + STCG (`E2`): Default tax **Rs 1,10,000.00** vs Alternative **Rs 1,05,000.00** (diff Rs 5,000.00 before cess).
7. **`Q2` (`HP_LOSS_CF_ALLOWED.NEW`, `HP_LOSS_CF_NEW_REGIME_READING`):** May an unabsorbed house-property loss under New Regime (`s.115BAC`) carry forward under `s.71B`?
   - Default carry-forward (`S02`): **Rs 2,50,000.00** vs Alternative (lapses): **Rs 0.00**.
8. **`Q3` (Current-Year Set-Off Mandatory vs Optional):** Vector `S08`: Mandatory **Rs 6,50,000.00** GTI (`0.00` CF) vs Optional **Rs 8,00,000.00** GTI (`1,50,000.00` CF).
9. **`Q5` (`s.80` / `s.139(4)` Timely Return Condition):** Vector `S07`: Timely carry-forward **Rs 3,00,000.00** vs Belated **Rs 0.00**.

## 3. Pipeline & Belated Filing (`ASSEMBLER_FY2526` - `NEEDS_VERIFICATION`)

10. **`G30` Incomplete Deduction Inventory:** Confirm whether partial inputs (`deduction_inventory_complete = false`) should yield a provisional calculation with regime comparison suppressed (`RECOMMENDATION_SUPPRESSED`) or `SCOPE_BLOCKED`.
11. **`R16` Belated AY2026-27 Filers:** Confirm legal scope of regime switching / carry-forward suppression for returns filed under `s.139(4)` up to 31 Dec 2026.
12. **Income-tax Act 2025 Cross-References:** All FY 2025-26 (`AY 2026-27`) calculations apply IT Act 1961; `IT Act 2025` citations marked `UNMAPPED` / `NEEDS_VERIFICATION` apply from tax year 2026-27 onward and await CA confirmation.
