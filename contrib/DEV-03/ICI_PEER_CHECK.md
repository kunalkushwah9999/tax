# ICI 0.1.0 peer check (DEV-03, slice S1)

Status: DRAFT_UNAPPROVED. Report only: no contract edit. All claim flags false. Synthetic numbers.

**Basis.** Checked against the ICI 0.1.0, ADR-011 and ADR-012 FACTS in COMMON RULES. SPEC.md and
examples V08/V09/I13 were NOT read: GitHub was unreachable from the build sandbox (git has no
network; web fetch returned only a stale snapshot with no rulepacks/ folder). The PRES_FY2526_M1
zip was not attached, so "PRES outputs" means what s.44AD/44ADA/44AE computations must emit.
Every finding is a CANDIDATE request; HANDOFF step 1 confirms each one against SPEC.md.

**Verify every number below:** `python3 -I contrib/DEV-03/ICI_PEER_CHECK/check_peer_vectors.py`
(recomputes all readings from vectors.json + params.json; add `--mutate` for the mutation self-check).

Legal citations are to the Income-tax Act 1961 (FY2025-26 is assessed under it). Reading level
for every 1961 citation here is MEMORY_ONLY; every Income-tax Act 2025 citation is
NEEDS_VERIFICATION. Nothing below is CA-reviewed.

## Summary

| ID | Sev | Mismatch | Request for ICI 0.2 | Owner |
|---|---|---|---|---|
| PC-01 | HIGH | One business_profession.net, two producers (PRES + books pack) | `business_profession.sources[]` with `kind`; SETOFF derives `net` | ICI, ADR-012 |
| PC-02 | HIGH | Is `net` inclusive or exclusive of `speculative_net`? | One SPEC sentence + example pair | ICI |
| PC-03 | HIGH | Capital loss remaining exists only in the CG envelope | `capital_gains.loss_remaining {STCL, LTCL}` | ICI, CG |
| PC-04 | HIGH | s.80 carry-forward validity needs the filing section | `filing_context` | ICI |
| PC-05 | HIGH | Regime comparison can show a saving the filer cannot take | `taxpayer.regime_option` + `filing_context` | ICI, ASSEMBLER |
| PC-06 | MED | Slab-rate STCG has no bucket | bucket `STCG_NORMAL` | ICI, CG |
| PC-07 | MED | VDA income of a trader cannot be isolated | head-independent `VDA_115BBH` | ICI, TRADER |
| PC-08 | MED | Online-game winnings have no bucket | `other_sources.special.ONLINE_GAMES_115BBJ` | ICI |
| PC-09 | MED | Presumptive turnover facts are lost | `sources[].facts` | ICI, PRES |
| PC-10 | MED | One `alternative_total` number cannot show a set-off composition | `workings.alternative_document` | ADR-011 |
| PC-11 | MED | No per-field provenance for explanations | `document_id`, `provenance` map | ICI |
| PC-12 | MED | No shared rejection status / error codes | `INPUT_REJECTED` + `results.error` | ICI |
| PC-13 | LOW | Period/Act identity (confirm only) | required `act`, `period` | ICI |
| PC-14 | LOW | DUAL regime-invariant fields can diverge silently | invariant list + validator rule | ICI |
| PC-15 | LOW | Rounding owner and direction for statutory floors | CEILING for "not less than" floors | ICI, PRES |
| PC-16 | LOW | Other-sources loss not representable | signed `other_sources.normal` or SCOPE_BLOCK | ICI |
| PC-17 | LOW | 35AD / race-horse losses and agricultural income unmarked | `business_profession.flags`, `exempt_income` | ICI |

## What 0.1.0 already gets right

- Only three signed fields; everything else is non-negative, so LIABILITY's SET_OFF_REQUIRED guard stays simple.
- Special-rate capital gains are bucketed by section, and VDA (s.115BBH) and s.115BB winnings are kept apart, so SETOFF can enforce "no set-off against these".
- DUAL documents give both regimes from one input; age categories follow the preceding-day rule.

## Findings

