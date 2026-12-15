# SALEXEMP_FY2526 - Design Decisions (M2)

## D-SAL-01: Keep rules.json runtime loader and add synced params/FY2025-26.json
- Question: Should M2 break existing M1 `load_params(RULES_PATH)` callers or keep compatibility while meeting Section 7 param records?
- Options: (A) Replace `rules.json` with `params/FY2025-26.json`; (B) Keep `rules.json` schema and add `params/FY2025-26.json` in Section 7 record format, verified 1:1 in `test_pack.py`.
- Choice: B. Zero breakage for existing callers while delivering complete Section 7 citations and reading levels.
- Reversible by: Integration lead / pack owner after verifying callers.

## D-SAL-02: Missing parameter returns INPUT_REJECTED (MISSING_PARAMETER) cleanly via run()
- Question: Step 0 `F-SAL-01` showed `run(doc, params={})` raised raw `KeyError`. Return `SCOPE_BLOCKED` or `INPUT_REJECTED`?
- Choice: `INPUT_REJECTED` (`MISSING_PARAMETER`) via `PackInputError`, matching `SALEXEMP`'s contract that `run()` converts all `PackInputError`s into `INPUT_REJECTED`.
- Reversible by: Pack owner if future engine mandates `SCOPE_BLOCKED` for parameter integrity errors.

## D-SAL-03: Block LTA split ambiguity instead of guessing per-journey fare
- Question: If remaining 4-year block slots = 1 and taxpayer claims lump-sum LTA covering 2 journeys, how to compute?
- Choice: Return `SCOPE_BLOCKED LTA_BLOCK_SPLIT_REQUIRED` (`R7: Never guess law/facts`). When remaining slots = 0, return `0.00` deterministically with `LTA_BLOCK_QUOTA_EXHAUSTED`.
- Reversible by: Schema extension accepting per-journey array.

## D-SAL-04: Cumulative gratuity / leave / VRS ceilings allocated sequentially across employer list
- Question: In rare multi-employer retirement in the same FY where combined gratuity/leave exceeds Rs 20L / Rs 25L, allocate by input list order cleanly vs mark ORDER_DEPENDENT?
- Choice: Deduct in employer list order cleanly when cumulative ceiling applies, and record taxpayer-allocation ordering in `OPEN_QUESTIONS.md` (`OQ-SAL-04`) for CA confirmation if two non-govt private retirements happen in the same FY with unequal taxable rules.
- Reversible by: Independent CA / Team Lead.

## D-SAL-05: Overlapping part-year employment dates emit warnings, not rejection
- Question: Taxpayers often have 1-15 days notice overlap between employers or two part-time jobs simultaneously. Reject or warn?
- Choice: Clip dates to FY2025-26 (`2025-04-01..2026-03-31`) and emit `OVERLAPPING_EMPLOYMENT_DATES` + `MULTI_EMPLOYER_HRA_CHECK` (`F-SAL-05`), never reject.
- Reversible by: Independent CA.
