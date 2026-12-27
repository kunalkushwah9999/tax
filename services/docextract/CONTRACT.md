# `services/docextract/` Contract (WP S01)

- Wraps `autoca/backend/doc_parser.py` (no duplicate PDF FlateDecode logic; OCR **off by default**, `ocr_status: "NOT_RUN"` when absent).
- Output envelope always includes `source_sha256`, `parser_name`, `parser_version`, `auto_applied_to_return: false`, `status: "PENDING_HUMAN_REVIEW"`, `fields[]`, and `review_queue[]`.
- `apply_human_review()` never promotes `FAILED_VALIDATION` rows and requires `approved_by`.
- Offline stdlib only; `MAX_INPUT_BYTES = 5 MiB`; CSV rows capped at `5000`; formula cells (`=`, `+`, `-`, `@`) flagged `FAILED_VALIDATION`.
