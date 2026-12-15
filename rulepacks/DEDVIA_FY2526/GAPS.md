# GAPS - DEDVIA_FY2526 0.2.0 (M2)

Re-read as (1) a hostile reviewer, (2) a CA, (3) an ordinary taxpayer on a cheap phone. Severity: HIGH = can give a wrong or
unusable result or blocks integration; MED = limits who or what is covered; LOW = polish. Nothing here is approved.

## A. Fixed during the gap check (kept so the lead can see what the tests found)

| Id | What was wrong | Found by | Fix |
|---|---|---|---|
| F-1 | `KeyError` -> `INTERNAL_ERROR` when a claim on an unsupported section (e.g. 80EEA in the new regime) had no proof: the proof-filtered run had no line for it | property test over 150 random documents (document no. 31) | lookup defaults to 0.00; vectors DV-REG-04, DV-SUP-*; the property test now also asserts no `INTERNAL_ERROR` |
| F-2 | `SET_OFF_REQUIRED` path for a SINGLE document read `$.regime_body.house_property.net` (a path that does not exist) | own review of error paths | now `$.house_property.net` (DUAL: `$.by_regime.OLD...`); vectors DV-IN-01..03 |
| F-3 | `workings` named a list "excluded by default" although reading RD-01 changes it | review of the output against the reading | now `special_rate_buckets_excluded` = the list actually used; test `test_workings_list_the_excluded_special_rate_buckets` |
| F-4 | a dead `list` branch in the output formatter and two branches never executed | statement coverage (stdlib `trace`): 901 of 904 executable lines run; the only ones not run are the `__main__` guard | branch removed; tests for DUAL+`regime`, the CLI and the schema guard added |
| F-5 | the first DUAL-vs-SINGLE property assumed both statuses match; a DUAL document is blocked when *any* regime is blocked (by design) | property test | test states the real rule |
| F-6 (M2) | **F-DED-01 / F-DED-06**: M1 `Engine` assumed `"0.1.0"` input with no `from_return_input` / `to_ici_part` adapters to frozen `ICI_0_1` / `RETURN_INPUT_V1` | Step 0 / DEV-01 audit | Added `from_return_input` and `to_ici_part` bridging both contracts (verified against real `V03/V07/V10/V13`, `I04/I10/I20` of `ICI_0_1` and `V04/V10` of `RETURN_INPUT_V1`) |
| F-7 (M2) | **F-DED-03**: `80EEB` electric vehicle loan interest unmodelled | DEV-01 M2 scope | Implemented `h_80eeb` (`L_80EEB_CAP`, `2019-04-01..2023-03-31`, EV, lender, OLD only) + 12 vectors + `Fraction` oracle |
| F-8 (M2) | **F-DED-04**: `80D` `workings.preventive_kept` ignored `BUCKET_CAP_80D_*` truncation when `premium + prev > bucket_limit` | Step 0 probe | Capped `preventive_kept` via `min(surv[index], max(ZERO, line["amount"] - subtotal))`; regression vectors DV-D80-21..22 |
| F-9 (M2) | **F-DED-05**: Missing parameter or reading in `pack.json` raised `KeyError` -> `INTERNAL_ERROR` (or `__init__` crash) | Step 0 probe | Added `_MissingParameterError` fail-closed -> `SCOPE_BLOCKED` `MISSING_PARAMETER` across all legal, reading, policy, legal_list entries |
| F-10 (M2) | M1 `make_manifest.py` `EXTRA` included external `contrib/DEV-01/*` files and lacked `--check`, breaking standalone zip self-checks | packaging audit | Cleared `EXTRA = []` and added `--check` flag |

## B. Open gaps

### B1. Integration and law (HIGH)