### PC-01 One field, two producers: business_profession.net [HIGH]
Observed: one signed `business_profession.net`; ADR-012 says a head pack nets only its own head.
PRES and a books-based business pack both produce PGBP income, and no rule says who merges them.
No field marks income as presumptive (needed for ITR-4 vs ITR-3 and for s.44AB/44AD(4) logic).
Vector V-PC-01: 44AD digital turnover 1,00,00,000.00 (deemed 6,00,000.00), books business loss
-2,00,000.00, salary 5,00,000.00. Correct merge (s.70(1)): net 4,00,000.00, GTI 9,00,000.00.
Last writer PRES: GTI 11,00,000.00 and the 2,00,000.00 loss vanishes. Last writer books: GTI
5,00,000.00, 2,00,000.00 carried forward and 6,00,000.00 of presumptive income vanishes.
Request: `business_profession.sources[] = {source_id, kind: PRESUMPTIVE_44AD | PRESUMPTIVE_44ADA |
PRESUMPTIVE_44AE | BOOKS, net (signed), speculative (bool), producer {pack_id, pack_version}}`;
`net` becomes derived (sum of non-speculative sources), computed by SETOFF's intra-head step
(ADR-012 amendment); a validator rejects `net != sum(sources)`.
Citations: s.44AD, 44ADA, 44AE, 70(1), 71(2A).

### PC-02 Semantics of net vs speculative_net [HIGH]
Observed: both are signed; FACTS do not say whether `net` includes speculative income.
Vector V-PC-02: true non-speculative -80,000.00, speculative +50,000.00. Exclusive reading: set off
50,000.00 within the head, head income 0.00, business loss c/f 30,000.00. If a producer writes
`net` inclusive (-30,000.00) and SETOFF reads it as exclusive: head income 20,000.00, c/f 0.00.
A 50,000.00 swing from one missing sentence.
Request: SPEC states "`net` excludes speculative; head total = net + speculative_net", with a
valid/invalid example pair. Citations: s.70(1), s.73(1), s.43(5).

### PC-03 Capital loss remaining is outside the document [HIGH]
Observed: the CG pack reports `results.loss_remaining` in its envelope; SETOFF reads and writes
ICI documents, and must pass capital loss through to `carry_forward_out`.
Vector V-PC-03: STCL 50,000.00 and LTCL 30,000.00 left after CG netting. With a document field:
c/f STCL 50,000.00 + LTCL 30,000.00. Document-only pipeline: 80,000.00 never reaches the
carry-forward schedule. STCL and LTCL must stay apart (they absorb different gains later).
Request: `capital_gains.loss_remaining {STCL, LTCL}`, non-negative, written only by the CG pack,
copied (never netted) by SETOFF. Citations: s.70(2), 70(3), 74(1).

### PC-04 Filing context decides whether a loss may be carried [HIGH]
Observed: s.80 lets a business, speculative or capital loss be carried forward only if the return
was filed under s.139(3) by the due date; s.71B (house-property loss) is not in s.80's list.
Belated AY2026-27 returns are being filed until 31 Dec 2026, so this is live now.
Vector V-PC-04: unabsorbed business loss 3,00,000.00 and house-property loss 50,000.00. Return by
due date: c/f 3,00,000.00 + 50,000.00. Belated return u/s 139(4): c/f 0.00 + 50,000.00.
Request: `filing_context {return_section: "139(1)" | "139(4)" | "139(5)" | "139(8A)" | "UNKNOWN",
original_return_section, filed_on}`; each `carry_forward_out` entry carries `requires_timely_return`.
Until then SETOFF warns CARRY_FORWARD_NEEDS_TIMELY_RETURN. Citations: s.80, 139(3), 71B.

