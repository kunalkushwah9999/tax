# Provenance

Status: DRAFT_UNAPPROVED.

No file was copied from `taxdesk/` or from any other path of the repository in slice S1. Every file under `app/` and `contrib/DEV-06/` was written for this slice.
The sealed 5.5.0 code stays read-only and is not part of any zip.

## Planned for S2 (recorded here at copy time: original path, sha256, what changed)

Candidates in `taxdesk/startup_app`, package `com.taxplatform.startup`: Server, MysqlStore, ConcurrentMysqlStore, SqlConfig, RequestLimiter, AccountSecurity, RecordCrypto, Totp, FramedBackup, PaymentGateway.
Rules for each copy: a header comment with the original path and sha256, the changes listed in a table below, a regression test for every change.

| file | original path | original sha256 | what changed | status |
|---|---|---|---|---|
| (none yet) | | | | |

## Known 5.5.0 defects to fix in the copy

- F-1: the MySQL release-evidence gate cannot open for a newly built JAR.
- F-2: the record-key folder mode 700 problem.

Their exact descriptions could not be read in S1 (the repository at commit 21635dd was not reachable; only a stale snapshot of 2026-11-04 with an older layout was available). S2 starts by finding both in the `taxdesk` docs, writes down what it found, and fixes the root cause with a regression test each.
