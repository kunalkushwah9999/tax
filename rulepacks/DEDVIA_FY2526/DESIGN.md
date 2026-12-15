# DESIGN - DEDVIA_FY2526 (Chapter VI-A), M2 (DEV-01)

Status: DRAFT_UNAPPROVED. Built on S1 (M1) and extended in M2 after reading frozen `ICI_0_1` and `RETURN_INPUT_V1` specs/examples: added Section 8 adapters (`from_return_input`, `to_ici_part`) bridging both contracts cleanly while keeping internal assumed ICI `"0.1.0"` schema isolated inside `Engine` so existing pipeline callers stay compatible.

## 1. Who is hurt today, and how others handle it
- **Taxpayer**: claims 80C / 80D above the cap or in the wrong regime, sees a smaller saving and no reason; claims
  deductions without papers and later gets a notice.
- **CA**: re-checks every deduction by hand, chases missing documents on WhatsApp, has no per-line "claimed vs supportable".
- **Founder / ops**: support tickets "why is my deduction less?"; one wrong number costs trust.
- **Others** (design assumptions, SECONDARY, NEEDS_VERIFICATION - I did not test any product): self-file apps (ClearTax,
  Tax2win, Quicko, TaxBuddy, myITreturn) collect section by section and show a final saving; the cap, its reason and the
  document needed are rarely first-class output. The government portal pre-fills and validates totals but explains little.
  CA desktop tools (Winman, CompuTax) compute well but are form-centric. No competitor claim is used in public wording.

## 2. Options
| Option | Advantages | Disadvantages | Fix |
|---|---|---|---|
| A. One function per section, constants inside code | fastest | hidden legal constants; regime `if/else`; 2025-Act renumbering edits code | rejected (HARD RULE 4) |
| B. Everything in a JSON rule DSL | audit-friendly | 80D / 80G / 80GG interplay becomes a mini-language, hard to test | DSL only for tables |
| **C. Hybrid (chosen)**: parameters, regime tables, citations (both Acts), proof hints in JSON + few typed handlers | auditable, reusable by checklist/UI, order-dependence explicit | more moving parts | AST test "no numeric literal in code", mutation tests, hand-derived vectors |

## 3. Disadvantages confronted
- **2025 Act renumbers** (80C->123, 80D->126 ...): `sources.json` carries a 1961 and a 2025 citation per section and a
  reading level; sub-sections are NEEDS_VERIFICATION. Test: DV-META-01.
- **Regimes allow different deductions**: one table `regimes.{OLD,NEW}.allowed_sections` + 80CCD(2) rate per regime x employer
  type; no regime `if/else` in code. Tests DV-REG-01..04.
- **Cap interactions are order-dependent** (ADR-011): five readings RD-01..RD-05 are parameters with a default; the engine
  re-runs with the alternative, emits `ORDER_DEPENDENT` / `*_READING` and `workings.alternative_total`; >=4 vectors each;
  numbers for the CA in OPEN_QUESTIONS.md.
- **Family / dependant definitions differ per section**: the user states explicit flags (80D bucket, 80DD dependant claims 80U,
  80DDB patient senior); the pack never infers a relationship. Tests DV-D80-*, DV-DIS-*.
- **Users over-claim without proof**: every claim carries `proof` HAVE / MISSING / UNKNOWN; output per line = `claimed`,
  `allowed` (law), `supportable` (law AND proof on hand), `proof_hint`. Tests DV-SUP-01..03.
- **Unknown ICI layout**: strict adapter, unknown capital-gain bucket or head = SCOPE_BLOCKED, never silently ignored.

## 4. Chosen design
validate (strict, collects codes) -> per regime: GTI, special-rate income S, base `B = max(0, GTI - S)` (80A(2) and the
special-rate provisos, NEEDS_VERIFICATION) -> line handlers in fixed order -> 80CCE combined cap (80C, 80CCC, 80CCD(1)) ->
80GG then 80G (circular, RD-02) -> overall limit `chapter_via_allowed = min(sum, B)` (always <= sum of per-section amounts,
consistent with invalid example I16) -> supportable re-run -> alternative re-runs -> envelope.
Each reduction is a **cap step** {code, limit, before, after}; `cap_applied` / `cap_reason` are the last step.
Money = 2-decimal strings, Decimal only, rounding mode is a PRODUCT_POLICY parameter (default ROUND_DOWN: never give more than the law).
**M2 scope update**: Section `80EEB` (electric vehicle loan interest up to Rs 1,50,000, sanctioned 2019-04-01..2023-03-31) moved into modelled sections; `80D` `workings.preventive_kept` now reflects bucket-cap truncation (F-DED-04); missing parameters return `SCOPE_BLOCKED` (`MISSING_PARAMETER`) instead of `INTERNAL_ERROR` (F-DED-05).
**Still out of scope (M2, SCOPE_BLOCKED when claimed)**: HUF, non-resident, 80EE / 80EEA / 80GGA / 80QQB / 80RRB / 80LA /
80CCH(2) / 80JJAA; brought-forward items; LIC sum-assured test, tuition-fee two-child test, donee eligibility lists (warned,
not checked); Java port; REST (this slice has no interface).

## 5. PROBLEM -> FEATURE / RULE -> TEST ID
| Problem | Feature / rule | Test IDs |
|---|---|---|
| 80C above Rs 1.5 lakh | section cap + `cap_reason SECTION_CAP_80C` | DV-C80-01..06 |
| 80C + 80CCC + 80CCD(1) together above cap | combined cap 80CCE, fixed allocation order | DV-CCE-01..04 |
| NPS: 10% / 20% / 14% limits, 1B extra, same rupee twice | 80CCD(1), (1B), (2) by regime x employer | DV-CCD-01..08, DV-REG-* |
| 80D age, parents, check-up, cash premium | buckets, aggregate Rs 5,000, cash premium refused | DV-D80-01..12 |
| Disability / disease / loan interest / EV loan | flat 80DD / 80U, 80DDB net of reimbursement, 80E 8-year window, 80EEB EV sanction window & cap | DV-DIS-01..08, DV-E80-01..04, DV-EEB-01..12 |
| Donations: cash > Rs 2,000, 10% limit, party PAN | 80G classes, qualifying limit, 80GGC, `missing_details` | DV-G80-01..10 |
| Rent without HRA | 80GG three-way minimum + 10BA flag | DV-GG-01..05 |
| Savings interest, senior vs not | 80TTA / 80TTB by age category | DV-TT-01..06 |
| Deductions larger than income, capital gains | overall limit on `B`, special-rate buckets excluded | DV-OVR-01..05 |
| Law silent / ambiguous | RD-01..RD-05, alternative_total, warnings | DV-RDG-01..05 x4 |
| Wrong regime | NEW allows only 80CCD(2); claims lost are reported | DV-REG-01..04 |
| Deduction without proof | claimed / allowed / supportable + proof_hint | DV-SUP-01..03 |
| Bad or hostile input | strict parser, reason codes, never a crash | DV-IN-01..30 |
| Drift between code and law table | no numeric literal in code; manifest | PR-AST, mutations |
