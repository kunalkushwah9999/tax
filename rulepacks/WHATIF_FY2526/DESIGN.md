# WHATIF_FY2526 Design

- **Mutation ops:** `SET`, `DELETE`, `ADD_MONEY`, `MOVE_MONEY` over validated non-dunder string key paths (`len <= 12`).
- **Dual execution modes:** Accepts a live Python `compute(input_doc)` callable for pipeline/assembler counterfactuals OR explicit `precomputed.{base, by_scenario}` snapshots for standalone strict JSON invocation (`run_json` / intake validation).
- **Graceful partial failures:** If `base` fails/blocks, fails closed `BASE_COMPUTATION_BLOCKED`; if an individual scenario returns `SCOPE_BLOCKED`, marks only that row blocked while finishing remaining scenarios.
