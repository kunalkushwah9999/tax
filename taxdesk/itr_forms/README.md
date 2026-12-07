# Which ITR form? — rule table, reviewer workflow and honest limits

This folder is the engineering and review kit for TaxDesk's **ITR form-applicability guide** (financial year 2025-26,
assessment year 2026-27). The guide takes up to 17 yes/no-style declarations from a person and shows which of ITR-1,
ITR-2, ITR-3 and ITR-4 their own answers **do not rule out**. It never computes tax, never releases a number, never
files anything, and its status is always *pending independent review*.

Synthetic data only. Nothing here is tax advice, a CA opinion, an official instruction or a filing.

## How the decision is made (plain words)

1. Every question starts as **UNKNOWN**. UNKNOWN is never treated as "no", "zero" or "eligible".
2. For each form, each of its rules is **PASS** (your answer is allowed), **FAIL** (your answer rules the form out) or
   **UNKNOWN** (you have not answered).
3. A form is **NOT_ELIGIBLE** if any rule FAILs (even if other answers are unknown), **UNDETERMINED** if nothing fails but
   something is unknown, and **ELIGIBLE** only if every rule passes. "ELIGIBLE" here means *no bar found in the rules we hold*.
4. If the person has no business or professional income the simpler form is ITR-1, else ITR-2. With business income the
   simpler form is ITR-4, else ITR-3. A form is **suggested** only when it is ELIGIBLE. If the simpler form is only
   UNDETERMINED the guide asks for the missing answers instead of jumping to the broader form. If the simpler form is
   NOT_ELIGIBLE and the broader form is ELIGIBLE, the broader form is suggested.
5. If the return is not for an individual (HUF, firm, company, trust) the guide stops: *outside this guide*.
6. Separately from legal fit, the guide says whether TaxDesk's **starter preparation pack** (salary and ordinary interest,
   no house property, no capital gains, no agricultural income) could cover the situation. A form that is legally usable
   can still be outside what this product prepares. These are two different gates.

Every response carries `filing_available=false`, `tax_values_released=false`, `ca_required_determined=false`,
`statutory_form_eligibility_approved=false` and `official_instruction_check_required=true`.

## Rule table

Each cell lists the declared values the form tolerates. `any` means the form has no rule on that question here.
Any other declared value rules the form out. This table is checked against `verifier.py` by `test_forms.py`.

| Fact | Question | ITR-1 accepts | ITR-4 accepts | ITR-2 accepts | ITR-3 accepts |
|---|---|---|---|---|---|
| `individual` | Return is for an individual | `YES` | `YES` | `YES` | `YES` |
| `residency` | Residential status | `ROR` | `ROR` | any | any |
| `income_above_50_lakh` | Total income above ₹50 lakh | `NO` | `NO` | any | any |
| `business_profession` | Business or professional income | `NONE` | `PRESUMPTIVE_ONLY` | `NONE` | `PRESUMPTIVE_ONLY`, `REGULAR_OR_OTHER` |
| `capital_gains` | Capital gains | `NONE`, `LTCG_112A_WITHIN_LIMIT` | `NONE`, `LTCG_112A_WITHIN_LIMIT` | any | any |
| `losses_carried` | Loss brought forward or to carry forward | `NO` | `NO` | any | any |
| `house_property` | House properties with income or loss | `NONE`, `ONE`, `TWO` | `NONE`, `ONE`, `TWO` | any | any |
| `agricultural_income` | Agricultural income | `NONE`, `UP_TO_5000` | `NONE`, `UP_TO_5000` | any | any |
| `winnings` | Lottery, race, card-game or online-game winnings | `NO` | `NO` | any | any |
| `virtual_digital_assets` | Income from virtual digital assets | `NO` | `NO` | any | any |
| `foreign_assets` | Foreign asset or signing authority | `NO` | `NO` | any | any |
| `foreign_income` | Income from outside India | `NO` | `NO` | any | any |
| `foreign_tax_relief` | Relief for foreign tax (90, 90A, 91) | `NO` | `NO` | any | any |
| `director` | Director of a company | `NO` | `NO` | any | any |
| `unlisted_equity` | Held unlisted equity shares | `NO` | `NO` | any | any |
| `esop_deferred_tax` | Deferred tax on start-up ESOP | `NO` | `NO` | any | any |
| `tds_194n` | Tax deducted under 194N on cash withdrawals | `NO` | any | any | any |

