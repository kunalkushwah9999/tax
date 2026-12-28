# SETOFF_FY2526 - SPEC (version 0.3.0, DRAFT_UNAPPROVED)

Claim flags: approved, filing_ready, ca_reviewed, production_ready are all false (pack.json and every envelope).
Nothing here is CA-reviewed. Legal citations are MEMORY_ONLY or NEEDS_VERIFICATION (see pack.json, sources.json).
The ICI document shape used here is ASSUMED (assumption A6, contrib/DEV-03/ICI_PEER_CHECK.md): SPEC.md of ICI 0.1.0 was not readable when this pack was built.
`contract_probe.py` compares this pack with the real V08 -> V09 and I13 examples as soon as they are in the repo.

## 1. Purpose and position

Intra-head and inter-head set-off of CURRENT-YEAR losses for FY2025-26 (assessed under the Income-tax Act 1961), for resident individuals, per regime.
Pipeline (ADR-012): head packs -> **SETOFF** -> DEDVIA -> LIABILITY. A head pack nets only its own head; the capital-gains pack owns all capital-loss handling and reports `loss_remaining`, which this pack only passes through. Output heads are never negative, so LIABILITY's SET_OFF_REQUIRED guard never fires on this pack's output.
Out of scope: brought-forward losses (SCOPE_BLOCKED), s.35AD/73A and race-horse losses (no marker in ICI, PC-17), unabsorbed depreciation, clubbing, firms and companies, tax computation.

## 2. Interface

`run(request) -> envelope` and `run_json(text_or_bytes) -> envelope` in reference_model.py (loaded through pack.json `interface`). Neither raises.

Request (all keys exact; unknown keys are rejected):

| Key | Required | Meaning |
|---|---|---|
| `ici` | yes | an ICI document (section 3) |
| `cg_loss_remaining` | no | `{"STCL": money, "LTCL": money}`, both required when present, non-negative; written by the CG pack, copied (never netted) into `carry_forward_out` |
| `options.order_reading` | no | `NORMAL_RATE_FIRST` or `SPECIAL_RATE_FIRST`: makes that reading the primary result (the other becomes the alternative) |

Envelope: `pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`.

| status | when | `results` |
|---|---|---|
| `CALCULATED_UNAPPROVED` | normal | `document`, `totals` (per regime), `claims`, `readings` |
| `SCOPE_BLOCKED` | brought-forward loss > 0 | `document: null`, `totals: null`; `scope_blocked[]` has `BROUGHT_FORWARD_UNSUPPORTED` |
| `INPUT_REJECTED` | bad input (section 4) | `error {code, path, message_key, detail}` |
| `INTERNAL_ERROR` | an internal guard fired (a bug, never expected) | `error` with code `INTERNAL_ERROR` |

`workings = {steps[], alternative_total, alternative_document}`. `alternative_total` is keyed `"<REGIME>:<WARNING_CODE>"` (ADR-011) and is null when no ADR-011 warning fired. `alternative_document` is the full document under the alternative absorption reading for every regime where ORDER_DEPENDENT fired (other regimes keep the primary result); null otherwise. Step ids look like `W-OLD-3`; every applied/carry-forward entry and every warning points at one.

## 3. Assumed ICI document (A6)

```
{ ici_version "0.1.0", act "IT_ACT_1961", period "FY2025-26", kind "SINGLE"|"DUAL",
  taxpayer {...optional, plain data, age_category checked if present},
  SINGLE: regime "NEW"|"OLD", heads {...}, set_off {applied[], carry_forward_out[]} (optional)
  DUAL:   by_regime { NEW {heads, set_off?}, OLD {heads, set_off?} }
  brought_forward [ {kind, amount, origin} ] (optional) }
heads = salary.net, house_property.net (signed), business_profession.net (signed, EXCLUDES speculative),
        business_profession.speculative_net (signed), capital_gains.{STCG_111A, LTCG_112A, LTCG_112_NO_INDEX,
        LTCG_112_INDEXED_OPTION, VDA_115BBH}, other_sources.normal, other_sources.special.WINNINGS_115BB
```
Money is a string `^-?(0|[1-9][0-9]*)\.[0-9]{2}$` (ASCII digits, exactly two decimals). Only the three signed heads may be negative. "-0.00" is rejected. No JSON number is accepted anywhere for money.

## 4. Validation and error codes

Strict: unknown field, missing field, wrong type, wrong enum are errors, reported in a fixed order (independent of key order).

| Code | Cause |
|---|---|
| NOT_AN_OBJECT, INVALID_JSON, INVALID_ENCODING | request is not a JSON object / not parseable / not UTF-8 |
| INPUT_TOO_LARGE, INPUT_TOO_DEEP | policy limits (1 MiB, depth 12, 1000 list items, node count); also stops cyclic Python objects |
| DUPLICATE_KEY | a key repeated in JSON text (`run_json` only) |
| MISSING_FIELD, UNKNOWN_FIELD, INVALID_TYPE, INVALID_ENUM | shape errors; pass-through content must be plain data (no float) |
| INVALID_MONEY, NEGATIVE_ZERO, NEGATIVE_NOT_ALLOWED, AMOUNT_OUT_OF_RANGE | money errors; ceiling is a PRODUCT_POLICY parameter |
| UNSUPPORTED_VERSION, ACT_MISMATCH, PERIOD_MISMATCH | wrong ICI version / Act / period (never computed) |
| INVALID_KIND, INVALID_REGIME | kind not SINGLE/DUAL; regime not NEW/OLD |
| PASS_THROUGH_REPEATED | `cg_loss_remaining` supplied for a document that already carries pass-through carry-forward |

