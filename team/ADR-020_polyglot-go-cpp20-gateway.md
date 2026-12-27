# ADR-020: Polyglot High-Performance Stack (Go Gateway + C++20 Compute + Python Reference)

- **Status:** `PROPOSED` (local engineering verified; production deployment awaits `H-1..H-6`)
- **Date:** 2026-12-28

## Decision
Use each language where it is strongest instead of rewriting tax law four times:
1. **C++20 (`autoca/cpp_engine/tax_engine`, `__int128` paise, `-O3`, zero exceptions, ASan/UBSan clean):** Primary sub-millisecond native tax calculation core for complex multi-head returns (zero float, zero GC pauses).
2. **Go 1.27 stdlib (`services/gateway_go/`):** High-concurrency HTTP gateway & bounded goroutine worker pool fanning out parallel batch requests across warm persistent C++20 `--daemon` subprocesses (token-bucket IP rate limiter, crash isolation, zero third-party deps, `-race` clean).
3. **Python stdlib + `Decimal` (`rulepacks/`, `integration/engine/`, `integration/assurance/`):** Canonical statutory rule reference, independent dual-engine verifier, Master AutoCA DAG Orchestrator, and audit-trail tooling.
4. **Java 5.5.0 (`taxdesk/`):** Preserved untouched and sealed (short prefix `d7a3622`, full SHA verified by CI).

## Why Not Rust Here?
`rustc`/`cargo` is not installed on this host, whereas `g++ 16.2.0` and `go 1.27.5` are natively available and verified. Adding an uncompiled language would violate honesty rule `H12`.

## Trade-offs & Governance
- Benchmarks are strictly labelled `NOT_REPRESENTATIVE` until run on target OCI VM hardware (`H-6`).
- All outputs remain `draft_only: true`, `ca_approved: false` (`0/30` golden & `0/12` ITR CA approvals).
