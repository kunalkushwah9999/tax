# Verification Model & Case-State Machine (`docs/tax-engine/VERIFICATION_MODEL.md`)

## Independent Verification Principle
Calling the same calculation engine twice does **not** constitute independent verification. TaxDesk / AutoCA cross-checks:
- **Path A:** `autoca/cpp_engine/tax_engine` (C++20 `__int128` exact-paise binary)
- **Path B:** `integration/engine/orchestrator.py` (Python `Decimal` modular rulepack pipeline)

Across 8 required statutory fields per applicable regime (`NEW`, `OLD`):
`gross_total_income`, `chapter_via_deductions`, `total_income_rounded`, `slab_tax`, `rebate_87a`, `surcharge`, `cess`, `total_tax`.

## Distinction: Mathematical Verification vs Professional Approval
| Flag | When `DUAL_ENGINE_MATCH` | Meaning |
|---|---|---|
| `mathematically_cross_checked` | `true` | Path A and Path B agreed on every required field to `Rs 0.00` delta |
| `dual_engine_matched` | `true` | Both independent engines executed and matched |
| `independent_ca_approved` | **`false`** | Still **0/30** golden & **0/12** ITR practicing CA sign-offs |
| `approved` / `ca_reviewed` | **`false`** | Professional sign-off required before flipping |
| `filing_ready` / `production_ready` | **`false`** | Official CBDT ERI schemas, legal, MySQL 8 & KMS gates still pending |

## Formal Case-State Machine (`autoca/backend/verifier.py`)
States: `INTAKE_PENDING`, `DATA_INCOMPLETE`, `DOCUMENT_VALIDATION_FAILED`, `USER_CONFIRMATION_REQUIRED`, `RULE_COVERAGE_INCOMPLETE`, `CALCULATION_READY`, `CALCULATING`, `INDEPENDENT_VERIFICATION_PENDING`, `VERIFICATION_FAILED`, `CALCULATED_UNAPPROVED`, `DRAFT_UNAPPROVED`, `CA_REVIEW_REQUIRED`, `VERIFIED_AUTOMATED`, `READY_FOR_NEXT_AUTHORIZED_STEP`, `BLOCKED`.

Critical transition invariants:
- `VERIFICATION_FAILED` **cannot** transition to `VERIFIED_AUTOMATED` or `READY_FOR_NEXT_AUTHORIZED_STEP` (only `CA_REVIEW_REQUIRED` or `BLOCKED`).
- `BLOCKED` is terminal.
- Unknown states or illegal jumps raise `ValueError`.

## Measured Dual-Engine Results (Current Session)
- **30 golden cases (`taxdesk/golden_cases_v0.json`, read-only):** `25/25` eligible cases (`G01`..`G24` 8 fields, `G30` DUAL 16 fields = `208` exact field assertions) **MATCHED**, `0` mismatches, `5` honestly `PATH_B_SCOPE_BLOCKED` (`G25`..`G29`). Expected golden values remain intentionally blank (`0/30` human CA sign-offs).
- **150-case seeded differential fuzz (`random.Random(20261224)`):** `147` matched, `0` mismatches, `3` `SURCHARGE_RANGE_NOT_IN_M1` blocked, `0` errors.
- **Fault injection (`test_03`):** Injecting a `+Rs 1.00` discrepancy into Path B immediately tripped `VERIFICATION_FAILED` + `CA_REVIEW_REQUIRED` + `CROSS_ENGINE_DISCREPANCY` (`delta: "-1.00"`).
- **Metamorphic tests (`test_04`):** Monotonic gross salary -> rounded total income, employer reordering invariance (`[E1, E2] == [E2, E1]`), deterministic `input_sha256`, and `UNKNOWN` completeness refusal.
