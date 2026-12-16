# U0.3 Handoff - HPOS_FY2526 M3 Wiring (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Run

```cmd
python -I -B integration\engine\pack_intake.py rulepacks\HPOS_FY2526
python -I -B integration\run_all_tests.py
python -I -B rulepacks\ASSEMBLER_FY2526\check_mutations.py
python -I -B integration\scan_repo.py
```

## 2. Wiring Notes

- Two self-occupied properties (aggregate `200000.00` OLD ceiling u/s 24(b), zero NEW), unpaid municipal taxes, and `dividend_interest_expense` flow directly through `RETURN_INPUT_V1` into `HPOS_FY2526` (`V17`).
- When flagging `other_sources.has_unmodelled_receipts = true`, callers may optionally pass wrapper key `"other_sources_unmodelled_category": "OTHER" | "WINNINGS_115BBJ_ONLINE_GAMING" | "IMMOVABLE_PROPERTY_GIFT"` so `HPOS_FY2526` emits deferred pack routing reasons (`V18`).
- `RETURN_INPUT_V1/proposals/v1_1/` validates `other_sources_ext.unmodelled_category` strictly as an un-frozen draft (`T6`).

## 3. Next Step in U0

- `U0.4`: Document `DEDVIA_FY2526` M2 `pack_intake.py` failure verbatim in `contrib/DEV-11/INTAKE_DEDVIA_FY2526.md` without editing `rulepacks/DEDVIA_FY2526/**`.
