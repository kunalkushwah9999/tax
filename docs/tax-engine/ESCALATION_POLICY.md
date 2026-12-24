# CA Escalation Policy & Measurement (`docs/tax-engine/ESCALATION_POLICY.md`)

## Guiding Principle
- **Correctness first. Automation second. CA escalation only when genuinely necessary.**
- The **0.001%** escalation rate is an **aspirational target to measure and engineer toward**, NEVER a fabricated metric or an excuse to suppress a valid escalation.

## Mandatory Escalation Triggers (`CA_REVIEW_REQUIRED`)
1. **Cross-engine discrepancy (`CROSS_ENGINE_DISCREPANCY`):** Path A (C++20) and Path B (Python rulepacks) disagree by `>= Rs 0.01` on any of the 8 verified fields per regime, or Path B returns unavailable/rejected.
2. **Incomplete core facts (`CORE_INCOME_COMPLETENESS_UNKNOWN`):** Screening marks core income completeness `UNKNOWN` (never coerced to `0.00`).
3. **Statutory audit / litigation / notices:** Tax audit u/s 44AB (Form 3CA/3CB-3CD), scrutiny u/s 143(2), reassessment u/s 148/148A, search/seizure u/s 132, unrecognized notice codes, or demand `>= Rs 2,00,000` (including comma-grouped `"5,00,000.00"`).
4. **Cross-border / special disclosures:** Non-ROR residency, DTAA/FTC (Form 67), foreign assets (Schedule FA).
5. **Unresolved data mismatches:** Material AIS/26AS conflicts, unconfirmed OCR/imported figures, corrupted inputs.

## Non-Escalation Conditions (Automated Safely)
- Do **not** escalate solely because a return has multiple employers, multiple bank interest entries, many calculation steps, or dual-regime comparison when verified rules cover them and dual-engine verification passes.

## Structured Escalation Record Schema
Every escalation records:
- `code` (stable identifier)
- `rule_id` (enforcing gate/policy)
- `reason` (human-readable explanation)
- `evidence` (specific fields, conflicting values, deltas)
- `financial_impact` (rupee delta where determinable, else `UNDETERMINED` / `SEE_COMPUTATION`)
- `resolution` (exact action required to unblock)

## Honest Measurement Formula
```text
CA Escalation Rate (%) = (cases_requiring_ca_review / total_eligible_processed_cases) * 100
```
Live zero-PII counters are exposed at `GET /api/v2/verifier/metrics` with `measurement_label: "MEASURED_FROM_LIVE_REQUESTS_NOT_A_MARKETING_CLAIM"` and `ca_escalation_rate_pct: null` when denominator is `0`.
