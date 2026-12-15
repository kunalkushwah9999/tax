# CA Review Kit Report (`CA_KIT_M1`) - DEV-10

## 1. Verdict Claimed

`DRAFT_UNAPPROVED, ready for lead review` (`0/30` golden cases and `0/12` ITR-form cases independently approved; `claims.*` all `false`).

## 2. What Was Built

- `docs/ca_review/SPEC.md` - Contract for packet generation, CSV/HTML columns, escaping rules, and fail-closed CA verification.
- `docs/ca_review/DESIGN.md` - Architecture, 12 silent-failure modes with test bindings, and non-goals.
- `docs/ca_review/DECISIONS.md` - Recorded decisions (`DEC-CA-01`..`DEC-CA-06`) covering deterministic dates, LF CSVs, formula neutralization, and CA identity checks.
- `docs/ca_review/GAPS.md` - Honest `H/M/L` gap register (`G-CA-01`..`G-CA-06`).
- `docs/ca_review/OPEN_QUESTIONS.md` - Consolidated ADR-011 open statutory questions (`DEDVIA`, `SETOFF`, `ASSEMBLER`).
- `docs/ca_review/CA_ENGAGEMENT_NOTE.md` - One-page engagement brief for founder with `[BLANK]` commercial/fee terms.
- `docs/ca_review/generate_packet.py` - Python stdlib deterministic generator driving `ASSEMBLER_FY2526` over `taxdesk/golden_cases_v0.json` (`30` cases) and `taxdesk/itr_forms/verifier.py` over `reviewer_cases_v1.json` (`12` cases), writing CSV + A4 printable HTML + priority `MEMORY_ONLY`/`NEEDS_VERIFICATION` + ADR-011 summary.
- `docs/ca_review/verify_review.py` - Fail-closed CSV verifier refusing incomplete CA identity or unknown verdicts, emitting counts report without ever mutating claim flags.
- `docs/ca_review/test_ca_review.py` - `27` stdlib unit, Fraction oracle, seeded property (`250` probes), XSS/CSV injection, and live-corpus integration tests.
- `docs/ca_review/check_mutations.py` - `28` targeted mutants planted in temporary copy (`28/28` killed).
- `docs/ca_review/make_manifest.py` & `docs/ca_review/MANIFEST.sha256` - Sorted both-ways SHA-256 manifest (`11` entries).
- `contrib/DEV-10/CA_KIT_M1_REPORT.md` & `contrib/DEV-10/CA_KIT_M1_HANDOFF.md` - Deliverable report and 1-page handoff.

## 3. Baseline & Final Numbers

- **Baseline measured (`dev-10/work`, Python `3.14.3`):**
  - `rulepacks/_contracts/ICI_0_1`: `Ran 51 tests in 0.302s` (`OK`)
  - `rulepacks/DEDVIA_FY2526`: `Ran 211 tests in 2.272s` (`OK`)
  - `ops/tests`: `Ran 3 tests in 1.090s` (`OK`)
- **Z1 Final (`docs/ca_review/`):**
  - `unittest discover`: `27` tests run, `27` passed (`0` failures, `0` errors)
  - `check_mutations.py`: `mutants planted: 28, killed: 28`
  - `make_manifest.py --check`: `manifest OK: 11 file(s)`
  - `scan_repo.py docs/ca_review`: `scan_repo: CLEAN (0 findings)`
  - Live repo generation check (`generate_packet.py --date 2026-12-15`): `golden_case_count=30`, `itr_case_count=12`, `approved_golden_cases=0`, `approved_itr_cases=0`, `total_parameters=155` (`PRIMARY_TEXT_READ=40`, `EXCERPT=4`, `SECONDARY_SOURCE=85`, `OFFICIAL_SUMMARY_READ=0`, `MEMORY_ONLY=18`, `NEEDS_VERIFICATION=8`), `priority_check_count=26`, `claims.*=false`.
  - Seeded properties (`random.Random(12345)`): `250` deterministic partition/sanitizer probes verified.

