# DEV-03 S1 - ICI 0.1.0 peer check - DESIGN (max 2 pages)

Status: DRAFT_UNAPPROVED. All claim flags false. Synthetic numbers only.

Basis (read this first): the repo was unreachable from the build sandbox (git: no network;
web fetch: only a stale snapshot that has no rulepacks/ or team/ folder; raw URLs refused).
So this check is made against the ICI 0.1.0 / ADR-011 / ADR-012 FACTS in COMMON RULES, not
against SPEC.md or examples V08/V09/I13. The PRES_FY2526_M1 zip was not attached, so "PRES
outputs" means what a s.44AD/44ADA/44AE computation must emit, not the delivered code.
Every finding is therefore a CANDIDATE until HANDOFF step 1 confirms it against SPEC.md.

## 1. Who is hurt today

| Who | How a contract gap hurts them |
|---|---|
| Taxpayer | A gap becomes a silent wrong number: a books loss overwritten by presumptive profit (PC-01), a capital loss that never reaches the carry-forward schedule (PC-03), an "old regime saves Rs X" message for a belated filer who may not be allowed to choose the old regime (PC-05). Result: excess tax, a lost carry-forward, or an intimation/notice. |
| CA | Cannot trace a pack-to-pack number back to its workings (PC-11), so re-derives set-off by hand. Any number without a trail is not trusted. |
| Founder-ops | Nine packs are written in parallel against one contract. Every ambiguity becomes an integration bug found late, a support ticket, and rework on a frozen pack. |

How others do it (MEMORY_ONLY / SECONDARY, not re-verified): ClearTax, Tax2win, Quicko,
TaxBuddy, myITreturn and the CA desktop tools (Winman, CompuTax) are single engines, so they
have no inter-pack contract; their de-facto interchange is the department's ITR JSON schema,
whose schedules (BP, CG, OS, CYLA, BFLA, CFL, SI, VDA) already separate presumptive from
regular business, special-rate income by section, and losses by kind and year. The portal
pre-fills from AIS/26AS and validates the uploaded JSON. Lesson: ICI must carry at least what
those schedules need, or TaxDesk loses exactly where it plans to win (complex cases, notices,
explainable workings).

## 2. Design options

| Option | Advantages | Disadvantages | Fix for each disadvantage |
|---|---|---|---|
| A. Prose review only | Fast; cheap | Claims are unverifiable; the lead must redo the arithmetic; drifts from the code | Attach executable vectors (this is option B) |
| B. Findings + machine-checked vectors + checker script (CHOSEN) | Every number can be rerun with `python3 -I`; vectors become seeds for ICI 0.2 tests and for SETOFF/ASSEMBLER tests | Built on FACTS, not SPEC.md; 2025-Act section numbers unknown; same author writes vectors and checker | Each finding marked CANDIDATE with a confirm step; only FACTS dotted paths used; 2025 citations NEEDS_VERIFICATION; the checker recomputes every number from inputs + params.json and is itself mutation-tested |
| C. Draft an ICI 0.2 patch | Fastest path to a fixed contract | Forbidden (no contract edit; outside namespace); skips lead review | Requests only, each with a proposed field/rule; the lead decides |

Chosen: B. A request without a vector is an opinion; a vector without a checker is a typo
waiting to happen.

## 3. Out of scope

Editing ICI or the ADRs; rebuilding or touching PRES; computing tax (LIABILITY's job);
brought-forward losses (BROUGHT_FORWARD_UNSUPPORTED); mapping to the Income-tax Act 2025
beyond flagging NEEDS_VERIFICATION.

## 4. Problem -> request -> test

| Problem | Request (ICI 0.2 candidate) | Test ID |
|---|---|---|
| Two producers write one business_profession.net; one value is silently lost | PC-01: business_profession.sources[] with kind; SETOFF derives net | T-PC-01 |
| net vs speculative_net semantics unstated (50,000 swing in the vector) | PC-02: "net excludes speculative" + example pair | T-PC-02 |
| Capital loss remaining lives only in the CG envelope | PC-03: capital_gains.loss_remaining {STCL, LTCL} | T-PC-03 |
| s.80 carry-forward validity needs the filing section | PC-04: filing_context | T-PC-04 |
| Regime comparison may show an impossible saving | PC-05: taxpayer.regime_option + filing_context | T-PC-05 |
| Slab-rate STCG has no bucket | PC-06: STCG_NORMAL | T-PC-06 |
| VDA income of a trader cannot be isolated | PC-07: head-independent VDA_115BBH | T-PC-07 |
| Online-game winnings have no bucket | PC-08: ONLINE_GAMES_115BBJ | T-PC-08 |
| Presumptive turnover facts lost (ITR-4, AIS/GST mismatch notices) | PC-09: sources[].facts | T-PC-09 |
| One alternative_total number cannot show a set-off composition | PC-10: workings.alternative_document | T-PC-10 |
| No per-field provenance for explanations | PC-11: document_id + provenance map | T-PC-11 |
| No shared rejection status / codes | PC-12: INPUT_REJECTED + results.error | T-PC-12 |
| Period/Act identity (confirm) | PC-13: required act + period | T-PC-13 |
| DUAL regime-invariant fields can diverge | PC-14: invariant list + validator rule | T-PC-14 |
| Rounding owner/direction for statutory floors | PC-15: CEILING for floors | T-PC-15 |
| Other-sources loss not representable | PC-16: signed other_sources.normal or SCOPE_BLOCK | T-PC-16 |
| 35AD / race-horse losses and agricultural income unmarked | PC-17: flags + exempt_income | T-PC-17 |

Method mapping: (a) vectors hand-derived first; (c) checker recomputes every reading from
vector inputs + params.json (legal constants with citations, none in code); (d) mutation
self-check of the checker; (f) loader rejects floats, NaN and duplicate keys; (h) clean-room
rerun from the zip. (e) property tests and (g) security/REST do not apply to a report slice
(DECISIONS D-07).
