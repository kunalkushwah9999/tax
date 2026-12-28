# ADR-015: Stage B Platform Language, Database & Services Decision (PROPOSED)

- **Status:** `PROPOSED` (human item `H-10` / `H-14` pending founder decision)
- **Date:** 2026-12-27
- **Trigger baseline:** `NOT_REPRESENTATIVE` local benchmarks only (`ops/loadtest/evaluate_triggers.py` evaluates ADR-014 thresholds: `SQLITE_BUSY > 0.5%`, `lock_wait p95 > 100 ms`, sustained `p95 > 300 ms` for `5 min`).

## Options Evaluated (no capacity claims - `H4`)
| Option | Money/Tax Error Risk | Dev Speed (small team) | Running Cost (single VM) | Migration Effort | Verdict |
|---|---|---|---|---|---|
| Keep Python + SQLite (Stage A) | Low (pure stdlib `Decimal` + dual verifier) | Highest | Lowest | Zero | Active for synthetic pilot only |
| **Python API + MySQL 8.4 / PostgreSQL** | Low (`ENGINE_PROTOCOL_V1` keeps pure Python packs unchanged) | High | Low | Medium (`app/db/check_schema_parity.py` tracks diffs) | **Recommended Stage B when triggers fire** |
| Java 17 + MySQL 8 (`app/` skeleton) | Low (requires re-porting/matching Python packs) | Medium | Medium (JVM heap) | High | Deferred (`FUTURE-10`, requires founder approval) |
| Go API + Python Engine | Low-Medium (boundary marshaling) | Medium | Low | High | Rejected for now (extra language maintenance) |

## Strangler Migration Plan
1. Keep `ENGINE_PROTOCOL_V1` (`integration/engine/`) as the stable boundary; money always crosses as 2-decimal strings (never float).
2. Reconcile the Stage B DDL diffs reported by `app/db/check_schema_parity.py` (`18` SQLite tables vs `16` MySQL 8 tables).
3. Run `integration/platform/test_mariadb_innodb_concurrency.py` on real **Oracle MySQL 8.4** (`SL1-10`).
4. Never let two systems write the same table simultaneously; require verified backup + rehearsed rollback before cutover.
