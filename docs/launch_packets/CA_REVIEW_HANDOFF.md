# Practicing CA Independent Review Handoff (`H-1` / `CMP-17`)

> Send this packet to a licensed practicing Chartered Accountant (ICAI COP holder). **Do NOT fabricate or pre-fill approvals.**

## Scope to Review
1. **30 Golden Cases** (`taxdesk/golden_cases_v0.json`, tracker: `docs/ca_review/`).
2. **12 ITR-Form Cases** (`taxdesk/itr_forms/reviewer_cases_v1.json`).
3. **TY 2026-27 (ITA 2025) Promoter Buyback** tax note (currently safely escalated).
4. **GST SAC `998314` / 18% rate** verification for ReduceTaxPe SaaS billing (`autoca/backend/saas_billing.py`).

## Required Submission Fields Per Signed Case
- `ca_name` (real human reviewer name; placeholders/AI names rejected)
- `ca_membership_no` (6 non-zero ASCII digits)
- `udin` (18-char ICAI format: `YY` + 6-digit membership no + 10 alphanumeric chars)
- `verdict` (`PASS` | `FAIL` | `NEEDS_STATUTORY_NOTE`)
- `reviewed_output_sha256` (generated live from `POST /api/v2/ca/signoff-packet`)

## Verification Command
```bash
python3 -I -B docs/ca_review/verify_review.py --golden <signed_golden.json> --itr <signed_itr.json>
```
Only after real independent sign-offs verify cleanly should gate flags in `qa/release_gates.py` be updated.