## 4. Exact Commands Run & Trimmed Outputs

```cmd
python -I -B docs\ca_review\make_manifest.py --check
manifest OK: 11 file(s)

python -I -B integration\scan_repo.py docs\ca_review
scan_repo: CLEAN (0 findings)

python -I -B -m unittest discover -s docs\ca_review -p "test*.py"
Ran 27 tests in 1.849s
OK

python -I -B docs\ca_review\check_mutations.py
mutants planted: 28, killed: 28

python -I -B docs\ca_review\generate_packet.py --out <tmp> --date 2026-12-15
{"claims": {"approved": false, "ca_reviewed": false, "filing_ready": false, "independent_ca_approved": false, "production_ready": false}, "golden_case_count": 30, "itr_case_count": 12, "priority_check_count": 26, "status": "DRAFT_UNAPPROVED", "total_parameters": 155}

python -I -B docs\ca_review\verify_review.py --golden <tmp>\ca_golden_cases.csv --itr <tmp>\ca_itr_cases.csv
0 of 30 reviewed by none; approvals are the CA's, not ours
0 of 12 reviewed by none; approvals are the CA's, not ours
```

## 5. Verification Vector / Case-Matrix Table

| Test ID / Group | What It Checks | Derivation / Reference |
|---|---|---|
| `test_01` | Live repo generation (`30` golden + `12` ITR + `155` params) & standalone fallback | `golden_cases_v0.json`, `reviewer_cases_v1.json`, `ASSEMBLER_FY2526` |
| `test_02`..`test_03` | Byte-identical SHA-256 across repeated `--date` runs; ISO date guard | Fixed `--date` (`DEC-CA-01`) |
| `test_04`..`test_05` | Exact sorted `G01..G30` / `F01..F12` CSV rows & strictly blank CA columns | `SPEC.md` CSV schema |
| `test_06`..`test_09` | XSS `<script>` HTML escaping, A4 `@page` CSS, zero external URLs, CSV formula neutralization (`=+-@`), zero CR bytes | Security & LF invariants |
| `test_10`..`test_12` | Priority `MEMORY_ONLY`/`NEEDS_VERIFICATION` summary, `ADR-011` diffs, clean `SCOPE_BLOCKED` handling | `OPEN_QUESTIONS.md` |
| `test_13`..`test_21`, `test_26` | Fail-closed verifier: complete `AGREE/DISAGREE/UNSURE` statement, missing/whitespace/placeholder `ca_name` & `ca_membership_number`, bad verdict, bad ISO date, missing/duplicate IDs, bad headers, NUL bytes, Excel BOM, formula injection in CA name | `SPEC.md` Section 3 |
| `test_22`..`test_25`, `test_27` | `Fraction` oracle over reading-level sums & `DEDVIA` rupee deltas, `250` seeded properties, Unicode escape, `[BLANK]` fee check, empty repo guard | `ADR-011`, `CA_ENGAGEMENT_NOTE.md` |

## 6. Kit Parameters & Extracted Rulepack Audit Summary

This kit itself hardcodes zero statutory rates/slabs; it extracts parameters dynamically from `rulepacks/`:
- **Kit policy parameters (`generate_packet.py` / `verify_review.py`):** CSV column order (`17` columns), allowed verdicts (`AGREE`, `DISAGREE`, `UNSURE`), reading-level enum (`6` levels per R6), priority review filter (`MEMORY_ONLY`, `NEEDS_VERIFICATION`).
- **Live extracted pipeline counts (across `HPOS`, `SALEXEMP`, `SETOFF`, `DEDVIA`, `LIABILITY`, `ASSEMBLER`):** `total=155` (`PRIMARY_TEXT_READ=40`, `EXCERPT=4`, `SECONDARY_SOURCE=85`, `OFFICIAL_SUMMARY_READ=0`, `MEMORY_ONLY=18`, `NEEDS_VERIFICATION=8`). Notice `26` parameters require priority CA statutory review first, and Act 2025 citations remain mostly `UNMAPPED` / `NEEDS_VERIFICATION`.

