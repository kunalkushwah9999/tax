# SPEC - CG_FY2526 0.1.0 (Capital Gains Classification & Intra-Head Loss Set-Off)

Status: **DRAFT_UNAPPROVED**. Every claim flag is strictly `false`. Not CA reviewed.

## 1. Scope & Purpose

Classifies matched capital-gain transactions into ICI 0.1.0 tax buckets, computes per-row gain,
applies current-year intra-head loss set-off (s.70) and the s.112A exemption threshold, and emits
remaining unabsorbed `STCL` and `LTCL` for carry-forward (`BFCL_FY2526` / `SETOFF_FY2526`), for
`FY2025-26` (`AY2026-27`, `ITA_1961`).

**Resident-individual basic-exemption interplay (`LIABILITY_FY2526`):**
Unused basic exemption limit for resident individuals (which may absorb `STCG_111A`, `LTCG_112A`,
and `LTCG_112` under the respective provisos) belongs strictly to `LIABILITY_FY2526`. `CG_FY2526`
outputs the post-set-off, post-112A-exemption bucket totals and lets `LIABILITY` apply basic-exemption
shortfall absorption.

**ADR-012 ownership:** `CG_FY2526` owns ALL intra-head capital-loss set-off across CG buckets.
`SETOFF_FY2526` never re-computes capital-loss internals; it receives `carried_forward_loss` pass-through.

Out of scope (`SCOPE_BLOCKED`, never silently guessed):
- Brought-forward capital losses (`brought_forward_losses` non-empty): `BROUGHT_FORWARD_UNSUPPORTED` (handled by `BFCL_FY2526`, M1 current-year rule per ADR-012)
- Indexation claimed on ineligible buckets (`eligible_for_indexation_option == false` or `SHORT` term): `INDEXATION_NOT_ALLOWED_FOR_BUCKET`
- Unsupported asset classes: `ASSET_CLASS_UNSUPPORTED`
- STT claimed as transfer expense (`is_stt_excluded: false`): `STT_INCLUDED_IN_EXPENSES`
- Tax rate computation, surcharge, cess, basic exemption shortfall (`LIABILITY_FY2526`)
- VDA (`VDA_FY2526`), immovable property / CII / s.50C (`CG_PROPERTY_FY2526`), ESOP (`ESOP_RSU_FY2526`), s.54 exemptions (`CG_EXEMPT_FY2526`).

## 2. Interface & Adapters

- `run(doc, params=None, readings=None) -> dict`
- `run_json(raw, params=None, readings=None) -> dict`
- `from_lotmatch_result(lotmatch_env, stt_paid=True, stt_paid_on_acquisition=None) -> dict`
- `from_return_input(return_input) -> dict` (extracts optional `capital_gains_rows`; returns `missing_cg_details: true` -> `CAPITAL_GAINS_INPUT_MISSING` when `screening.capital_gains == true` without rows)
- `to_ici_part(result, template_ici=None) -> dict` (emits `ICI 0.1.0` `heads.capital_gains` and optionally populates `set_off.carry_forward_out`)

## 3. Input Schema (Strict / Closed)

Top-level required: `period` (`"FY2025-26"`), `act` (`"ITA_1961"`), `rows` (list of objects).
Top-level optional: `brought_forward_losses`, `readings`, `missing_cg_details`.

Row required: `asset_class`, `proceeds`, `cost`, `expenses` (all money fields strict 2-decimal ASCII strings).
Row optional: `id` (defaults `"R1".."Rn"`), `lot_date`, `sale_date`, `in_current_fy` (`bool`), `term` (`"SHORT" | "LONG"`), `stt_paid` (required `bool` for `LISTED_EQUITY`, `EQUITY_MF_UNITS`, `LISTED_UNITS`), `stt_paid_on_acquisition` (`bool | null`), `stt_exempt_notification_60_2018` (`bool`), `indexed_cost`, `eligible_for_indexation_option` (`bool`), `is_stt_excluded` (`bool`), and optional LOTMATCH metadata (`lot_id`, `sale_id`, `quantity`, `holding_days`, `grandfathering_applied`, `cost_excluding_buy_expenses`, `buy_expenses`).

## 4. Needed Fields on `RETURN_INPUT_V1`

`RETURN_INPUT_V1` v1.0 carries `screening.capital_gains: bool` without matched transaction rows. Until `RETURN_INPUT` v1.1 adds `capital_gains_rows`, `from_return_input()` blocks cleanly with `CAPITAL_GAINS_INPUT_MISSING` when `screening.capital_gains == true` and no `capital_gains_rows` payload is provided.

## 5. Worked Computation Rules

1. **Per-row gain:** `gain = proceeds - effective_cost - expenses`, where `effective_cost = indexed_cost` only when `bucket == "LTCG_112_INDEXED_OPTION"`, else `cost`.
2. **Term classification:** `SPECIFIED_MF_50AA` is always `SHORT` (s.50AA). Otherwise `lot_date`/`sale_date` classify by parameterized holding months (`12` or `24`) under `RD-CG-04`, or `term` is used directly for ready-matched rows.
3. **Bucket routing:**
   - `SHORT` + `stt_paid` + `asset_class in L_111A_ELIGIBLE_CLASSES` -> `STCG_111A`
   - `SHORT` otherwise -> `STCG_NORMAL` (`normal_rate`)
   - `LONG` + `eligible_for_indexation_option` + `indexed_cost` -> `LTCG_112_INDEXED_OPTION`
   - `LONG` + `stt_paid` + `asset_class in L_112A_ELIGIBLE_CLASSES` + acquisition STT condition (`RD-CG-03`) -> `LTCG_112A`
   - `LONG` otherwise -> `LTCG_112_NO_INDEX`
4. **Intra-head loss set-off (s.70) & s.112A exemption (`125000.00`):**
   - `STCL` offsets positive `STCG` first, then remaining `STCL` offsets remaining positive `LTCG`.
   - `LTCL` offsets positive `LTCG` only.
   - Within STCG and LTCG, order follows `RD-CG-01` (`ASSESSEE_BENEFICIAL` default vs `REVERSE_BUCKET_ORDER`).
   - Timing of `L_112A_EXEMPTION_LIMIT` (`125000.00`) vs loss set-off follows `RD-CG-02` (`LOSS_BEFORE_112A_EXEMPTION` default matching ITR Schedule CG vs `EXEMPTION_112A_BEFORE_LOSS`).
   - Unabsorbed `STCL` and `LTCL` emit `carried_forward_loss` (`STCL`, `LTCL`, `total`) and `CARRY_FORWARD_NEEDS_TIMELY_RETURN`.