| Id | Gap | Fix / next step |
|---|---|---|
| G-01 | **LOW (M2 updated)**: Internal `Engine.run` retains `"0.1.0"` native dict format for backward compatibility with ASSEMBLER/integration, while Section 8 adapters (`from_return_input`, `to_ici_part`) speak frozen `RETURN_INPUT_V1` and `ICI_0_1` (`"0.1"`). Needed field on `RETURN_INPUT_V1`: structured claims for `80EEB`/`80G`/`80GG`/`80E`/`80DD`/`80DDB`/`80U`/`80GGC`/`80CCD_1` currently live inside optional `deductions.chapter_via` rather than top-level `RETURN_INPUT_V1` fields. | Add top-level structured deduction schema in a future contract revision (`RETURN_INPUT_V2`); never alter frozen `V1`. |
| G-02 | No primary text of the Act was opened. Levels: `EXCERPT` for 80D amounts and 80G(4), `OFFICIAL_SUMMARY_READ` for `80EEB`, `SECONDARY_SOURCE` for other 1961 provisions, `NEEDS_VERIFICATION` for special-rate provisos and every 2025-Act sub-section (incl. `CIT_80EEB.act_2025`). 0 of 30 golden cases hold independent CA sign-off. | CA review; upgrade `reading_level` in `pack.json` / `sources.json` as primary text is read. |
| G-03 | 2025-Act section numbers come from two secondary maps (TaxGuru, Taxmann) that agree with each other, not from the Act. | verify against the Act text; sub-sections stay NEEDS_VERIFICATION. |
| G-04 | ADR-011 defaults are mine. RD-03 and RD-04 are taxpayer-favourable: a stricter CA could allow less (worked example: Rs 1,10,000 vs Rs 70,000 for RD-03; Rs 40,000 vs Rs 35,000 for RD-04). | the warning and `alternative_total` are shown whenever the number moves; OPEN_QUESTIONS.md has both numbers; flip one `default` in `pack.json` after the CA answers. |
| G-05 | Pipeline never exercised with real SETOFF / LIABILITY output; the write-back of `chapter_via_allowed` into the ICI document is the caller's job. | S3 integration test; mapping document. |
| G-06 | Only AY 2026-27. Budget changes for the next year (new Act, renamed forms, possibly metro list and limits) need a new pack (parameters are per period) - `PERIOD_MISMATCH` stops misuse. | new `DEDVIA_FY2627` pack; reuse the engine, change `pack.json` and vectors. |

### B2. Legal rules not modelled or not checked (MED)

| Id | Gap | Effect | Fix |
|---|---|---|---|
| G-07 | HUF, non-resident, RNOR taxpayers | `NON_INDIVIDUAL_UNSUPPORTED` / `NON_RESIDENT_UNSUPPORTED` | M2 |
| G-08 | 80CCH(2), 80JJAA, 80EE, 80EEA, 80GGA, 80QQB, 80RRB and Part C sections (80-IA...); note `80EEB` moved into modelled M2 scope | `SECTION_NOT_SUPPORTED_M1` when claimed in a regime that allows them; refused with an extra line where the regime refuses | model on demand (e.g. `80EE`, `80EEA`) |
| G-09 | 80C life-insurance premium vs sum-assured test, tuition fees (two children, tuition only), which instruments qualify | INFO notes only; the amount is taken as typed (over-claim possible) | add `sum_assured`, `policy_date` fields |
| G-10 | 80G: which donee falls in which class, donee registration, per-donee aggregation of cash donations (OQ-07) | the user states the class; INFO note `DONEE_ELIGIBILITY_NOT_CHECKED` | donee master list (UI / DEV-05) |
| G-11 | 80D parents with mixed ages (OQ-06), parents' residence, premium for a non-dependant parent, CGHS contribution, HUF | one flag per bucket; "resident senior" is the user's statement | per-parent fields if a CA disagrees |
| G-12 | 80CCD(1) vs (1B) same rupee, NPS Vatsalya under (1B) (OQ-10); `salary_basic_da` is typed by the user and not tied to `salary.net` | INFO note; possible over-claim | cross-check with Form 16 data (S2 salary pack) |
| G-13 | 80E: `deduction_year_index` and "interest only" are the caller's; 80TTA / 80TTB cannot see AIS / 26AS | wrong index or interest not in income -> wrong allowance | UI asks the loan start year; AIS reconciliation (DEV-05) |
| G-14 | 80DD / 80DDB / 80U: severity %, relationship and certificate validity are stated, not checked | trust in the user | certificate upload (DEV-05 checklist) |
| G-15 | Section 288A / 288B rounding and the basic-exemption shortfall adjustment are LIABILITY's | none here | LIABILITY |

### B3. Product / user (MED, LOW)

| Id | Sev | Gap | Fix |
|---|---|---|---|
| G-16 | MED | Many explicit yes/no flags (spouse senior, certificate held, 10BA filed ...) is a lot for an ordinary taxpayer. Strictness is deliberate (no silent assumption) but the UI must ask progressively and in plain language. | UI work; the pack gives `proof_hint` and `cap_reason_text` in English only |
| G-17 | MED | `proof` defaults to `UNKNOWN`, so `supportable` is `0.00` for a user who has not ticked anything: alarming if shown raw. | UI shows "add proof status" first; never show `supportable` before proof was asked |
| G-18 | MED | Per-line `supportable` can exceed per-line `allowed` for 80C / 80CCC / 80CCD(1) (they share one cap in listing order, vector DV-CCE-05). Totals are consistent (`supportable_chapter_via <= chapter_via_allowed`). | UI leads with totals; line split is cosmetic (OQ-09) |
| G-19 | MED | The 80A(2) reduction is not allocated to lines (law silent); lines can add up to more than `chapter_via_allowed`. | UI shows `overall_limit_reduction` as its own row |
| G-20 | LOW | Messages are English; the codes are stable, texts are in `pack.json:vocab`. A CA reading `cap_reason_text` is fine, a Hinglish UI needs its own table. | UI i18n |
| G-21 | LOW | Output is 9-17 KB per document (sandbox measurement, raw JSON): fine on 4G, heavy on 2G. | a `verbosity` switch in M2; gzip at the web tier |
| G-22 | LOW | `ROUND_DOWN` can differ by Rs 0.01 per derived limit from a CA who rounds half-up (OQ-11). | parameter `PP_ROUNDING_MODE` |

