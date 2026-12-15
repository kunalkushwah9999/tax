# GAPS - integration/platform

1. **[H] Missing JDK on Host (`Q11-001`):** `javac` / `java` is not available in this Windows workspace, so `app/src/main/java/.../StoreTests.java` and a native Java HTTP server cannot compile/run here; `integration/platform/` runs the complete HTTP/persistence stack on Python 3 stdlib while keeping Java source contracts documented and untouched.
2. **[M] Local SQLite Store vs Production MySQL 8 (`app/db/schema_mysql8.sql`):** This runtime uses SQLite WAL for self-contained offline/local testing; production deployment requires MySQL 8 (`app/db/schema_mysql8.sql`) and field-level AES-GCM KMS wrapping (`wrapped_dek`) instead of local SQLite storage.
3. **[M] Capacity Targets Unmeasured:** `100,000` users / `30` concurrent / `p95 <= 300ms` remain unmeasured targets; load harness runs only single-host synthetic stress (`NOT_REPRESENTATIVE`).
4. **[L] Rate Limiter In-Memory:** Token-bucket counters live per-process rather than shared Redis/DB state across multiple app instances.
