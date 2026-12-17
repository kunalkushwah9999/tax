# SPEC - LOTMATCH_FY2526 0.1.0 (Capital Gains Lot Matching)

Status: **DRAFT_UNAPPROVED**. Every claim flag (`approved`, `filing_ready`, `ca_reviewed`,
`production_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`,
`public_release_authorized`) is strictly `false` in `pack.json` and in every output envelope.
Not CA reviewed. Nothing here is filing ready.

## 1. Scope & Purpose

Matches sale events of one asset class (listed shares, equity mutual fund units, listed units,
other listed securities, unlisted shares, or non-s.50AA 24-month units) to purchase lots for
`FY2025-26` (`AY2026-27`, `ITA_1961`), producing deterministic matched pairs with:
- Exact matched quantity (up to 3 decimal places for fractional mutual fund units)
- Total cost of acquisition (with s.55(2)(ac) 31-Jan-2018 grandfathering where applicable + proportional purchase expenses)
- Gross sale proceeds and proportional transfer expenses
- Holding days and `term` (`SHORT` or `LONG`) using the parameterized holding-period threshold for `asset_class`
- Remaining unconsumed lot balances

Out of scope (`SCOPE_BLOCKED`, never guessed):
- Unmatched sale quantity (total or chronological at any sale date): `SELL_EXCEEDS_HOLDING`
- Automatic bonus/split/demerger/merger corporate actions: `CORPORATE_ACTION_NOT_MODELLED` (user supplies adjusted lots directly)
- Moving average cost (`AVERAGE_COST`): `AVERAGE_COST_NOT_PERMITTED` unless explicitly permitted by `L_AVERAGE_COST_ALLOWED_CLASSES` (empty for FY2025-26 under s.45(2A) and Circular 768)
- Special asset classes such as s.50AA specified mutual funds or unknown classes: `ASSET_CLASS_UNSUPPORTED`
- STT claimed inside purchase/sale expenses (`is_stt_excluded: false`): `STT_INCLUDED_IN_EXPENSES` (s.48 7th proviso)
- Tax bucket classification (`STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`), intra-head loss set-off, and tax computation (`CG_FY2526` and downstream packs).

## 2. Entrypoints & Envelope

- `run(doc, params=None, readings=None) -> dict`
- `run_json(raw, params=None, readings=None) -> dict`
- `compute(doc, params=None, readings=None) -> dict`
- Adapters (Section 8): `from_return_input(return_input: dict) -> dict` and `to_ici_part(result: dict, template_ici: dict | None = None) -> dict`.

Envelope keys (exact): `pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`.
- Allowed statuses: `CALCULATED_UNAPPROVED` or `SCOPE_BLOCKED`.
- On `SCOPE_BLOCKED`: `results` is `null`, `warnings` is `[]`, `scope_blocked` holds coded `{code, path, message, ...}` items.

## 3. Input Schema (Strict / Closed)

Top-level object:
- Required: `period` (`"FY2025-26"`), `act` (`"ITA_1961"`), `asset_class` (enum from `params/FY2025-26.json`), `lots` (list), `sales` (list).
- Optional: `matching_method` (`"FIFO"` default | `"SPECIFIC_ID"` | `"AVERAGE_COST"`), `corporate_actions` (must be `[]`), `readings` (`{"RD-LM-01": ...}`), `account_id` (ASCII ID), `missing_lot_details` (`bool`).

Lot object (`lots[]`):
- Required: `id` (unique ASCII `[A-Za-z0-9_.-]{1,64}`), `date` (`YYYY-MM-DD <= 2026-03-31`), `quantity` (positive decimal string, 0..3 decimals), `unit_cost` (non-negative decimal string, 2..8 decimals), `expenses` (non-negative 2-decimal money string).
- Optional: `fmv_2018_01_31` (`null` or 2..8 decimal string; valid ONLY for grandfathering-eligible asset classes acquired `<= 2018-01-31`), `has_unadjusted_corporate_action` (`bool`), `is_stt_excluded` (`bool`).

