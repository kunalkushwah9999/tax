# REPORT - DEV-01, slice S1: DEDVIA_FY2526 (Chapter VI-A deductions), milestone M1, revision r1

Zip: `DEV-01_DEDVIA_FY2526_M1_r1.zip`. Namespace: `rulepacks/DEDVIA_FY2526/` and `contrib/DEV-01/`. Pack version 0.1.0.
Status: **DRAFT_UNAPPROVED**. Results carry `CALCULATED_UNAPPROVED` or `SCOPE_BLOCKED`. Every claim flag is `false`.
`HPOS_FY2526_M1` from the earlier chat is untouched. `taxdesk/` is untouched and not in the zip.

## 1. Read this first

The public repo copy I could fetch had no `rulepacks/` folder, so `ICI_0_1/SPEC.md`, its examples (invalid example I16),
ADR-011 / ADR-012 and `rulepacks/README.md` were **not read**. I worked from the FACTS block of the brief. Every ICI path
that is not named in the brief is **assumed** (list: `SPEC.md` section 3, marked `*`) and sits in two functions, so
reconciling it is a small edit. A wrong guess fails loudly (`SCOPE_BLOCKED`), never silently. See HANDOFF, NEEDS_FOUNDER_INPUT.

## 2. What was built

| File (in `rulepacks/DEDVIA_FY2526/`) | Purpose |
|---|---|
| `DESIGN.md` | STEP 1: problem, three options with advantages / disadvantages / fixes, chosen design, PROBLEM -> FEATURE -> TEST table |
| `SPEC.md` | contract: scope, envelope, input, computation, output, parameters, vocabulary (tables generated from `pack.json`, checked by a test) |
| `pack.json`, `sources.json` | every legal parameter per period with citations under the 1961 and the 2025 Act and a reading level; regime tables; readings RD-01..RD-05; product policy; vocabulary |
| `reference_model.py` | the reference implementation (stdlib, Decimal only, no numeric literal other than 0 and 1) |
| `scenarios_src.py` -> `scenarios.json` | 152 hand-derived vectors (expected numbers typed by hand, arithmetic in each `derivation`) |
| `test_pack.py` | vectors, hostile input, meta / integrity, seeded property tests, manifest check |
| `check_mutations.py` | 101 planted bugs; kills are proven in a temporary copy |
| `OPEN_QUESTIONS.md`, `DECISIONS.md`, `GAPS.md` | five ADR-011 questions with both numbers (4 vectors each), 20 decisions, STEP 3 gap check |
| `examples/` | 6 valid and 6 invalid inputs with their outputs |
| `make_examples.py`, `make_manifest.py`, `MANIFEST.sha256` | helpers and the manifest |

Sections covered: 80C, 80CCC, 80CCD(1), (1B), (2), 80D (self-family and parents, age categories, check-up sub-limit),
80DD, 80DDB, 80E, 80G (four classes, cash limit, qualifying limit), 80GG, 80GGC, 80TTA / 80TTB, 80U, 80CCE, 80A(2) with
special-rate income taken from the ICI buckets. New regime: only 80CCD(2) among modelled sections. Per line: `claimed`,
`allowed`, `supportable`, `cap_applied`, `cap_reason` with a step ledger, `proof_hint`, `citation_ids`, `missing_details`.

## 3. Real results (run in the build sandbox: 1 vCPU, Python 3.12.3; OpenJDK 21 present, no Java used)

| Check | Result |
|---|---|
| `python3 -I test_pack.py`, clean-room (zip unpacked into an empty folder) | **211 tests, 211 passed, 0 failed, 0 skipped** |
| of which hand-derived vectors | 152 (C80 7, CCE 6, CCD 12, REG 9, D80 18, DIS 15, E80 5, G80 18, GG 9, TT 8, OVR 7, RDG 20, SUP 4, KS 1, IN 13) |
| hostile input | junk written into each of 132 positions of a full document x 14 values = 1,848 runs, 300 seeded fuzz documents, 10 MB input, 200,000-deep nesting, 50,000 unknown keys, every money format trap: always a coded result, never `INTERNAL_ERROR` |
| property tests (seeded) | 150-document corpus + targeted corpora: never negative, totals consistent, idempotent (also via JSON text), order independent, monotone in every claim amount (> 100 perturbations), DUAL == SINGLE per regime, supportable == allowed when all proofs are present and 0 when none |
| mutation check | **101 planted, 101 killed, 0 survivors** (67 code, 32 parameter / table, 2 citation); patch-applies-once check passes |
| statement coverage of `reference_model.py` (stdlib `trace`) | 901 of 904 executable lines; the rest is the `__main__` guard |
| sandbox timing (not a target claim) | 300 in-process runs per document: mean 0.35-0.70 ms, p95 <= 0.91 ms, output 8.8-17.2 KB. **Target performance is NOT_MEASURED.** |

A bug found by my own property test and fixed before delivery: an unsupported-section claim refused by the regime and
without proof crashed the proof-filtered run (`KeyError` -> `INTERNAL_ERROR`). Details: `GAPS.md` section A.

## 4. Gaps (top; full list in GAPS.md)

1. ICI paths assumed (HIGH). 2. No primary legal text opened; 0 of 30 golden cases CA-approved (HIGH). 3. ADR-011 defaults are mine;
RD-03 / RD-04 are taxpayer-favourable (HIGH-MED). 4. Not checked in M1: life-insurance sum-assured test, tuition-fee
conditions, donee class, same-rupee rule for NPS, AIS reconciliation. 5. HUF, NRI and the unmodelled sections are blocked.

## 5. Assumptions

Resident individuals only; AY 2026-27 only; heads already netted by SETOFF; claim flags (`spouse_senior`, `any_parent_senior`,
certificates, Form 10BA ...) are true statements by the user; `salary_basic_da` is typed by the user; the 2025-Act section
numbers come from two secondary maps and sub-sections are NEEDS_VERIFICATION.

## 6. Decisions

D-01..D-20 in `DECISIONS.md` (nobody was asked). The five law-silent ones are RD-01..RD-05 in `OPEN_QUESTIONS.md`.

## 7. How to reproduce

Unzip into the repo root, then from `rulepacks/DEDVIA_FY2526/`: `python3 -I test_pack.py`, `python3 -I check_mutations.py`.
