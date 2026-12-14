# Operations contract for backup, restore and the single VM

Status: DRAFT_UNAPPROVED (slice S1, DEV-06). Written for DEV-07's backup and restore drill. Commands are shown as parameters, none was run here. RPO and RTO are TARGETS, NOT_MEASURED.

## 1. What must survive a rebuild

| item | where | notes |
|---|---|---|
| MySQL database `taxdesk` | 16 tables, `db/schema_mysql8.sql` | the only mutable state of S1 |
| encryption keys | wrapped data keys in `tenant_keys`; the master key outside the database | losing the master key makes every encrypted blob unreadable, by design |
| document files (S5 and later) | content-addressed, immutable files in one directory | S1 stores metadata only |
| configuration | one environment file, no secrets in the repo | `config/params.json` holds policy values, not secrets |
| JDBC driver jar | not in the repo | see section 6 |
| Nginx site config and certificates | outside this repo | DEV-07 owns |

## 2. Consistency and order

Documents are immutable and content-addressed, so they can be copied while the system runs. Order: copy document files first, then take the database dump, so every row in the dump points at a file that exists.
Dump with a single consistent InnoDB snapshot (`mysqldump --single-transaction`; add binary logs for point-in-time recovery if the RPO needs it). Restore order: database, then files, then keys, then start the app read-only (`/ready` reports it), then verify.

## 3. Keys

The master key is backed up separately from data, offline, in two places: a backup that contains data and the key together defeats the point of encrypting. Known 5.5.0 defect F-2 (record-key folder mode 700) must be fixed in S2: the key folder is 0700 and its files 0600, owned by the service user, and the backup job reads them through a dedicated escrow step, not through the web user.
Erasure is crypto-shredding: delete the tenant's rows and destroy its wrapped data key. Old backups then hold unreadable ciphertext for that tenant; keep the destroyed-key list so a restore re-applies it.

## 4. Targets (not measurements)

RPO at most 24 h; RTO at most 4 h to a fresh VM from nothing. A free-tier VM can be reclaimed when idle (criteria NEEDS_VERIFICATION) and a single VM is a single point of failure, so the drill must start from an empty machine.

## 5. Health, readiness, shutdown

`GET /health` is liveness: constant time, no dependencies. `GET /ready` checks database, engine pool and disk, and is reachable from localhost only (Nginx must not proxy it). Exit code 0 only after a graceful stop: SIGTERM stops accepting, drains for at most 30 s, kills the workers.
Metrics for the founder: `GET /api/v1/ops/metrics` (aggregate counters, no tenant data).

## 6. JDBC driver (third-party dependency)

The MySQL profile loads a driver jar given with `--jdbc-jar`. The jar is never committed. Licence: MySQL Connector/J is, as far as I remember, GPL v2 with the Oracle FOSS exception, and MariaDB Connector/J is LGPL: MEMORY_ONLY, the founder must read the licence text of the exact version before shipping.
Install on the VM: download the jar from the vendor, compare it with the checksum the vendor publishes, put it in a root-owned directory the service user can read but not write, pass the path with `--jdbc-jar`. Record version and checksum in the release notes.

## 7. Restore verification checklist (what DEV-07's drill runs)

1. `mysql taxdesk < db/verify_schema.sql`: checks 1 to 4 return zero rows, check 5 shows 16 and 16.
2. `GET /ready` answers ready.
3. For every tenant, `GET /api/v1/audit-events/verify?anchor=<head hash from the off-box anchor file>` answers `ok: true` (T-STO-39 to T-STO-43). A dropped tail is only visible against the anchor.
4. Row counts per table match the backup manifest.
5. A synthetic tenant can log in, create a return and compute (smoke).
6. One encrypted record per tenant decrypts (proves the key escrow).
7. Every key on the destroyed-key list is still destroyed.

## 8. Off-box anchor

A daily job writes `tenant_id, head_hash` for every tenant to storage outside the VM (a second account or bucket). Without it a database editor who also deletes the tail of a chain is undetectable.
