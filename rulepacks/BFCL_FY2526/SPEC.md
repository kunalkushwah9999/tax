# BFCL_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `filing_ready`, `ca_reviewed`, `production_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `public_release_authorized` are all `false`.

## 1. Purpose and Pipeline Position
Brought-forward capital losses (BFCL) set-off and remaining carry-forward ledger for FY2025-26 (`AY2026-27`), resident and non-resident `INDIVIDUAL` taxpayers under the Income-tax Act, 1961 (`ITA_1961`).

Pipeline position (ADR-012):
- `LOTMATCH -> CG / CG_PROPERTY / ESOP_RSU / CG_EXEMPT -> BFCL -> SETOFF -> DEDVIA -> LIABILITY`.
- Owns s.74 brought-forward capital-loss eligibility, 8-assessment-year expiry, s.80/s.139(1) timely-return rule, FIFO consumption across loss assessment years, s.115BBH(2) VDA isolation, and remaining carry-forward ledger by AY.

Out of scope (`SCOPE_BLOCKED` or external):
- Non-individual taxpayers (`HUF`, `FIRM`, `COMPANY`, etc.).
- Brought-forward non-CG losses (`house_property`, `business`, `speculative`, `35AD`, `74A`).
- `UNKNOWN` filing timeliness (`BFCL_FILING_TIMELINESS_UNKNOWN` - cannot decide s.80 silently).

## 2. Interface (`reference_model.py`)
- `run(doc, params=None, readings=None) -> envelope` (never raises; errors map to `status="SCOPE_BLOCKED"`).
- `run_json(text_or_bytes, params=None, readings=None) -> envelope` (checks UTF-8, size limit, duplicate keys, forbids floats).
- `compute(doc, params=None, readings=None) -> envelope` (alias of `run`).
- `from_return_input(return_input: dict) -> dict` (Section 8 adapter).
- `to_ici_part(result: dict, template_ici: dict | None = None) -> dict` (Section 8 adapter emitting ICI 0.1.0 `capital_gains` and `set_off`).

### Input Schema (Closed Object)
Required keys: `period` (`"FY2025-26"`), `act` (`"ITA_1961"`), `current_year_gains` (dict over `STCG_NORMAL`, `STCG_111A`, `LTCG_112_INDEXED_OPTION`, `LTCG_112_NO_INDEX`, `LTCG_112A`, `VDA_115BBH` with 2dp ASCII non-negative money strings), `brought_forward_losses` (list of objects `{id, loss_ay, loss_type, amount, filing_timeliness, section_note?, unabsorbed_verified?}`).
Optional keys: `taxpayer` (`{type?, residency?}`), `current_year_losses` (`{STCL?, LTCL?}`), `current_year_return_on_time` (`ON_TIME | BELATED | CONDONED_119_2B | UNKNOWN`), `readings` (`{RD-BFCL-01?, RD-BFCL-02?, RD-BFCL-03?}`), `missing_bfcl_details` (`bool`).

### Needed Field Note (`RETURN_INPUT_V1` Section 8)
`RETURN_INPUT_V1` v1.0 provides `screening.brought_forward_losses` (`bool`) and `screening.carry_forward_losses` (`bool`) without a prior-year capital-loss schedule (`loss_ay`, `loss_type`, `amount`, `filing_timeliness`). `from_return_input` sets `missing_bfcl_details=True` when `brought_forward_losses` is flagged so `run()` fails closed (`BROUGHT_FORWARD_LEDGER_MISSING`). Team Lead should add an optional `brought_forward_capital_losses[]` array in Stage B of `RETURN_INPUT_V1`.

## 3. Core Statutory Rules (All Parameterized in `params/FY2025-26.json`)
1. **8-AY Window (`L_BFCL_CARRY_FORWARD_YEARS = 8`, s.74(2)):** `age_ay = 2026 - loss_ay_start`. Lots with `age_ay > 8` (`AY2017-18` and earlier) are `EXPIRED_BEFORE_CURRENT_AY`. `AY2018-19` (`age_ay = 8`) is in its 8th and final eligible AY: usable in `AY2026-27`, remaining unabsorbed lapses at year end (`remaining_years_after_current = 0`).
2. **Timely Filing (`L_BFCL_REQUIRES_TIMELY_RETURN = true`, s.80 read with s.139(1)):** `ON_TIME` and `CONDONED_119_2B` are eligible. `BELATED` triggers ADR-011 `RD-BFCL-01`: statutory default `DISALLOW_BELATED` forfeits set-off and carry-forward while computing `ALLOW_PROVISIONAL` into `workings.alternative_total["BFCL:RD-BFCL-01"]` and emitting `BFCL_BELATED_S80_REVIEW_REQUIRED` + `ORDER_DEPENDENT`.
3. **Set-Off Eligibility (s.74(1), s.115BBH(2)):**
   - `STCL` offsets `L_BFCL_STCL_TARGET_BUCKETS` (`STCG_*` then `LTCG_*`).
   - `LTCL` offsets `L_BFCL_LTCL_TARGET_BUCKETS` (`LTCG_*` only).
   - `VDA_115BBH` (`L_BFCL_NO_SETOFF_BUCKETS`) is never reduced.
4. **FIFO & Order Readings (`RD-BFCL-02`, `RD-BFCL-03`):** Oldest `loss_ay` first within each loss type; ADR-011 `ORDER_DEPENDENT` fires whenever bucket order or cross-type priority on LTCG changes net pools or expiring carry-forwards.