## 5. Algorithm (per regime part; DUAL is processed NEW then OLD, independently)

1. Speculative loss (`speculative_net < 0`): never set off; becomes carry-forward `SPECULATIVE_LOSS`; head set to 0.
2. Intra-head: a non-speculative loss absorbs speculative profit first (`INTRA_HEAD`, basis NON_SPEC_LOSS_AGAINST_SPEC_PROFIT).
3. Inter-head: `BUSINESS_LOSS` (remaining negative business net) and `HP_LOSS` (negative house-property net, limited to the cap and only where `HP_INTER_HEAD_ALLOWED[regime]`) are absorbed by eligible pools (`LOSS_TARGETS`; never `NO_SETOFF_POOLS`), most-restricted loss first (`loss_source_order`), in the order of the primary reading (`ABSORPTION_ORDER`).
4. Unabsorbed amounts: `HP_LOSS` (cap excess, no eligible pool, or new regime) carried forward if `HP_LOSS_CF_ALLOWED[regime]` (else recorded as lapsed in workings); `BUSINESS_LOSS` carried forward. Capital loss from `cg_loss_remaining` is appended unchanged.
5. The alternative absorption reading is computed on a copy. If any pool differs: warning `ORDER_DEPENDENT` plus `alternative_total` (and `alternative_document`).
6. Guards: no negative head; `sum(heads after) = sum(heads before) + current-year carry-forward + lapsed` (else INTERNAL_ERROR).

Output document = input document with heads rewritten (non-negative) and `set_off` = existing entries + new ones (`seq` continues). Running the pack on its own output changes nothing (idempotent).

## 6. Parameters (all in pack.json; none in code)

Legal (each with a 1961 and a 2025 citation and a reading level): HP_INTER_HEAD_ALLOWED, HP_INTER_HEAD_CAP, HP_LOSS_CF_ALLOWED (ADR-011), NON_SPEC_LOSS_AGAINST_SPEC_PROFIT, LOSS_TARGETS, NO_SETOFF_POOLS, RATE_CLASS_POOLS, CF_MAX_YEARS, CF_REQUIRES_TIMELY_RETURN. Reading (ADR-011): ABSORPTION_ORDER. PRODUCT_POLICY: MONEY_QUANTUM, MONEY_ROUNDING (declared; set-off only adds and subtracts), MAX_INPUT_BYTES, MAX_JSON_DEPTH, MAX_LIST_ITEMS, MAX_ABS_AMOUNT, CF_KIND_ORDER. Money rounding is a parameter; this pack never rounds.

## 7. Warnings (all have `message_key = setoff.warn.<CODE>`)

| Code | Severity | Fires when (per regime) |
|---|---|---|
| ORDER_DEPENDENT | WARN | the alternative absorption reading leaves different pools (ADR-011) |
| HP_LOSS_CF_NEW_REGIME_READING | WARN | house-property loss unabsorbed in the ADR-011 regime; alternative carry-forward in `alternative_total` |
| HP_LOSS_NO_INTER_HEAD_NEW_REGIME | INFO | house-property loss exists where inter-head set-off is not permitted |
| HP_LOSS_CAP_APPLIED | INFO | house-property loss larger than the cap |
| CARRY_FORWARD_NEEDS_TIMELY_RETURN | WARN | any carry-forward entry whose kind requires a return filed by the due date (filing context is unknown to ICI 0.1.0, PC-04) |
| NO_SETOFF_INCOME_PRESENT | INFO | a current-year loss exists and VDA / winnings income exists (neither is reduced) |

## 8. Totals (per regime)

`gross_total_income`, `normal_rate_income`, `special_rate_income`, `special_rate_by_bucket`, `no_setoff_income`, `carry_forward_current_year`, `set_off_total`. Classification of pools into normal / special / no-set-off is the parameter RATE_CLASS_POOLS + NO_SETOFF_POOLS.

## 9. Non-claims

Speed: p95 compute time is printed by test_pack.py as MEASURED on the build sandbox only. Nothing is claimed about users, concurrency, the Oracle VM or REST (this slice has no interface: no authz or tenant surface). Outputs are CALCULATED_UNAPPROVED, never filing-ready.

## 10. M3 Updates (0.3.0)
- Fixed four Step 0 defects (`SO-01..04`) on `ICI 0.1` wrapper: sum `applied_dict` across multiple sub-buckets under the same head, reject duplicate special buckets (`DUPLICATE_BUCKET`), convert `alternative_document` to `ICI 0.1` shape, and run `_plain` + non-negative `_money` checks across pass-through `credits`, `deductions`, `exempt_income_for_rate`, and `set_off`.
- Exposed all `181` registered tests individually under `unittest discover` (`>= 164`), extended `scenarios.json` (`S36..S45`) for `DUAL` HP restrictions, business loss vs salary refusal, speculative isolation, ADR-012 capital-loss boundary refusal, brought-forward ordering blocks, and multi-bucket CG absorption, plus `10+10` valid/invalid `examples/` (`pack_intake.py -> PASS`).
