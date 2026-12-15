# ICI 0.1.1 Decisions

## DEC-ICI11-01: Keep All New `0.1.1` Fields Optional for Lossless `0.1` Upgrade

- **Decision:** Require the exact `0.1` required fields in `ici_single` / `ici_dual` and make `0.1.1` additions (`filing_context`, `loss_remaining`, `flags`, `provenance`, `document_id`, `parent_document_id`) optional.
- **Why:** Guarantees 100% lossless upgrade via `upgrade_from_0_1(doc)` for all valid `ICI_0_1` documents and all 30 golden cases while closing unknown fields strictly (`additionalProperties: false`).

## DEC-ICI11-02: Fail-Closed Downgrade Guard for Legacy `0.1` Packs

- **Decision:** `downgrade_to_0_1()` strips purely contextual metadata cleanly, strips zero-valued `loss_remaining` / empty `flags`, and raises `LossyDowngradeError` (`LOSSY_DOWNGRADE`) whenever non-zero `0.1.1`-only amounts or blocking business flags (`35AD`, `74A`) exist.
- **Why:** Prevents silent understatement of losses or special-rate income if the S3 orchestrator routes a `0.1.1` document to an older `0.1` downstream consumer.

## DEC-ICI11-03: Strict `139(4)` Belated Guard Inside `filing_context` (`R16` / `PC-05`)

- **Decision:** Reject `"139(4)"` paired with non-`"BELATED"` timeliness (`TIMELINESS_SECTION_MISMATCH`) or `regime_option.OLD == "AVAILABLE"` (`BELATED_OLD_REGIME_UNAVAILABLE`).
- **Why:** Prevents upstream UI/API inputs from sneaking an invalid old-regime election through a belated return.
