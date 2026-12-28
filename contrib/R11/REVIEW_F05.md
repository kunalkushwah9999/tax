# Hostile Review: CG Family, DEV-03 & DEV-04 Packs (`contrib/R11/REVIEW_F05.md`, WP F05)

> Status: `DRAFT_UNAPPROVED` internal hostile code review (NOT practicing CA sign-off; `0/30` golden & `0/12` ITR CA approvals).

## Key Findings (verified against live repository files)

### F05-01 (MEDIUM — Location & Legal Framing): `L_SPECIAL_FLAT_RATES["DIVIDEND"] = "0.30"`
- **Where:** `rulepacks/SURCHARGE_FY2526/params/FY2025-26.json:218-235` (note: master prompt text mentioned `LIABILITY`, actual file is `SURCHARGE_FY2526`!).
- **Code usage:** `rulepacks/SURCHARGE_FY2526/reference_model.py:623,690` reads `L_SPECIAL_FLAT_RATES` only when caller omits `tax_at_thresholds` / `capped_15_income`, gated by `RD-SUR-01 = "ESTIMATE_CAPPED_INCOME_FROM_TAX"` (`NEEDS_VERIFICATION`, emits `ORDER_DEPENDENT`).
- **Why hostile reviewers flag it:** Post-FA 2020 Indian income-tax law taxes domestic dividends at **normal slab rates** (NOT a flat 30% rate). Only the **surcharge** on dividends is capped at `15%`. Labeling `"DIVIDEND": "0.30"` inside `"L_SPECIAL_FLAT_RATES"` with note `"Statutory flat tax rates"` is misleading; `0.30` is merely the top marginal slab rate at `>= Rs 50L` (`L_TOP_NORMAL_MARGINAL_RATE`), and fails when caller's effective/average rate on dividends differs.
- **Required fix (Lane B follow-up):** Pass explicit `capped_15_income` from `LIABILITY`/`ASSEMBLER` (eliminating the fallback estimate), rename/document the fallback key honestly as top-marginal-rate heuristic, and add an `ICI_0_2` dividend bucket (`G-LIAB-04`).
- **Current safety check:** `ALLOWED_WARNING_CODES` remains `frozenset()`, so `ORDER_DEPENDENT` cases still route to review.

### F05-02 (MEDIUM — Frozen Contract Limit): `G-LIAB-04` Dividend Surcharge Isolation
- **Where:** `rulepacks/LIABILITY_FY2526/GAPS.md:9` and `OPEN_QUESTIONS.md:53-54`.
- **Why wrong:** Frozen `ICI_0_1` places dividends inside `heads.other_sources.normal_rate`, so `LIABILITY` cannot isolate dividend tax to apply the 15% surcharge cap automatically above `Rs 2 Cr` / `Rs 5 Cr`.
- **Status:** Open defect logged for `ICI_0_2` / Lane A.

### F05-03 (LOW — Reading-Level Discipline): Bare Primary Text Missing
- **Where:** `docs/ca_review/PARAM_LEVELS.md` (369 params, 0 non-H7).
- **Finding:** Core CG (`LOTMATCH`, `CG`, `CG_PROPERTY`, `BFCL`, `CG_EXEMPT`, `VDA`, `ESOP_RSU`), DEV-03 (`PRES`, `TRADER`, `SETOFF`, `WHATIF`), and DEV-04 (`SURCHARGE`, `LIABILITY`, `COMPLIANCE`, `ITRFORM_SELECT`) params mostly sit at `OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE` / `NEEDS_VERIFICATION` — correctly honest, zero fabricated `PRIMARY_TEXT_READ` claims, awaiting `H-1` / `F02..F04` bare Gazette reading.

### F05-04 (INFO — Safety Invariants Verified)
- `VDA_FY2526`: `s.115BBH` loss set-off blocked (tested in `A09` `capital_gains_pipeline.py`).
- `ESOP_RSU_FY2526`: `s.192(1C)` startup deferral fails closed (`SCOPE_BLOCKED`, tested in `A09`).
- `COMPLIANCE_FY2526`: optional `is_presumptive_44ad_or_44ada`, `capital_gains_events`, `refund_issue_date` forwarding bug was **found and fixed** in `A11` (`integration/engine/compliance_hook.py`, `12/12` fixtures exact).
- `WHATIF_FY2526`: `H8` belated-filer guard enforced in `integration/engine/whatif_hook.py` (`A13`).
- `ALLOWED_WARNING_CODES`: kept `frozenset()` (no statutory note silenced).