### PC-05 Regime availability [HIGH]
Observed: DUAL documents compute both regimes, but nothing says whether the old regime can still
be chosen. As we read s.115BAC(6) (NEEDS_VERIFICATION), a person without business income opts out
of the new regime only in a return under s.139(1); with business income only via Form 10-IEA by
the due date, with limits on switching back.
Vector V-PC-05: gross salary 12,00,000.00, old-regime deductions 1,75,000.00. Taxable OLD
9,75,000.00, NEW 11,25,000.00 (1,50,000.00 lower in OLD). For a belated filer the "old regime
saves" message would be false.
Request: `taxpayer.regime_option {OLD: AVAILABLE | NOT_AVAILABLE | UNKNOWN, basis[]}` plus
`filing_context`. ASSEMBLER rule: never show a saving for a side that is NOT_AVAILABLE or UNKNOWN.

### PC-06 No bucket for slab-rate STCG [MEDIUM]
Observed: the five buckets are all special-rate. STCG outside s.111A (unlisted shares, deemed STCG
u/s 50AA, land held under 24 months) is taxed at slab rates.
Vector V-PC-06: such STCG 1,00,000.00 + salary 6,00,000.00. Correct: normal-rate income
7,00,000.00. Misfiled as STCG_111A: 1,00,000.00 taxed at the s.111A rate. Dropped: 1,00,000.00
under-reported. Request: bucket `STCG_NORMAL`. Citations: s.2(42A), 50AA, 111A.

### PC-07 VDA income outside capital gains [MEDIUM]
Observed: `VDA_115BBH` is a capital-gain bucket, but s.115BBH applies whatever the head (a VDA
trader reports under PGBP) and, as we read s.115BBH(2), no loss may be set off against it.
Vector V-PC-07: VDA trading profit 3,00,000.00, other business loss -1,00,000.00. Isolated: VDA
3,00,000.00 stays whole, loss c/f 1,00,000.00, GTI 3,00,000.00. Netted inside
`business_profession.net`: 2,00,000.00 and the s.115BBH income is understated by 1,00,000.00.
Request: a head-independent `special.VDA_115BBH` (or `business_profession.special.VDA_115BBH`).
TRADER (S5) depends on this. Citation: s.115BBH(1), (2).

### PC-08 Online-game winnings [MEDIUM]
Observed: only `WINNINGS_115BB` exists; net winnings from online games fall under s.115BBJ.
Vector V-PC-08: net winnings 50,000.00, business loss -50,000.00. Separate no-set-off bucket: GTI
50,000.00, loss c/f 50,000.00. Lumped into `other_sources.normal`: loss absorbed, GTI 0.00.
Request: `other_sources.special.ONLINE_GAMES_115BBJ` marked no-set-off. Citations: s.115BBJ,
194BA; the set-off bar is NEEDS_VERIFICATION.

### PC-09 Presumptive turnover facts are lost [MEDIUM]
Observed: only the deemed profit reaches the document. ITR-4 needs turnover split by receipt mode,
and AIS shows GST turnover; a gap between them is a common notice trigger.
Vector V-PC-09: digital 70,00,000.00 and other 10,00,000.00; deemed profit 4,20,000.00 +
80,000.00 = 5,00,000.00. AIS GST turnover 85,00,000.00: gap 5,00,000.00, detectable only if
turnover travels with the document. Request: `business_profession.sources[].facts
{turnover_digital, turnover_other, gross_receipts_44ADA, vehicles_44AE[]}`. Citations: s.44AD(1)
and proviso, 44ADA(1), 44AE.

### PC-10 Alternative output for ADR-011 in SETOFF [MEDIUM]
Observed: ADR-011 asks for `workings.alternative_total`. For set-off order the total is often the
same; what changes is how much income stays slab-rate vs special-rate, which changes the tax.
Vector V-PC-10: business loss 1,00,000.00, other sources 1,00,000.00, STCG_111A 1,00,000.00. GTI
1,00,000.00 either way; normal-rate-first leaves special-rate 1,00,000.00, special-rate-first
leaves normal-rate 1,00,000.00. Request: allow `workings.alternative_document` (a full ICI
document under the alternative reading) beside `alternative_total`, so ASSEMBLER can run LIABILITY
on both and show both tax figures.

