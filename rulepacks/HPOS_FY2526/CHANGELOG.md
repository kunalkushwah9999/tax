# HPOS_FY2526 Changelog

## 0.3.0 (M3 - 2026-12-15, DEV-01)

### Confirmed Step 0 Defect Fixes (Before -> After)
- **F-HPOS-01 & F-HPOS-02 (Strict canonical money/percent/FY/date regexes):**
  - Before (`0.1.0`): `_MONEY = ^\d+\.\d{2}$`, `_PCT = ^\d+(\.\d+)?$`, `_FY`, `_DATE` accepted trailing `\n` (`"100.00\n"`), leading zeros (`"0100.00"`), and Unicode digits (`"\uff12\uff10\uff10.\uff10\uff10"`), returning `CALCULATED_UNAPPROVED`.
  - After (`0.3.0`): Enforces ASCII `[0-9]` with `\Z`, `fullmatch`, `max_money_chars = 18`, and no leading zeros (`INVALID_MONEY` / `INVALID_PERCENT` / `INVALID_FY` / `INVALID_DATE`).
- **F-HPOS-03 (Strict JSON parser in `run_json`):**
  - Before (`0.1.0`): Used raw `json.loads(..., parse_float=Decimal)` without duplicate-key, `NaN`, float-token, byte-limit, or depth checks.
  - After (`0.3.0`): `parse_strict_json` rejects BOM (`BAD_JSON`), floats (`BAD_NUMBER`), non-finite constants (`BAD_NUMBER`), duplicate keys (`DUPLICATE_KEY`), oversize payloads (`BODY_TOO_LARGE`), and deep/cyclic objects.
- **F-HPOS-04 (s.24(b) `2,00,000.00` aggregate cap across two `SELF_OCCUPIED` properties):**
  - Before (`0.1.0`): Applied `2,00,000.00` per self-occupied house (`HP1 + HP2 = -300000.00` on two 150k loans; `V-HPOS-032` had `120000 + 90000 = -210000.00`, `set_off=200000.00`, `cf=10000.00`).
  - After (`0.3.0`): Enforces aggregate `sop_interest_cap_enhanced = 200000.00` across both self-occupied properties (`V-HPOS-032` corrected before `-210000.00` -> after `-200000.00`, `HP2=80000.00`, `cf=0.00`, emitting `SOP_AGGREGATE_INTEREST_CAPPED`).
- **F-HPOS-05 (Global Decimal context isolation + Section 8 adapters):**
  - Before (`0.1.0`): Mutated process-wide `getcontext().prec = 28` on import; lacked `from_return_input` and `to_ici_part`.
  - After (`0.3.0`): Uses `decimal.localcontext()` cleanly; implements `from_return_input` and `to_ici_part`.
- **F-HPOS-07 (Honest reading levels in `sources.json` & `rules.json`):**
  - Before (`0.1.0`): Fragment-based notes (`S-ITA1961-S24-A`, `S-ITA1961-S71`, `S-ITA1961-S57-IIA`, `S-ITA1961-S56-2-X`) claimed `PRIMARY_TEXT_READ` and marked `R-HPOS-06`, `R-HPOS-12`, `R-HPOS-17` `VERIFIED_FROM_PRIMARY`.
  - After (`0.3.0`): Downgraded to `OFFICIAL_SUMMARY_READ` and `NEEDS_VERIFICATION`.
- **F-HPOS-08 (Fail-closed missing parameter check):**
  - Before (`0.1.0`): `run(doc, params={})` raised uncaught `KeyError`.
  - After (`0.3.0`): `_check_required_params` returns `INPUT_REJECTED` (`MISSING_PARAMETER`).

### Added in 0.3.0
- `16` new M3 vectors (`V-HPOS-073..088`, total `88` vectors) covering 2nd SOP, deemed let-out, vacancy, 5th & 6th pre-construction instalments, co-owner 37.5% paisa rounding, unrealised rent Rule 4, arrears of rent, interest & family pension NEW vs OLD, typed winnings/gift `SCOPE_BLOCKED` pointer (`other_sources.unmodelled_category`), and canonical hostile validation.
- `220` seeded 2-SOP property/Fraction oracle trials and `47` killed mutants (`0` surviving).
