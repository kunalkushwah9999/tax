# CA Review Kit Handoff (`CA_KIT_M1`) - DEV-10

Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases reviewed).

## 1. How to Run (`cmd.exe`)

1. Generate blank CA packet (pass `--date` for deterministic reproducible files):
   `python -I -B docs\ca_review\generate_packet.py --out ..\ca_packet --date YYYY-MM-DD`
2. Inspect `..\ca_packet\ca_summary.html`, `ca_golden_cases.html/.csv`, `ca_itr_cases.html/.csv`, and `CA_ENGAGEMENT_NOTE.md`.
3. Once a CA returns filled CSV files, verify strictly before tallying:
   `python -I -B docs\ca_review\verify_review.py --golden ..\ca_packet\ca_golden_cases.csv --itr ..\ca_packet\ca_itr_cases.csv`
4. Run unit + mutation + manifest gates inside `docs\ca_review`:
   `python -I -B -m unittest discover -s docs\ca_review -p "test*.py"`
   `python -I -B docs\ca_review\check_mutations.py`
   `python -I -B docs\ca_review\make_manifest.py --check`

## 2. How to Extend to Future Tax Years / Packs

- Add the new rulepack period ID to `PACK_ORDER` in `generate_packet.py` (or pass `param_catalog` / read `PACK_MANIFEST_V1` dynamically when `TY 2026-27` under IT Act 2025 packs ship).
- Once `ITRFORM_SELECT_FY2526` lands on `main`, switch `generate_packet.py` default `itr_eval_fn` away from `taxdesk/itr_forms/verifier.py` via `--repo` rulepack discovery cleanly.

## 3. Known Traps & Top Review Priorities

- **Formula Neutralization (`'`), Not Missing Quotes:** Engine text beginning with `=`/`+`/`-`/`@` is prefixed with `'` in exported CSVs, while negative numbers (`-200000.00`) stay unquoted. Keep this distinction intact so spreadsheets do not break negative HP loss math.
- **LF CSVs vs Windows Excel:** `generate_packet.py` emits `\n` CSV lines to obey zero-CR repo hygiene; `verify_review.py` decodes `utf-8-sig` so Excel-saved BOM files import cleanly.
- **Top 3 Items for Team Lead Review:**
  1. Confirm `verify_review.py` identity rules (`ca_name` + non-zero `>= 4` digit `ca_membership_number` + ISO date) never touch any `claims` flag or `golden_cases_v0.json`.
  2. Review the `26` flagged `MEMORY_ONLY` (`18`) + `NEEDS_VERIFICATION` (`8`) parameters in `ca_summary.html`.
  3. Confirm standalone tests in `test_ca_review.py` + `check_mutations.py` pass both inside `<repo>` (`30 + 12` live runs) and inside an isolated fresh zip extract (`27/27` + `28/28`).
