# LIABILITY_FY2526 - income-tax liability, milestone M1 core (rules pack, owner DEV-04)

Status `DRAFT_UNAPPROVED`. Synthetic data only. Nothing here is approved, verified by a CA, filing-ready or production-ready.

Given an ICI 0.1 document (see `rulepacks/_contracts/ICI_0_1`) the pack computes, for a resident ordinarily resident individual under the 1961 Act for the financial year ending 31 March 2026: gross total income, total income (rounded under section 288A), slab tax for the new and the old regime (old regime by age category), rebate under section 87A, marginal relief above the new-regime rebate limit, health and education cess, the tax liability rounded under section 288B, and an arithmetic comparison of the two regimes.

It does NOT compute income heads or deductions (other packs do), special-rate income, agricultural income, surcharge (milestone M2), set-off, credits, interest or fees. Out-of-scope input returns `SCOPE_BLOCKED` with reason codes; malformed input raises `PackInputError`.

## Files

| File | Purpose |
|---|---|
| `rules.json` | 14 rules with parameters (value, effective_from, effective_to, source), legal basis for the 1961 Act and the 2025 Act (`UNMAPPED` where not read), edge cases, status. |
| `sources.json` | 21 sources with an honest reading level each. |
| `vectors.json` | test vectors: 30 regression vectors from the Team Lead's golden inputs (`Golden G01` ... `G30`) and further boundary, typical, negative and scope-blocked vectors; every vector has a `derivation`. |
| `reference_impl.py` | `compute(case) -> envelope`; also `round_off`, `slab_tax`. |
| `ici_check.py` | vendored copy of the ICI 0.1 validator (QUESTION DEV-04_Q-003, option A). |
| `ici_examples.json` | the ICI_0_1 examples, run through the vendored check as conformance data. |
| `test_pack.py` | `unittest` suite with an independent Fraction-based oracle and seeded property tests (seed 20261206). |
| `check_mutations.py`, `mutation_results.json` | plants defects in a temporary copy; every one must make a test fail. |
| `OPEN_QUESTIONS.md`, `pack.json`, `MANIFEST.sha256` | open questions, header (all claims false), hashes written by code. |

## Run (Python 3.10+, standard library only)

```
cd rulepacks/LIABILITY_FY2526
python3 -m unittest -v
python3 check_mutations.py mutation_results.json
sha256sum -c MANIFEST.sha256
```

## Input and output

Input: an ICI 0.1 DUAL document (both regimes) or SINGLE document (one regime). Output: the standard envelope. For a computed result `results` has `NEW` and/or `OLD` blocks (every amount a string with two decimals) and `regime_comparison` (null for a SINGLE document). Scope reasons: `PERIOD_NOT_SUPPORTED`, `RESIDENCY_NOT_SUPPORTED`, `SET_OFF_REQUIRED`, `SPECIAL_RATE_INCOME_NOT_IN_M1`, `AGRICULTURAL_INCOME_NOT_IN_M1`, `SURCHARGE_RANGE_NOT_IN_M1`.

## Honesty notes

* The rounding rules (sections 288A and 288B) were read in full on the Income Tax Department site and are the only rules marked `VERIFIED_FROM_PRIMARY`.
* Slabs, 87A rebate and marginal relief rest on the Department's tax-rates page and on excerpts of the Act pages; they are `NEEDS_VERIFICATION` (see `OPEN_QUESTIONS.md`).
* The `derivation` arrays were produced by an independent worksheet script (exact fractions, a different slab method) written before the implementation; they are not hand-typed prose. Values for the vectors listed in `REPORT.md` were also worked out by hand in the session before any code existed. The peer checker has not yet re-derived any vector.
