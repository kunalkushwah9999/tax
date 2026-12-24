# Computation Dependency Graph (`docs/tax-engine/COMPUTATION_GRAPH.md`)

Implemented in `autoca/backend/dag_orchestrator.py` (`ENGINE_VERSION = "autoca-dag-v1"`).

## 15-Node Directed Acyclic Graph (Kahn Topological Order + Cycle Detection)

```mermaid
flowchart TD
    IP["identity_period"] --> SAL["salary_head (opt)"]
    IP --> HP["house_property_head (opt)"]
    IP --> BIZ["business_presumptive_head (opt)"]
    IP --> CG["capital_gains_head (opt)"]
    IP --> OS["other_sources_head (opt)"]
    HP --> LL["loss_ledger_node (opt)"]
    BIZ --> LL
    CG --> LL
    SAL --> GTI["gti_aggregation"]
    HP --> GTI
    BIZ --> GTI
    CG --> GTI
    OS --> GTI
    LL --> GTI
    IP --> VIA["chapter_via_deductions"]
    GTI --> VIA
    GTI --> TI["taxable_income_288a"]
    VIA --> TI
    TI --> TAX["slab_and_special_tax"]
    CG --> TAX
    TAX --> RSC["rebate_surcharge_cess"]
    TI --> RSC
    IP --> TDS["tds_credit_reconcile (opt)"]
    RSC --> VER["dual_engine_verify"]
    TDS --> VER
    VER --> CLS["result_classification"]
```

## Guarantees
1. **Cycle Detection:** `topological_order()` runs Kahn's algorithm and raises `CircularDependencyError` on any cycle and `ValueError` on duplicate node IDs or unknown dependencies.
2. **Selective Execution:** Absent optional heads (`salary_head`, `house_property_head`, `business_presumptive_head`, `capital_gains_head`, `other_sources_head`, `loss_ledger_node`, `tds_credit_reconcile`) emit `SKIPPED_NOT_APPLICABLE`.
3. **Incremental Invalidation & Cross-Tenant Isolation:** `DagNodeCache` (bounded LRU, `max_entries=4096`) keys every entry by `SHA-256(tenant_scope | period | ruleset_sha256 | engine_version | node_id | slice_sha256 | upstream_hashes)`. Editing `other_sources` hits cache for `salary_head` and invalidates `gti_aggregation` onward. Tenant B never hits Tenant A's cache.
4. **Fault Isolation:** Any exception inside a node returns `ok: false, case_state: "BLOCKED", error.code: "DAG_NODE_FAILURE"` with zero raw stack trace leakage and all approval claims strictly `false`.
5. **First-Diverging-Node Localization:** `locate_first_diverging_node()` maps field-level cross-engine discrepancies to the earliest responsible topological stage.
6. **TDS Discrepancy Gate:** Unresolved `tds_reconciliation` anomalies or unmatched credits downgrade `VERIFIED_AUTOMATED` to `CA_REVIEW_REQUIRED`.