### PC-11 Provenance and workings references [MEDIUM]
Vector V-PC-11: house-property loss -2,50,000.00 (HP pack), salary 9,00,000.00. SETOFF sets off
2,00,000.00 (s.71(3A) cap), c/f 50,000.00, salary after 7,00,000.00. The explanation line must cite
the HP pack's workings and SETOFF's workings; 0.1.0 has no place for either.
Request: `document_id`, `parent_document_id` and `provenance {field_path: {pack_id, pack_version,
workings_ref}}`, so explanations survive transformations and stale documents are detectable.

### PC-12 Rejection vocabulary [MEDIUM]
Observed: COMMON RULES name DRAFT_UNAPPROVED, CALCULATED_UNAPPROVED and SCOPE_BLOCKED; LIABILITY
refuses negative heads with SET_OFF_REQUIRED, but there is no shared status for rejected input.
Vector V-PC-12 (I13-like): LIABILITY receives `house_property.net` -2,50,000.00. Expected: status
INPUT_REJECTED, `results.error {code: SET_OFF_REQUIRED, path: house_property.net}`; ASSEMBLER stops.
Request: status INPUT_REJECTED + `results.error {code, path, message_key}` + one shared code list.

### PC-13 Period and Act identity [LOW, confirm]
Vector V-PC-13: a document for tax year 2026-27 under the 2025 Act sent to SETOFF_FY2526 must be
rejected (PERIOD_MISMATCH), never computed. Request (if absent): required `act` and `period`;
pack.json declares the accepted pair.

### PC-14 DUAL regime-invariant fields [LOW]
Vector V-PC-14: `business_profession.net` NEW 6,00,000.00 vs OLD 6,00,500.00 (a typo). Nothing
flags it and the comparison shows a false 500.00 difference. Request: list the regime-invariant
fields (presumptive profit, CG buckets, winnings, ...) and a validator rule
REGIME_INVARIANT_MISMATCH.

### PC-15 Rounding for statutory floors [LOW]
Vector V-PC-15: digital turnover 12,34,567.89 x 6% = 74,074.0734. HALF_UP gives 74,074.07, below
the "not less than" floor; CEILING gives 74,074.08. Request: ICI states that head packs round
their own outputs to paise with the period's rounding parameter and that statutory floors use
CEILING. How the e-filing utility rounds is NEEDS_VERIFICATION.

### PC-16 Other-sources loss [LOW]
Vector V-PC-16: other sources -20,000.00 (e.g. letting of plant with depreciation), salary
5,00,000.00. Signed: GTI 4,80,000.00. Forced to zero: 5,00,000.00. Request: allow a signed
`other_sources.normal`, or require the OS pack to SCOPE_BLOCK. Citation: s.71(1).

### PC-17 Markers for losses SETOFF must not treat as ordinary [LOW]
Vector V-PC-17: loss of a specified business u/s 35AD -1,00,000.00, other sources 1,00,000.00. As
we read s.73A: no inter-head set-off, GTI 1,00,000.00, c/f 1,00,000.00. Without a marker SETOFF
treats it as an ordinary business loss: GTI 0.00. Request: `business_profession.flags
[SPECIFIED_BUSINESS_35AD, RACE_HORSES_74A]` so packs can SCOPE_BLOCK; and
`exempt_income.agricultural_net` for rate purposes (LIABILITY, both regimes).

## Assumptions SETOFF (S2) codes against until ICI answers

| ID | Assumption | From |
|---|---|---|
| A1 | `business_profession.net` excludes speculative | PC-02 |
| A2 | Capital loss reaches SETOFF as request field `cg_loss_remaining {STCL, LTCL}` | PC-03 |
| A3 | No filing context: every s.80 carry-forward gets `requires_timely_return` + warning | PC-04 |
| A4 | ADR-011 output: `workings.alternative_total` + `workings.alternative_document` | PC-10 |
| A5 | Rejected input: status INPUT_REJECTED + `results.error {code, path}` | PC-12 |
| A6 | Document shape: heads under `heads`, DUAL parts under `by_regime.NEW/OLD`, `ici_version` "0.1.0", `act`, `period` | FACTS only, unconfirmed |
