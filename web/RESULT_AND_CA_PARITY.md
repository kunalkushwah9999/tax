# `web/` Result V2 & CA Workbench Parity Map (WP D01 / D03 / D04)

> Per `docs/ux/DECISION_ONE_FRONTEND.md` (`D08`), **`autoca/web/`** is the primary active UI shell (`Simple` + `Pro` + CA Firm desk + PDF confirm gate + live reveal modal + privacy card + EN/HI). `web/` is retained cleanly as the frozen Slice 1 parity reference.

| WP | Scope | Status & Evidence |
|---|---|---|
| `D01` | EN/HI parity, Indian grouping, belated suppression (`H8`), budgets | Verified by `web/node_tests` (`15/15 OK`), `web/check_mutations` (`44/44 killed`), `web/tools/check_budgets.py` (`129161/250000` B). |
| `D02` | Real headless Chromium browser smoke (`360x800`) | `web/browser_tests/test_sc01_sc09.py` (draft banner, zero PII sentinels, zero external `<head>` scripts). |
| `D03` | Result V2 (explanation, assurance, form hint, 234 lines) | Live in `autoca/web/`; API fields wired via `integration/engine/` (`A05`/`A08`/`A11`). |
| `D04` | CA Workbench UI (firm desk, client CSV dry-run, assignments, checklist) | Live in `autoca/web/` Pro/Firm mode; backend RBAC & revocation verified by `test_c13_role_matrix.py`. |
