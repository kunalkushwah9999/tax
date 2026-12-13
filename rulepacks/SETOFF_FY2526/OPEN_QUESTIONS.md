# SETOFF_FY2526 - OPEN QUESTIONS (ADR-011: law silent or ambiguous -> parameter + default + warning + alternative)

Nothing here is decided by a CA. Every reading below is NEEDS_VERIFICATION or MEMORY_ONLY. The product never blocks on these;
it computes the default, warns, and exposes the alternative in `workings.alternative_total` / `workings.alternative_document`.

## Q1  In which order do heads absorb a loss?   (warning ORDER_DEPENDENT)  [ADR-011 item 1]

- **Question for the CA:** section 71 says a loss is set off "against income under any other head" but names no order. May the
  assessee choose which income absorbs the loss (for example slab-rate income before special-rate capital gains, or the reverse)?
  If yes, may TaxDesk default to one order, or must it pick the lower-tax order per regime and say so?
- **Default (parameter ABSORPTION_ORDER.default):** NORMAL_RATE_FIRST = house-property income, other sources, then special-rate
  buckets in the order STCG_111A, LTCG_112_INDEXED_OPTION, LTCG_112_NO_INDEX, LTCG_112A (salary first for a house-property loss).
- **Alternative:** SPECIAL_RATE_FIRST = the special-rate buckets first, then the slab-rate heads.
- **Why not one answer:** the total is identical either way (property test P-ALT-GTI, and an independent max-flow oracle); what changes is
  how much stays slab-rate vs special-rate, and therefore the tax. SETOFF never computes tax (ADR-012); ASSEMBLER runs LIABILITY on both
  documents and shows both.
- **Both numbers, income composition (from the scenarios):**

| Vector | Regime | Default: slab-rate / special-rate | Alternative: slab-rate / special-rate | GTI (both) |
|---|---|---|---|---|
| S08 | old | 6,00,000.00 / 50,000.00 (STCG_111A) | 6,50,000.00 / 0.00 | 6,50,000.00 |
| S09 | old | 0.00 / 2,50,000.00 (LTCG_112A) | 1,00,000.00 / 1,50,000.00 | 2,50,000.00 |
| S23 | new | 0.00 / 40,000.00 (LTCG 112) | 20,000.00 / 20,000.00 | 40,000.00 |
| S24 | old | 2,00,000.00 / 50,000.00 (STCG_111A) | 2,50,000.00 / 0.00 | 2,50,000.00 |
| S30 | old | S09 with the options flipped: primary = alternative above | | 2,50,000.00 |
| S31 | new | 0.00 / 10,000.00 (STCG_111A) | 10,000.00 / 0.00 | 10,000.00 |

- **Both numbers, illustrative tax effect** (rates from memory, MEMORY_ONLY; before cess, surcharge and rebate; resident below 60; business loss 1,00,000, other sources 1,00,000, STCG_111A 1,00,000 in both):
  - E1, old regime, salary 12,00,000: default = tax 1,72,500 on slab income + 20,000 on STCG = **1,92,500**; alternative = 2,02,500 on slab income + 0 = **2,02,500**. Default saves 10,000 (the loss absorbs income taxed at 30% instead of 20%).
  - E2, new regime, salary 14,00,000: default = 90,000 + 20,000 = **1,10,000**; alternative = 1,05,000 + 0 = **1,05,000**. Alternative saves 5,000 (slab marginal rate 15% is below 20%).
  So neither order is always better; the answer depends on the regime and income level.
- **Reading level:** NEEDS_VERIFICATION. **Vectors:** S08, S09, S23, S24, S30, S31 (6; at least 4 required).
- **Decided by:** CA, then the founder. Until then: default as above, warning shown, both documents available.

## Q2  Can an unabsorbed house-property loss be carried forward under the new regime?   (warning HP_LOSS_CF_NEW_REGIME_READING)  [ADR-011 item 2]

- **Question for the CA:** the new regime (s.115BAC) bars setting a house-property loss off against other heads. Does s.71B still let the
  loss be carried forward to be set off against house-property income of later years, with or without a later switch to the old regime?
- **Default (parameter HP_LOSS_CF_ALLOWED.NEW = true):** carried forward (kind HP_LOSS, 8 years, no timely-return condition).
- **Alternative:** the loss lapses (recorded in workings as `hp_loss_lapsed`).
- **Both numbers:** the current-year total income is identical in both readings; only the carry-forward differs.

| Vector | Default carry-forward | Alternative carry-forward |
|---|---|---|
| S02 | 2,50,000.00 | 0.00 |
| S03 (new part) | 1,00,000.00 | 0.00 |
| S28 | 80,000.00 | 0.00 |
| S29 | 3,00,000.00 | 0.00 |
| S31 | 50,000.00 | 0.00 |

- **Reading level:** NEEDS_VERIFICATION. **Vectors:** S02, S03, S28, S29, S31 (5; at least 4 required).

## Q3  Is current-year set-off mandatory?   (design choice, not a warning)

- **Question for the CA:** may an assessee choose to carry a loss forward instead of setting it off in the current year?
- **Default:** set-off is mandatory and maximal (it is what the code does; it also makes the total independent of the absorption order).
- **Alternative:** optional set-off. Example S08: mandatory = gross total income 6,50,000.00 and nothing carried forward; if the assessee could
  decline, GTI would be 8,00,000.00 with 1,50,000.00 carried forward.
- **Reading level:** NEEDS_VERIFICATION. **Vectors:** S08, S11, S15, S22.

## Q4  Confirm: a non-speculative loss may absorb speculative profit; a speculative loss only carries forward   (law appears clear, MEMORY_ONLY)

- Vector S11 (80,000 business loss absorbs 50,000 speculative profit, then 20,000 other sources, 10,000 carried forward) and S10, S26 (speculative loss carried forward, never applied).

## Q5  Carry-forward validity needs the filing section (PC-04)

- Business, speculative and capital losses may be carried forward only if the return was filed by the due date (s.80 reading, MEMORY_ONLY); house-property loss is not subject to that condition. ICI 0.1.0 has no filing context, so every such entry carries `requires_timely_return: true` and the warning CARRY_FORWARD_NEEDS_TIMELY_RETURN.
- Both numbers (S07): carry-forward 3,00,000.00 if filed in time; 0.00 for a belated return. Vectors: S07, S10, S16, S26.
- **Question for the CA:** confirm the s.80 reading and what a belated return (s.139(4)) loses, because belated AY2026-27 returns are open until 31 Dec 2026.
