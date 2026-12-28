# TaxDesk / AutoCA Tax Engine Architecture (`docs/tax-engine/ARCHITECTURE.md`)

Status: `DRAFT_UNAPPROVED` — **0/30** golden cases and **0/12** ITR-form cases independently CA approved; `production_ready: false`.

## Dual-Engine Independent Architecture

TaxDesk / AutoCA uses **two completely independent deterministic tax computation engines** written in different languages and data structures, cross-checked at runtime by `autoca/backend/verifier.py`:

```text
User Input (HTTP / JSON / CSV / Local PDF)
  -> Strict Edge Validation (loopback Host 421, no float/NaN/dup-key, ASCII digits, formula guard)
  -> Tax Case Classifier (autoca/backend/verifier.py:classify_tax_case)
       -> Checks income heads, complexity flags, Act (FY 2025-26 ITA 1961 vs TY 2026-27 ITA 2025)
       -> Unknown completeness routes directly to DATA_INCOMPLETE -> CA_REVIEW_REQUIRED
  -> Path A: C++20 __int128 exact-paise daemon pool (autoca/cpp_engine/tax_engine)
       -> Parameters loaded from versioned JSON (params_fy2526.json / params_ty2627.json)
  -> Path B: Independent Python Decimal modular rulepack pipeline (integration/engine/orchestrator.py)
       -> SALPERQ_FY2526 -> SALEXEMP_FY2526 + HPOS_FY2526 -> SETOFF_FY2526 -> DEDVIA_FY2526 -> LIABILITY_FY2526 -> ASSEMBLER_FY2526
       -> Executes for eligible FY 2025-26 RETURN_INPUT_V1 cases; out-of-scope cases report PATH_B_SCOPE_BLOCKED honestly
  -> Dual-Engine Comparator (_compare_dual_outputs)
       -> Checks all 8 statutory fields per regime (NEW / OLD)
       -> Any >= Rs 0.01 delta or missing field -> VERIFICATION_FAILED -> CA_REVIEW_REQUIRED
  -> Formal Case Decision State Machine (ALLOWED_TRANSITIONS)
  -> Zero-PII Escalation & Verification Telemetry (EscalationLedger -> GET /api/v2/verifier/metrics)
  -> Immutable Audit Envelope (calculation_id, input_sha256, state_history, claims)
```

## Immutable & Sealed Boundaries
- `taxdesk/` (Java `5.5.0`, git tree SHA-1 `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`, `739` verified files): sealed, unmodified.
- `rulepacks/_contracts/ICI_0_1/`: frozen contract, unmodified.
- `integration/platform/` + `web/`: active Slice 1 salaried web platform (`http://127.0.0.1:8790`).
- `autoca/`: C++20 `__int128` + Python stdlib + zero-framework ES module platform (`http://127.0.0.1:8795`).

## Core Safety Invariants
1. Zero floating-point arithmetic for money (`__int128` paise in C++20, `Decimal` in Python, `BigInt` paise in JS).
2. Zero LLM calls in computation or final decision authority.
3. Missing/unknown data (`income_completeness=UNKNOWN`) is never coerced to `0.00`.
4. `claims.independent_ca_approved`, `claims.approved`, `claims.filing_ready`, and `claims.production_ready` remain `false` regardless of mathematical verification status.
5. `POST /api/v2/compute/verified` exposes dual-engine verification; `GET /api/v2/verifier/metrics` reports measured zero-PII counts only.
6. Phase 22 high-complexity modules: `rule_registry.py` (`GET /api/v2/rules/catalog`), `dag_orchestrator.py` (15-node Kahn DAG, selective execution, tenant-scoped LRU memoization, fault isolation, `POST /api/v2/dag/execute`), `loss_ledger.py` (statutory expiry, `s.80`, anti-double-claim), and `tds_recon.py` (`O(N)` multi-source Form 16/16A/26AS/AIS deduplicating reconciler). See `COMPUTATION_GRAPH.md`, `PERFORMANCE.md`, and `SECURITY_MODEL.md`.
