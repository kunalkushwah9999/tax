# SETOFF_FY2526 - DECISIONS (taken without asking, per ADR-011; each one is reversible)

| ID | Decision | Why | Where to change |
|---|---|---|---|
| D-01 | Build on an ASSUMED ICI document shape (heads under `heads`; DUAL under `by_regime.NEW/OLD`; keys `ici_version`, `act`, `period`, `kind`, `regime`) and fail closed on anything else | SPEC.md and V08/V09/I13 were unreadable (repo unreachable) | `_read_document`, `POOL_SCHEMA`; run `contract_probe.py` first |
| D-02 | Request wrapper `{ici, cg_loss_remaining?, options?}`; capital loss arrives as `cg_loss_remaining {STCL, LTCL}` (both keys or none) | ICI 0.1.0 has no place for it (PC-03); the role says SETOFF only passes it through | `_read_request` |
| D-03 | Statuses beyond the three allowed ones: `INPUT_REJECTED` and `INTERNAL_ERROR` | The assembler needs a uniform stop signal (PC-12); never an "approved" status | SPEC section 2 |
| D-04 | Intra-head first (non-speculative loss absorbs speculative profit), then inter-head; speculative loss is never a source | s.70 before s.71; s.73 (MEMORY_ONLY, Q4) | pack.json `NON_SPEC_LOSS_AGAINST_SPEC_PROFIT`, `LOSS_TARGETS` |
| D-05 | Most-restricted loss first (`BUSINESS_LOSS`, then `HP_LOSS`) | Keeps current-year set-off at its maximum under both readings; proved by the max-flow oracle test | pack.json `loss_source_order` |
| D-06 | Default absorption order NORMAL_RATE_FIRST, special-rate buckets ordered STCG_111A, INDEXED_OPTION, NO_INDEX, 112A | A stated default is required by ADR-011; slab-first is at least as good for most taxpayers (Q1 shows when it is not) | pack.json `ABSORPTION_ORDER` |
| D-07 | New-regime house-property loss carry-forward default = allowed | s.71B read literally; ADR-011 item (Q2) | pack.json `HP_LOSS_CF_ALLOWED` |
| D-08 | Current-year set-off is mandatory and maximal | The usual reading; Q3 | `_absorb` |
| D-09 | `ORDER_DEPENDENT` fires only when the final pools really differ; `alternative_document` is built only then and reuses the primary step ids | Avoids noise; the alternative's detail is in `alternative_total.heads` | `_compute` |
| D-10 | Any brought-forward entry with amount above 0.00 gives SCOPE_BLOCKED with no numbers; amount 0.00 is ignored | Milestone-1 is current-year only; a partial number would mislead | `_read_document` |
| D-11 | Unknown fields anywhere in the document are errors, not pass-through; `taxpayer` and `set_off` entries are the only opaque areas and must be plain data | Method step (f); fail closed; a float copied into the output broke an invariant (found by fuzzing, fixed) | `_keys`, `_plain` |
| D-12 | PRODUCT_POLICY limits: 1 MiB input, depth 12, 1000 list items, node cap 100 x items, max absolute amount 999999999999.99 | Hostile-input requirement; documented, not legal | pack.json `policy_parameters` |
| D-13 | `set_off` lists are appended, never replaced; `seq` continues; running the pack on its own output changes nothing | Orchestration may call a pack twice; idempotence | `_write_part` |
| D-14 | `cg_loss_remaining` on a document that already carries pass-through entries is rejected (PASS_THROUGH_REPEATED); pass-through is appended to every regime part | Prevents double counting | `_read_request` |
| D-15 | DUAL is processed NEW then OLD with fixed order; output never depends on dict key order | Determinism; property test P-KEYORDER | `REGIMES` |
| D-16 | Method step (g) security/REST is not applicable: the slice is a library function without authz, tenant or network surface | No interface exists; ASSEMBLER owns any later interface | n/a |
| D-17 | Speed is measured in the build sandbox only and printed by the tests; no capacity wording anywhere | HARD RULE 3 | test `SPEED-measured-compute-time-sandbox-only` |
| D-18 | MANIFEST format `<sha256>  <size>  <repo-relative path>`, sorted, MANIFEST excluded; the mutation check copies the pack without the MANIFEST | Same as slice S1; the real ICI_0_1 format was unreadable | packaging script |
| D-19 | One mutant (formatting with "g") was equivalent to the original (Decimal "g" and "f" render two-decimal values identically); replaced by an exponent-format mutant ("e") | An equivalent mutant can never be killed; listing it as a survivor would be noise | check_mutations.py M38 |
| D-20 | `alternative_total` is keyed `<REGIME>:<WARNING_CODE>` so two ADR-011 items in one regime do not collide | ADR-011 names a single `workings.alternative_total` field | `_compute` |