ITR-1 carries 17 rules, ITR-4 16 (it has no rule on section 194N), ITR-2 and ITR-3 two each: 37 in all.

## Where the rules came from, and what is still open

**5.2.0** compiled the rules from secondary summaries (ClearTax, Zoho Payroll academy, Business Today, Upstox) plus some
earlier-year recollection marked `E`.

**5.2.1 (10 Nov 2026)** reconciled them against official sources: the Income Tax Department portal help pages (P1 for
salaried individuals, P6 for non-resident individuals), CBDT Notification No. 45/2026 (P2) and the notified ITR-1, ITR-4
and ITR-2 forms (P3, P4, P5). The links are in the guide itself and in `source_register.md`. **An automated fetch tool read
those documents and summarised them. No person has compared them with this table, so this is not an independent review and
not an approval.** The reconciliation:

- confirmed the main limits for ITR-1 and ITR-4: resident and ordinarily resident, total income up to ₹50 lakh (not counting
  long-term gains under section 112A up to ₹1.25 lakh), agricultural income up to ₹5,000, up to two house properties, no
  losses carried, no foreign assets, not a director, no unlisted equity shares, no deferred ESOP tax;
- **removed one wrong rule**: section 194N was treated as a bar to ITR-4 on the strength of an unverified earlier-year recollection. Neither the
  notified ITR-4 form nor the portal overview lists it, so it is now a bar to ITR-1 only (37 rules instead of 38);
- left some rules in place **on purpose and as conservative**, because the sources read do not settle them (see below).
  A wrong bar only sends a person to the broader form; it never makes a form look usable when it is not.

Open points that the reviewer must settle:

- Whether the 50 lakh test is measured before or after Chapter VI-A deductions (the portal page words it as total income
  excluding 112A gains up to ₹1.25 lakh).
- Presumptive-scheme conditions (turnover or receipts limits, eligible professions, vehicle counts) are declared, not tested.
- Clubbing of a spouse's or minor child's income is not assessed.
- HUF, firm, company and trust returns are outside the guide.
- Residential status is a declaration; the guide does not compute it.
- Audit requirements and due dates are not determined.
- Whether ITR-2 may be filed by someone who also qualifies for ITR-1. The portal overview calls ITR-2 the form for individuals
  who cannot use ITR-1; the ITR-2 form header only excludes business or professional income. The guide shows ITR-2 as having
  no bar but always suggests the simpler form first. ITR-4 is optional even when it is allowed.
- House properties: the portal overview still says one house property for ITR-1 and ITR-4, while Notification 45/2026 and the
  notified forms say up to two. The guide follows the notified forms.
- Income from outside India is a bar to ITR-4 here because the portal overview lists it; the notified ITR-4 form header names
  only foreign assets.
- Lottery and race winnings, virtual digital asset income and relief under section 90, 90A or 91 are bars to ITR-1 and ITR-4
  here as a conservative reading from earlier-year instructions and secondary summaries. The AY 2026-27 portal pages and form
  headers that the tool read do not list them.

## Scope answers against form declarations (5.3.0)

A draft holds two sets of the person's own declarations: the 14 ITR scope answers (the ITR tab) and the 17 form declarations
(the Which ITR form tab). Some of them describe the same thing. From 5.3.0 TaxDesk compares them and reports any
contradiction. It changes neither side and decides nothing.

