# `services/assist/` Contract (WP S02)

- Deterministic-first rule hints (`AST-001`, `AST-002`, `AST-003`, `AST-999`).
- Optional LLM adapter **OFF by default** (`TAXDESK_ASSIST_LLM_ENABLED=1` AND `tenant_llm_opt_in=True` required; zero network calls otherwise).
- Mandatory PII redaction (`PAN`, `Aadhaar`, `email`, `phone`, `account`) before any prompt leaves the host.
- Outputs always carry `copied_to_return_field: false` and `AI_GENERATED_UNVERIFIED` (or `DETERMINISTIC_HINT`).
- Blocks prompt-injection phrases asking to alter tax numbers, fabricate CA approvals, or read other tenants.
