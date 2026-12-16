# SPEC - CA Review Kit (`docs/ca_review/`)

Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases reviewed by an independent CA).

## 1. Purpose

Prepare a clean, deterministic, offline CA review packet from the real TaxDesk rulepack pipeline (`ASSEMBLER_FY2526` for the 30 golden cases in `taxdesk/golden_cases_v0.json`, and `taxdesk/itr_forms/verifier.py` over `taxdesk/itr_forms/reviewer_cases_v1.json` for the 12 ITR-form cases), plus a fail-closed verifier (`verify_review.py`) that checks a filled CSV returned by a Chartered Accountant and reports review counts without ever faking or mutating approval flags.

## 2. Generator Interface (`generate_packet.py`)

Inputs (read-only):
- `--repo PATH`: repository root containing `taxdesk/`, `rulepacks/`, and optionally `integration/` (defaults to detected repo root or standalone injected fixtures via API).
- `--out PATH`: directory where deterministic review artifacts are written (never mutates `taxdesk/` or any rulepack file).
- `--date YYYY-MM-DD`: explicit review packet generation date string (or `"UNSET"` if omitted; wall-clock time is never read so repeated runs produce byte-identical outputs).

Outputs generated in `--out`:
1. `ca_golden_cases.csv` and `ca_golden_cases.html` (30 rows `G01..G30`, sorted ascending by `case_id`).
2. `ca_itr_cases.csv` and `ca_itr_cases.html` (12 rows `F01..F12`, sorted ascending by `case_id`).
3. `ca_summary.json` and `ca_summary.html` (reading-level counts, highlighted table of `MEMORY_ONLY` and `NEEDS_VERIFICATION` parameters for priority CA review, and open `ADR-011` questions with both rupee numbers).
4. `CA_ENGAGEMENT_NOTE.md` (founder brief for independent CA engagement).

### CSV Schema (`ca_golden_cases.csv` and `ca_itr_cases.csv`)

Columns in exact order:
`case_id`, `plain_description`, `inputs_summary`, `engine_status`, `our_new_regime_tax`, `our_old_regime_tax`, `workings_steps`, `order_dependent`, `alternative_total`, `scope_blocked_reasons`, `parameters_used`, `ca_verdict`, `ca_number`, `ca_name`, `ca_membership_number`, `ca_date`, `ca_comment`

Rules:
- Generated packet rows ALWAYS leave `ca_verdict`, `ca_number`, `ca_name`, `ca_membership_number`, `ca_date`, and `ca_comment` empty (`""`).
- Money values in engine fields remain 2-decimal strings (`"0.00"`) or explicit `"SCOPE_BLOCKED"` / `"N/A"`.
- Untrusted/engine-derived strings exported to CSV neutralize leading spreadsheet formula triggers (`=`, `+`, `-` except negative numeric money strings matching `^-[0-9]+(\.[0-9]+)?$`, `@`, `\t`, `\r`) with a leading single quote `'`.
- All HTML documents use strict `html.escape(..., quote=True)`, zero external `<script>`, `<link>`, fonts, images, or URLs, and include A4 `@page` print CSS rules.

## 3. Verifier Interface (`verify_review.py`)

Inputs:
- `--golden CSV`: path to filled `ca_golden_cases.csv` (30 cases `G01..G30`).
- `--itr CSV` (optional): path to filled `ca_itr_cases.csv` (12 cases `F01..F12`).
- `--out-json PATH` (optional): write structured counts JSON to a specified file (never writes into `taxdesk/` or `pack.json`).

Validation rules (fail-closed):
- Rejects missing files, missing/reordered/extra CSV headers, missing `case_id`, duplicate `case_id`, or `case_id` set mismatch (`G01..G30` / `F01..F12`).
- Rejects NUL bytes, non-UTF-8 encoding, or invalid ISO date strings (`YYYY-MM-DD`) in `ca_date`.
- Allowed `ca_verdict` values (trimmed): `""` (unreviewed), `"AGREE"`, `"DISAGREE"`, `"UNSURE"`. Any other value (e.g. `"APPROVED"`, `"OK"`, `"YES"`) is rejected with `INVALID_VERDICT`.
- If `ca_verdict` is non-empty (`AGREE`, `DISAGREE`, `UNSURE`):
  - `ca_name` MUST be non-empty after stripping whitespace (reject placeholders like `"NA"`, `"N/A"`, `"-"`, `"TBD"`).
  - `ca_membership_number` MUST be non-empty after stripping whitespace (and pass format check: alphanumeric/digits length >= 4, not a placeholder).
  - Failure returns non-zero exit code with explicit finding codes (`MISSING_CA_NAME`, `MISSING_CA_MEMBERSHIP`, `INVALID_CA_MEMBERSHIP`, etc.).
- NEVER modifies `approved_case_count`, `pack.json`, `claims`, or any rulepack flag. Report always carries `claims` all `false`.
- Prints summary line: `"<N> of 30 reviewed by <names>; approvals are the CA's, not ours"` (and when `--itr` is supplied: `"<M> of 12 ITR cases reviewed by <names>; approvals are the CA's, not ours"`).

## 4. Non-Scope

- Does not authenticate ICAI membership numbers online (offline syntax/non-placeholder validation only).
- Does not overwrite `taxdesk/golden_cases_v0.json`, `taxdesk/itr_forms/reviewer_cases_v1.json`, or any `pack.json` claims flag.
- Does not claim legal correctness or CA approval.
