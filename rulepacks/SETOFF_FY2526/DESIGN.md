# SETOFF_FY2526 - DESIGN (max 2 pages)

Status: DRAFT_UNAPPROVED. Claim flags false. Current-year losses only (BROUGHT_FORWARD_UNSUPPORTED).
Basis: ICI 0.1.0 / ADR-011 / ADR-012 FACTS only; SPEC.md and examples V08/V09/I13 were unreadable (repo
unreachable), so the document shape is ASSUMED (assumption A6 in contrib/DEV-03/ICI_PEER_CHECK.md).

## 1. Who is hurt today

| Who | Pain |
|---|---|
| Taxpayer | Loss rules confuse everyone. A house-property loss above Rs 2,00,000 claimed in full, a business loss set off against salary, or a loss absorbed by lottery/VDA income is wrong and invites an adjustment notice; the opposite error (not setting off what is allowed) overpays tax. |
| CA | Must redo the current-year loss adjustment schedule by hand to trust a tool, and cannot see why one head was reduced before another. |
| Founder-ops | A set-off bug looks like a tax bug (LIABILITY) and costs support time; ambiguity in absorption order creates "your number differs from my CA's" tickets. |

How others do it (MEMORY_ONLY / SECONDARY, not re-verified): the portal's ITR-2/3 utilities and the
self-file apps (ClearTax, Tax2win, Quicko, TaxBuddy, myITreturn) compute the current-year loss adjustment
schedule inside one engine and show the result per head; CA desktop tools (Winman, CompuTax) do the same.
None of them (as far as we know) shows both absorption orders or explains the choice. Gap TaxDesk can use:
a visible set-off trail and an honest "this depends on a reading" warning.

## 2. Options

| Option | Advantages | Disadvantages | Fix |
|---|---|---|---|
| A. One fixed absorption order, silent | Simple; one number | Hides a real legal ambiguity; can mislead when special-rate income is involved | Declare the order as a parameter and warn (option B) |
| B. Declared default order + computed alternative (CHOSEN) | Same total either way is provable (property test), the ambiguity is visible, tax impact can be computed later by running LIABILITY on both documents (ASSEMBLER) | Two computations; the alternative document adds size and one more thing to explain | Alternative computed only on a copy; shown only when the compositions really differ (ORDER_DEPENDENT) |
| C. Search for the tax-optimal allocation | Best number for the taxpayer | Needs LIABILITY inside SETOFF (breaks ADR-012 order), unknown legality of a free choice, hard to explain | Do the comparison in ASSEMBLER (S3) from the two documents; SETOFF stays pure |

Chosen: B. Loss sources are processed most-restricted first (business loss cannot touch salary, house-property
loss can), which maximises current-year set-off under both readings (property test P-ALT-GTI).

## 3. Rules implemented (all permissions, limits and orders are parameters in pack.json)

1. Intra-head (PGBP): speculative loss is never set off (carried forward only); a non-speculative loss may absorb speculative profit of the same year.
2. Inter-head: house-property loss up to a cap, only where the regime permits (old: yes, new: no); business loss never against salary; nothing against VDA (s.115BBH) or winnings (s.115BB) income.
3. Capital loss: not ours. `cg_loss_remaining {STCL, LTCL}` is passed through to `carry_forward_out`.
4. Carry-forward: data only, with `max_years`, `requires_timely_return` (s.80 reading) and a warning when filing context is unknown (PC-04).
5. ADR-011: absorption order (ORDER_DEPENDENT) and new-regime house-property loss carry-forward (HP_LOSS_CF_NEW_REGIME_READING); each has a stated default, an alternative in `workings.alternative_total`, >= 4 vectors and a CA question in OPEN_QUESTIONS.md.
6. Output heads are never negative, so LIABILITY's SET_OFF_REQUIRED guard stays quiet; conservation is asserted inside the pack.

## 4. Out of scope

Brought-forward losses (SCOPE_BLOCKED), s.35AD/73A and race-horse losses (no marker in ICI, PC-17), unabsorbed
depreciation, clubbing, losses of firms/companies, capital-loss netting (CG pack), tax computation (LIABILITY).

## 5. Problem -> rule -> test

| Problem | Feature / rule | Test IDs |
|---|---|---|
| House-property loss claimed beyond the cap | HP_INTER_HEAD_CAP; excess to carry-forward | S01, S04, S05, S06, S21, P-CAP |
| New-regime house-property loss set off wrongly | HP_INTER_HEAD_ALLOWED[NEW]=false | S02, S03, S28, S29, P-CAP |
| Business loss reducing salary | LOSS_TARGETS excludes salary | S07, P-FORBIDDEN |
| Loss reducing lottery / VDA income | NO_SETOFF_POOLS | S12, S13, P-FORBIDDEN |
| Speculative loss used against other income | speculative loss carry-forward only | S10, S26, P-FORBIDDEN |
| Non-speculative loss vs speculative profit | intra-head step | S11 |
| Which head absorbs first | ADR-011 ORDER_DEPENDENT + alternative | S08, S09, S23, S24, S30, S31 |
| New-regime HP loss carry-forward unclear | ADR-011 HP_LOSS_CF_NEW_REGIME_READING | S02, S03, S28, S29, S31 |
| Capital loss disappears | cg_loss_remaining pass-through | S16, T-PASS-REPEAT |
| Carry-forward lost in a belated return | requires_timely_return + warning | S07, S10, S16 |
| Old losses silently ignored | BROUGHT_FORWARD_UNSUPPORTED | S17 |
| Negative heads reaching LIABILITY | output never negative, conservation | P-NONNEG, P-CONSERVE |
| Garbage input crashes the pipeline | strict validation, error codes, never a crash | H-01 .. H-30 |
| Orchestration double-applies set-off | idempotence | P-IDEM, T-PASS-REPEAT |
| Dict key order changes a result | canonical processing order | P-KEYORDER |
| DUAL differs from two SINGLE runs | per-regime isolation | S03, S24, P-DUAL |