## 7. Gap List (`GAPS.md`)

- `G-CA-01` (**H**): `0/30` golden cases and `0/12` ITR-form cases independently reviewed.
- `G-CA-02` (**H**): `26/155` active rulepack parameters remain `MEMORY_ONLY` (`18`) or `NEEDS_VERIFICATION` (`8`), plus `2025` Act `UNMAPPED` items.
- `G-CA-03` (**M**): ITR evaluation drives sealed `taxdesk/itr_forms/verifier.py` Python baseline until `ITRFORM_SELECT_FY2526` lands.
- `G-CA-04` (**M**): Future packs outside the 3 observed schemas require normalized `rules.json` / `PACK_MANIFEST_V1` conventions.
- `G-CA-05` (**M**): Offline CA membership verification checks non-placeholder digit syntax (`>= 4` digits, non-zero), not live ICAI registry lookup.
- `G-CA-06` (**L**): Packet formatting enforces 7-bit ASCII (English audit sheets only).

## 8. Open Legal Questions for a CA (`OPEN_QUESTIONS.md`)

- `DEDVIA-RD-01`: VDA in deduction base (`Rs 1,00,000.00` vs `Rs 1,50,000.00`).
- `DEDVIA-RD-02`: `80G` vs `80GG` order (`Rs 94,000.00` vs `Rs 1,00,000.00`).
- `DEDVIA-RD-03`: `80G` `100%` vs `50%` qualifying limit order (`Rs 1,10,000.00` vs `Rs 70,000.00`).
- `DEDVIA-RD-04`: `80D(2A)` preventive cap split (`Rs 40,000.00` vs `Rs 35,000.00`).
- `DEDVIA-RD-05`: Non-employee `80CCD(1)` 20% base (`GTI` vs `DEDUCTION_BASE`).
- `SETOFF-Q1..Q5` & `ASSEMBLER-G30` / `R16`: inter-head loss absorption order (`E1 Old Rs 1,92,500 vs 2,02,500`, `E2 New Rs 1,10,000 vs 1,05,000`), `s.71B` HP loss CF under NEW regime (`Rs 2,50,000 vs 0.00`), mandatory vs optional set-off, `s.80` timely return CF condition, `G30` incomplete deductions policy.

## 9. What I Did NOT Do

- Did NOT contact a CA, negotiate fees, or fill any CA expectation (`0/30` golden, `0/12` ITR).
- Did NOT edit `taxdesk/`, `rulepacks/`, or set any `claims` boolean to `true`.
- Did NOT perform online ICAI SSP membership lookup (offline R13 rule).
- Did NOT compile or run Java `FormEligibilityCli` (`Q11-001` no JDK on host).

## 10. Section 10 Fresh-Directory Self-Check

Verified on reproducible `DEV-10_CA_KIT_M1_r1.zip` unpacked cleanly into an empty directory (`fresh/`):
- Namespace check: ONLY `docs/ca_review/**` and `contrib/DEV-10/CA_KIT_M1_{REPORT,HANDOFF}.md` (`13` entries total; zero root files, zero nested zips).
- Byte hygiene scan: zero `\r` bytes, zero non-ASCII bytes, zero drive-letter, home, temp, or mount absolute paths, zero Drive links, zero unnegated approval phrases.
- Executed inside `fresh/`:
  - `python -I -B -m unittest discover -s docs/ca_review -p "test*.py"` -> `Ran 27 tests ... OK`
  - `python -I -B docs/ca_review/check_mutations.py` -> `mutants planted: 28, killed: 28`
  - `python -I -B docs/ca_review/make_manifest.py --check` -> `manifest OK: 11 file(s)`
