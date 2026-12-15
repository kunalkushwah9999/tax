# HPOS_FY2526 Specification (M3)

- **Pack ID:** `HPOS_FY2526` (`version: 0.3.0`, `kind: RULES`, `status: DRAFT_UNAPPROVED`)
- **Period:** `FY2025-26` (AY `2026-27`), `ITA_1961`, resident `INDIVIDUAL`
- **Claims:** All claim flags strictly `false` (`0/30` golden cases approved, `0/12` ITR cases approved).

## Scope & Rules (`R-HPOS-01` .. `R-HPOS-19`)

Computes House Property (`SELF_OCCUPIED` up to 2 houses sharing s.24(b) `200000.00` aggregate cap, `LET_OUT`, `DEEMED_LET_OUT`, GAV/NAV, vacancy allowance, unrealised rent Rule 4 flag, arrears of rent u/s 25A after 30% deduction, pre-construction interest 5 equal instalments, co-owner share percentage, 30% standard deduction u/s 24(a), loss set-off cap `200000.00` OLD / lapse NEW) and Income from Other Sources as in scope (`interest_savings`, `interest_deposits`, `interest_refund`, `dividends` with 20% expense cap, `family_pension`, gifts > 50,000, and `WINNINGS_115BB`).
Additional winnings/gift categories (`WINNINGS_115BBJ_ONLINE_GAMING`, `IMMOVABLE_PROPERTY_GIFT`) are deferred to another developer (`OSRC` pack) via explicit `SCOPE_BLOCKED UNMODELLED_OTHER_SOURCES` pointer when flagged with `has_unmodelled_receipts: true` + `unmodelled_category`.
See `rules.json`, `OPEN_QUESTIONS.md`, and `vectors.json` (`88` vectors).

## Entrypoints & Strict Validation

- `reference_impl.compute(case, params=None)` and `reference_model.run(case, params=None)` execute inside isolated `decimal.localcontext()` (`prec` from `decimal_precision` parameter), fail closed with `MISSING_PARAMETER` if any required parameter is absent, and enforce canonical ASCII-only regexes (`\Z`, `fullmatch`, `<= max_money_chars`).
- `reference_model.run_json(raw, params=None)` parses strict UTF-8 JSON without BOM, floats (`BAD_NUMBER`), `NaN`/`Infinity` (`BAD_NUMBER`), duplicate keys (`DUPLICATE_KEY`), or oversized/deep payloads (`BODY_TOO_LARGE` / `BAD_JSON`).

## Section 8 Adapters

- `from_return_input(return_input: dict, regime: str | None = None) -> dict`: pure adapter from `RETURN_INPUT_V1` stripping optional `null` fields while preserving `construction_year_end`, and failing safely via `has_unmodelled_receipts: true` if `fact_status` is `UNKNOWN`.
- `to_ici_part(result: dict, return_input: dict | None = None, regime: str = "OLD", params: dict | None = None) -> dict`: emits `ICI_0_1` heads fragment (`house_property.net`, `other_sources`), or full validated `ICI_0_1` document when `return_input` is provided.
- **Needed fields in `RETURN_INPUT_V1` (not modified by DEV-01)**: optional `other_sources.unmodelled_category` enum for typed deferral to `OSRC`.