### B4. Engineering / evidence (MED, LOW)

| Id | Sev | Gap | Fix |
|---|---|---|---|
| G-23 | MED | **Performance is NOT_MEASURED for the target.** Only a sandbox figure exists: 1 vCPU x86_64, Python 3.12.3, 2026-12-13, 300 in-process runs per document: mean 0.35-0.70 ms, p95 at most 0.91 ms, output 8.8-17.2 KB. That says nothing about 100,000 users, 30 concurrent sessions or the Oracle A1 VM. | measure on the VM behind Nginx + MySQL once an interface exists |
| G-24 | MED | 152 hand-derived vectors + 101 planted mutations are one author's judgement. The mutations are textual patches I chose; property tests run with default readings. | independent re-derivation of at least 20% of the vectors by the lead or a CA; add mutants the reviewer proposes |
| G-25 | LOW | No interface in this slice: no authz, tenant-isolation, rate-limit or REST tests exist (not applicable). Hardening done: strict parsing, size / depth limits, error truncation, no echo of donee strings, input never mutated, pure function. | when DEV wraps this in a service |
| G-26 | LOW | `MANIFEST.sha256` line format (`<sha256> <size> <path>`) is assumed because the ICI_0_1 template was unreadable. | one line in `make_manifest.py` |
| G-27 | LOW | `reading_level` EXCERPT for 80D / 80G(4) relies on search snippets; the full pages were not opened (URLs in `sources.json`). | open and confirm |
| G-28 | LOW | No Java port (not requested yet); `java -version` here is OpenJDK 21, so a port can be tested. | after the lead accepts the Python reference |

## C. Edge cases looked at and how they behave

* Everything at the boundary: just below / at / just above 80C, 80CCD(1), 80CCD(2), 80D (25,000 / 50,000, check-up 5,000), 80DDB, 80E (year 8 / 9), 80G (cash 2,000 / 2,000.01, 10% limit), 80GG, 80TTA, overall limit (0.01 apart): vectors DV-C80, -CCD, -D80, -DIS, -E80, -G80, -GG, -TT, -OVR.
* Zero claim, negative money, negative zero, 16-digit money, 13-digit salary: DV-C80-04, -05, hostile tests.
* Both regimes and DUAL documents; SENIOR and SUPER_SENIOR in 80D and 80TTA / 80TTB.
* All income buckets at once (DV-OVR-07) and a 15-section kitchen sink (DV-KS-01).
* Hostile: wrong types, NaN / Infinity / 1e999, duplicate keys, leading zeros, missing / extra fields, 10 MB input, 200,000-deep nesting, 50,000 unknown keys, junk written into every position of a full document (1,848 runs), 300 seeded fuzz documents: always a coded result, never `INTERNAL_ERROR`, never an exception.

| G-29 (MED) | `from_return_input` on a frozen `ICI_0_1` `DUAL` doc merges `by_regime.OLD.deductions.by_section` and `by_regime.NEW.deductions.by_section` because `DEDVIA` stores one shared `claims` map; when `by_regime.NEW` contains a section absent from `by_regime.OLD` (or vice versa), feeding it to `DEDVIA` applies the union across both regimes unless supplied per regime. | Add optional per-regime `claims` override or keep `RETURN_INPUT_V1` (single `deductions` object) as canonical upstream input. |
| G-30 (LOW) | `80EEB` does not check vehicle registration / chassis proof or prevent double-claiming interest as a business expense under s.36/37; relies on `electric_vehicle` and `lender_eligible` flags and `PROOF_MISSING` / `proof_hint`. | Surface clear declaration prompt in UI before claim confirmation. |

## D. Honest limits of this report

Real `ICI_0_1` and `RETURN_INPUT_V1` adapters are now exercised in `test_integration_contracts.py` against frozen contract examples; full pipeline execution with `SETOFF` and `LIABILITY` is tested via repo integration suites, while `0/30` golden cases remain unapproved by an independent CA. The vectors prove the code matches our documented reading of law; primary statutory text must still be verified before any filing claim.
