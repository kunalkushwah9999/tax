# DESIGN - CA Review Kit (`docs/ca_review/`)

## 1. Architecture & Data Flow

`generate_packet.py` acts as a pure, read-only orchestrator over existing repository sources:
1. Reads `taxdesk/golden_cases_v0.json` (`30` golden inputs) and dynamically loads `rulepacks/ASSEMBLER_FY2526/reference_model.py` via `importlib.util` (in isolation, zero mutations).
2. Reads `taxdesk/itr_forms/reviewer_cases_v1.json` (`12` ITR-form inputs) and loads `taxdesk/itr_forms/verifier.py` via `importlib.util` to capture TaxDesk's draft form eligibility output without modifying `taxdesk/`.
3. Scans `rulepacks/{HPOS,SALEXEMP,SETOFF,DEDVIA,LIABILITY,ASSEMBLER}_FY2526` (`pack.json`, `rules.json`, `sources.json`, `OPEN_QUESTIONS.md`) to inventory every declared legal and reading parameter, its Act 1961 and Act 2025 citations, its exact reading level, and all open ADR-011 questions with both rupee figures.
4. Sorts every collection deterministically (`case_id`, `(pack_id, param_id)`), formats money strictly from `Decimal` / `str`, escapes every HTML value (`html.escape(..., quote=True)`), neutralizes spreadsheet formula prefixes in exported CSV text, and writes all CSV, HTML (A4 print stylesheet, zero external assets), JSON, and Markdown deliverables into `--out`.

`verify_review.py` reads returned CSV files using `csv.DictReader`, verifies strict structural integrity (`case_id` set equality, column order, zero duplicates), validates `ca_verdict` and mandatory CA identity fields (`ca_name`, `ca_membership_number`) fail-closed, tallies verdicts cleanly, and outputs a counts report with `claims` pinned to `false`.

## 2. Ten Ways This Unit Can Be Silently Wrong (and Catching Tests)

1. **Runtime timestamp breaking determinism:** Using `datetime.now()` inside outputs causes two runs on the same commit to differ. Caught by `test_deterministic_byte_identical_generation` (two runs produce identical SHA-256 across every output file).
2. **HTML XSS / unescaped angle brackets in inputs or notes:** Unescaped `<script>` or `&` inside case descriptions or ADR-011 text executes or breaks HTML structure. Caught by `test_html_xss_escaping_and_zero_external_assets`.
3. **Spreadsheet CSV formula injection:** A case description, warning, or comment starting with `=`, `+`, `-` (non-numeric), `@`, or `\t` triggers Excel macro execution when opened by a CA. Caught by `test_csv_formula_injection_neutralized` (distinguishing negative Decimal amounts like `-200000.00` from dangerous strings like `-2+3` or `=HYPERLINK(...)`).
4. **Verifier accepts a verdict with blank CA name or blank membership number:** Allows anonymous/fake "AGREE" rows. Caught by `test_verifier_rejects_missing_ca_name_or_membership` and `test_verifier_rejects_whitespace_and_placeholder_identity`.
5. **Verifier accidentally flips a claim flag or writes into golden JSON:** Fake approval bug (Hard Rule R1). Caught by `test_claims_remain_all_false_and_repo_files_untouched`.
6. **Non-standard or typo verdict silently ignored as unreviewed:** e.g., `"APPROVED"`, `"YES"`, `"agree "` accepted or skipped silently. Caught by `test_verifier_rejects_invalid_verdict_string`.
7. **Duplicate or missing case IDs in returned CSV:** CA deletes a row or duplicates `G01` twice -> inflated `30 of 30` count. Caught by `test_verifier_rejects_duplicate_and_missing_case_ids`.
8. **Missing MEMORY_ONLY / NEEDS_VERIFICATION parameters on summary page:** Hides unverified assumptions (`SALEXEMP`, `SETOFF`, `DEDVIA`, `HPOS`) so CA doesn't review them first. Caught by `test_summary_highlights_memory_only_and_needs_verification_params`.
9. **Missing ADR-011 alternative numbers on summary page:** Hides rupee impact of order-dependent questions. Caught by `test_summary_includes_adr011_both_numbers`.
10. **CRLF `\r\n` bytes from Python `csv.writer` default:** Breaks LF-only repository hygiene. Caught by `test_outputs_have_zero_cr_bytes_and_lf_only`.
11. **External CDN/font/script tag sneaking into A4 HTML:** Offline CA printer fails or leaks data over network. Caught by `test_html_has_no_external_urls_or_scripts_and_has_a4_print_css`.
12. **Mutated/injected CA columns pre-filled in generated blank packet:** Generator anchors the CA with non-empty verdict/comment. Caught by `test_generated_ca_columns_are_strictly_empty`.

## 3. Options & Chosen Design

- **Option A:** Wrap HTTP server (`integration/platform/server.py`) for generation. Rejected: slower, adds network socket setup overhead and non-deterministic port/log noise.
- **Option B (Chosen):** Direct `importlib.util` invocation of `ASSEMBLER_FY2526` and `taxdesk/itr_forms/verifier.py`, with clean pluggable arguments for offline/isolated unit tests and standalone synthetic execution when unzipped outside the repository.
- **CSV Termination:** Explicit `lineterminator="\n"` and UTF-8 ASCII output so Section 10 byte-level CR/non-ASCII scans pass cleanly without exception while remaining RFC 4180 compliant for Excel/LibreOffice/Python `csv`.

## 4. What We Do NOT Do

- Do not automatically mutate `taxdesk/golden_cases_v0.json`, `taxdesk/itr_forms/reviewer_cases_v1.json`, or any rulepack `pack.json`.
- Do not make online ICAI lookups or accept unverified membership strings (`N/A`, `TBD`, `0000`).
- Do not store real personal CA credentials inside the public git repository.
