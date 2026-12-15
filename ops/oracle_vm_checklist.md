# Oracle Always Free VM Provisioning & Operations Checklist

**Status: UNTESTED_ON_TARGET.**

1. **Provisioning & Idle Reclaim Mitigation (`Always Free` policy risk):**
   - Oracle Cloud Always Free compute shapes may be reclaimed by OCI if sustained CPU/memory/network utilization falls below OCI idle-reclaim thresholds (`NEEDS_VERIFICATION` against current OCI Terms). Treat Always Free strictly as pre-production / pilot infrastructure unless upgraded to Pay-As-You-Go with tested SLA.
2. **OS & Firewall Hardening:**
   - Dedicated non-root service account `taxdesk` (`nologin` shell).
   - Inbound ingress: `443/tcp` (Nginx TLS) ONLY; loopback-only binding `127.0.0.1:8790` (API/UI) and MySQL `127.0.0.1:3306`.
   - Swap & memory cgroups configured before MySQL `innodb_buffer_pool_size` tuning (`app/config/params.json`).
3. **Database Initialization & Static Verification:**
   - Apply `app/db/schema_mysql8.sql` then run `app/db/verify_schema.sql` (expect zero rows across verification checks `1..4`).
   - Grant app DB user `SELECT, INSERT, UPDATE, DELETE` on application tables EXCEPT `audit_events` (`SELECT, INSERT` only — append-only).
4. **External Off-Box Audit Anchor:**
   - Schedule `ops/audit_anchor_push.sh` to copy `tenants.audit_head` off-host over read-only/append storage so tail deletion on compromised DB is detectable via `/api/v1/audit-events/verify?anchor=<hex>`.
5. **Pre-Cutover Verification:**
   - Confirm `/health` returns `200`, external `/ready` returns `403`/`404` through Nginx (blocked externally), and localhost `/ready` returns `200 ready`.