- A contradiction is reported only when **both sides are known**. UNKNOWN on either side is never a contradiction.
- It shows as a notice in the Which ITR form tab, in `declaration_conflicts` of the ITR readiness response, and as the
  action-needed task `declarations_consistent`, which keeps the draft from reading "declared complete".
- Nothing is repaired or chosen for the person, and nothing here is a tax determination.

| Scope question | Linked form declarations | Reported as a contradiction when |
|---|---|---|
| `individual` | `individual` | scope YES and the form says NO, or scope NO and the form says YES |
| `ordinary_resident` | `residency` | scope YES and the form says RNOR or non-resident; scope NO and the form says ROR |
| `business_or_profession` | `business_profession` | scope NO and the form says presumptive or regular business; scope YES and the form says none |
| `capital_gains` (the scope wording includes virtual digital assets) | `capital_gains`, `virtual_digital_assets` | scope NO and either shows gains or VDA income; scope YES and both are declared absent |
| `house_property` | `house_property` | scope NO and the form says one, two or more than two; scope YES and the form says none |
| `agricultural_income` | `agricultural_income` | scope NO and the form says any amount; scope YES and the form says none |
| `directorship_or_unlisted_shares` | `director`, `unlisted_equity` | scope NO and either is YES; scope YES and both are NO |
| `loss_adjustment` | `losses_carried` | scope NO and the form says a loss is carried. Scope YES is never contradicted: a loss can be set off within the year without being carried |
| `foreign_income_or_assets` | `foreign_assets`, `foreign_income`, `foreign_tax_relief` | scope NO and any of them is YES. Scope YES is never contradicted: the scope question is wider than these three |
| `special_rate_or_other_income` | `winnings`, `virtual_digital_assets` | scope NO and either is YES. Scope YES is never contradicted |
| `salary_and_ordinary_interest_only` | business, capital gains, house property, agricultural income, winnings, VDA, foreign income | scope YES and any of those is declared present |

The other three scope questions (`adult_under_60_throughout_fy`, `audit_or_certification`, `notice_or_dispute`) have no
counterpart in the form declarations and never produce a contradiction.

Independent check: `verifier.SCOPE_CONTRADICTIONS` states the same table the opposite way round (what would contradict each
answer), and `itr_forms/test_forms.py` compares it with the Java logic on 34,166 scope-and-declaration combinations. As with
the form rules, that catches implementation slips, not a wrong table.

## What the tests can and cannot prove

- `verifier.py` is a second implementation written from this table, not ported from the Java code. `test_forms.py` feeds
  the same declarations to the Java service logic and to the verifier (all single changes, all pairs over three baselines,
  seeded random and sparse-unknown samples, invalid shapes) and requires identical answers.
- That catches **implementation slips**. It cannot catch a **wrong rule**, because both programs encode the same reading of
  the same sources (official pages read by a tool, plus secondary summaries), and the same author wrote both.
- Only independent reviewer expectations can catch a wrong rule. They are **blank**: 0 of 12 reviewer cases are approved.
  Nobody may fill them from TaxDesk output. `review_forms.py` counts only what a named human wrote, refuses incomplete
  records, never overwrites the shipped file and never repairs a disagreement: a mismatch between a reviewer and the engine
  is reported as a finding.

## Commands

```
python3 itr_forms/test_forms.py                         # differential + corpus tests (needs startup_app/build from build.py)
python3 itr_forms/review_forms.py packet --out DIR      # blank reviewer packet: inputs only, no engine output
python3 itr_forms/review_forms.py import FILLED.csv --out NEW.json
python3 itr_forms/review_forms.py check [--cases NEW.json] [--no-java]
```

The reviewer should answer from the official ITR instructions and utility, record an evidence id and the reference
version, and state that the expectations were written without looking at TaxDesk output. Only then does `check` count an
approval, and only then does it compare the reviewer's answer with the engine.

`reviewer_cases_v1.json` is the shipped, deliberately blank file. The release preflight fails if it ever carries an
expectation or an approval; keep reviewer results in a separate file.