Sale object (`sales[]`):
- Required: `date` (`YYYY-MM-DD <= 2026-03-31`), `quantity` (positive decimal string, 0..3 decimals), `price` (non-negative 2..8 decimal string), `expenses` (non-negative 2-decimal money string).
- Optional: `id` (unique ASCII ID; defaults to `"S1"`, `"S2"`, ... in input order if omitted), `lot_allocations` (required list of `{lot_id, quantity}` iff `matching_method == "SPECIFIC_ID"`), `has_unadjusted_corporate_action` (`bool`), `is_stt_excluded` (`bool`).

## 4. Needed Fields on `RETURN_INPUT_V1` (Section 8)

`RETURN_INPUT_V1` v1.0 has `screening.capital_gains: bool` but no lot/sale array. Until `RETURN_INPUT_V1` adds an optional `capital_gains_lotmatch` block (with `asset_class`, `matching_method`, `lots[]`, `sales[]`), `from_return_input()` extracts `capital_gains_lotmatch` when present, maps `screening.capital_gains == false` to empty `lots: [], sales: []`, and emits `missing_lot_details: true` (`CAPITAL_GAINS_LOT_INPUT_MISSING`) when `screening.capital_gains == true` without lot data.

## 5. Computation & Rounding Rules

1. Sales are ordered chronologically by `(date, input_index)`.
2. Under `FIFO`, lots are ordered by `(date, input_index)`. Only lots with `lot.date <= sale.date` and `remaining > 0` are eligible. Unmatched remaining sale quantity produces `SELL_EXCEEDS_HOLDING`.
3. Under `SPECIFIC_ID`, `lot_allocations` must sum to `sale.quantity`, every referenced lot must exist with `lot.date <= sale.date`, and per-lot allocations must not exceed `lot.remaining`. Warning `SPECIFIC_ID_DEMAT_CHECK` is always emitted.
4. Holding term (`RD-LM-01`): default `CALENDAR_MONTHS` classifies `LONG` iff `sale.date > add_months(lot.date, threshold_months)` (clamping 29/30/31 to target month-end). Alternative `EXACT_DAYS_365_730` checks `(sale.date - lot.date).days > threshold_days`. When primary and alternative disagree (leap-year boundary), `ORDER_DEPENDENT` warning and `workings.alternative_total` are emitted (ADR-011).
5. Section 55(2)(ac) grandfathering: when `asset_class in L_GRANDFATHERING_ELIGIBLE_CLASSES`, `lot.date <= 2018-01-31`, `sale.date >= 2018-04-01`, `term == "LONG"`, and `fmv_2018_01_31` is supplied, `effective_unit_cost = max(unit_cost, min(fmv_2018_01_31, sale.price))`.
6. Rounding (`PP_ROUNDING_MODE = ROUND_HALF_UP`): unit costs and proportional allocation fractions (`take / lot.qty`, `take / sale.qty`) are never rounded mid-way. Exact arithmetic runs in `Decimal(prec=60)` and only final rupee outputs (`cost`, `cost_excluding_buy_expenses`, `buy_expenses`, `proceeds`, `expenses`) per matched pair are quantized to 2 decimals half-up.

## 6. Worked Examples

1. **Partial FIFO with proportional expenses**: Buy L1 `100` @ `100.00` + `100.00` buy expense (`2024-01-10`). Buy L2 `50` @ `150.00` + `0.00` expense (`2025-05-01`). Sell S1 `120` @ `200.00` + `60.00` sell expense (`2025-06-15`).
   - Pair 1 (L1->S1, qty `100.000`): holding `522` days (`LONG`), `cost = 10100.00`, `proceeds = 20000.00`, `expenses = 60.00 * 100/120 = 50.00`.
   - Pair 2 (L2->S1, qty `20.000`): holding `45` days (`SHORT`), `cost = 3000.00`, `proceeds = 4000.00`, `expenses = 60.00 * 20/120 = 10.00`.
   - Remaining: L2 `30.000` units.
2. **Section 55(2)(ac) Grandfathering (`A < S < F`)**: Buy L1 `10` @ `50.00` (`2017-05-01`), `fmv_2018_01_31 = 150.00`. Sell S1 `10` @ `120.00` (`2025-07-01`).
   - `min(150.00, 120.00) = 120.00`, `max(50.00, 120.00) = 120.00`. `cost = 1200.00`, `proceeds = 1200.00` (gain zero, no artificial loss).
