# CG_EXEMPT_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `filing_ready`, `ca_reviewed`, `production_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `public_release_authorized` are all `false`.

## 1. Purpose
Computes capital gains reinvestment exemptions under **ss.54, 54F, 54EC, and 54B** for `INDIVIDUAL` taxpayers in `FY2025-26` (`AY2026-27`, `ITA_1961`), outputting exempt amounts per ICI bucket and remaining taxable gains.

**Honest Post-Filing Disclaimer:** This pack does NOT track post-filing lock-in conditions (3-year lock-in on ss.54/54B/54F new property, 5-year lock-in on s.54EC bonds, or unutilized CGAS withdrawal clawback in year +2/+3). Always emits an informational `POST_FILING_LOCKIN_NOT_TRACKED` audit note when exemptions are allowed.

## 2. Statutory Parameters & Rules (`params/FY2025-26.json`)
1. **`s.54` (LTCG from residential house -> new residential house):**
   - Eligible buckets: `LTCG_112_INDEXED_OPTION`, `LTCG_112_NO_INDEX`.
   - Purchase window: `[transfer_date - 12m, transfer_date + 24m]`; Construction: `[transfer_date, transfer_date + 36m]` (`RD-CGX-01` handles pre-transfer construction nuance).
   - Eligible cost (`invested_amount + eligible_cgas`) capped at `L_54_MAX_COST_CAP` (`100000000.00`).
   - `claiming_two_houses_option=true` allowed only if `gain_amount <= L_54_TWO_HOUSE_GAIN_CAP` (`20000000.00`).
2. **`s.54F` (LTCG from non-residential-house asset -> one residential house):**
   - Eligible buckets: `LTCG_112_INDEXED_OPTION`, `LTCG_112_NO_INDEX`, `LTCG_112A`.
   - Requires `net_consideration > 0.00`; disallowed if `owns_more_than_one_other_house=true`.
   - Eligible cost (`invested_amount + eligible_cgas`) capped at `L_54F_MAX_COST_CAP` (`100000000.00`), then proportionate exemption `round(gain * min(capped_cost, net_consideration) / net_consideration)` without mid-way division rounding.
3. **`s.54EC` (LTCG from land or building -> specified bonds):**
   - Eligible buckets: `LTCG_112_INDEXED_OPTION`, `LTCG_112_NO_INDEX`.
   - Strict 6-month window `[transfer_date, transfer_date + 6m]`; CGAS inapplicable (`CGAS_NOT_APPLICABLE_TO_54EC`).
   - Aggregate cap `L_54EC_MAX_CAP` (`5000000.00`) enforced across all `54EC` claims for the period (`RD-CGX-02` controls bucket priority when claims span rate buckets).
4. **`s.54B` (STCG or LTCG from urban agricultural land -> new agricultural land):**
   - Eligible buckets: `STCG_NORMAL`, `LTCG_112_INDEXED_OPTION`, `LTCG_112_NO_INDEX`.
   - Requires `prior_2yr_agri_use: bool` (if `false`, exemption = `0.00`); window `[transfer_date, transfer_date + 24m]`; CGAS allowed if deposited on time.

## 3. Fail-Closed Guards & Section 8 Adapters
- Any unsourced section (`54D`, `54G`, `54GA`, `54GB`, `54EE`, etc.) fails closed `UNSUPPORTED_EXEMPTION_SECTION`.
- Claim total per bucket is capped by remaining `buckets[bucket]` so remaining taxable gains are never negative.
- `from_return_input(return_input)`: fails closed (`EXEMPTION_SCHEDULE_MISSING`) when `screening.capital_gains=true` without exemption claim schedule; `to_ici_part` patches `heads.capital_gains`.
