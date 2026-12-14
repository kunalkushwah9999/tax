# Capacity model on paper

Status: DRAFT_UNAPPROVED (slice S1, DEV-06). Lines marked TARGET are goals, lines marked ASSUMPTION are guesses with a stated size, lines marked MEASURED come from the authoring sandbox (1 logical CPU, x86, JDK 21) and are NOT_REPRESENTATIVE of the target VM.
Nothing here says the system handles any load: no load has been measured on the target machine (NOT_MEASURED). The numbers below are the output of `python3 -I app/tools/capacity_model.py` over `app/config/params.json`, and a test keeps the two in step (T-CAP-50).

## 1. Targets and workload

TARGET: 100,000 registered users, 30 concurrent sessions, p95 compute at or below 300 ms, on one Oracle Always Free VM (Ampere A1, 2 OCPU, 12 GiB) running Nginx with TLS, the JVM, a Python engine pool and MySQL.
ASSUMPTION, open loop (people, not a load tool): 30 sessions, 8 s think time, 0.05 s response, so 3.73 requests per second on average and 11.2 req/s at a peak factor of 3.
Mix: about 55% reads, 20% saves, 15% compute (1.7 per second at peak), 5% document metadata, 2% auth, 3% other. At a 10 ms service time compute alone uses under 2% of one core.

## 2. Two readings of "30 concurrent"

Closed loop (a load tool with zero think time: S4 and DEV-09 will do this) is the strict reading. With N callers, c servers and service time S, saturated residence is R = N x S / c (Little's law; T-CAP-01 to T-CAP-06).
At S = 10 ms, c = 2, N = 30: R = 150.0 ms, and with the tail factor 1.2 seen in the fair-gate benchmark runs (ASSUMPTION; measured p95/mean was 1.14 to 1.16, NOT_REPRESENTATIVE) p95 is 180.0 ms.
Inverting it: to hold p95 at 300 ms the service time per request, including JSON parsing, authorisation, the engine and the audit write, must stay at or below 16.7 ms (T-CAP-07 to T-CAP-10). A Python pack of about 7 ms in the sandbox fits; a pack of 70 ms would fail a zero-think-time test and still be fine for real users.

## 3. Admission control: the benchmark finding

ADR-013's runs show that 30 CPU-bound callers sharing the OS scheduler produce a tail several times the mean. A fair FIFO gate with permits equal to the cores (2) removes it: the compute gate is fair, bounded to `compute.queue_max` 16, waits at most 1000 ms, then answers 503 `OVERLOADED`.
Worst wait of a request that joins a full queue: 16 x 16.7 ms / 2 = 133 ms (T-CAP-44), under the 300 ms target by itself.
Handler threads: a fixed pool of 32 (the JDK 17 target has no virtual threads). Hash gate 1, compute gate 2, engine workers 2, DB pool 8: the pools add up to the cores they may use, never above.

## 4. Login and password hashing (the real bottleneck on 2 OCPU)

PBKDF2WithHmacSHA256 at 600,000 iterations (the OWASP cheat-sheet figure as remembered: MEMORY_ONLY, verify). ASSUMPTION 0.5 microseconds per iteration on Ampere A1 with JDK 17, so 300.0 ms per hash. MEASURED sample: 120.7 ms median of 7 in this sandbox with JDK 21 (NOT_REPRESENTATIVE).
Rules: one hash slot (`auth.hash_concurrency` 1, so one core stays free for compute), at most 8 waiters, wait cap 1500 ms, then 503 `OVERLOADED`. One slot gives 3.33 logins/s against an expected peak of 0.22 logins per second (T-CAP-47).
Credential stuffing is the real threat, because every attempt costs a hash: 5 failures per account and 20 per IP per 15 minutes (the IP is taken from the Nginx header only), Nginx `limit_req` on `/api/v1/auth/*`, uniform 401 for unknown user, wrong password and locked account (an unknown e-mail also pays a dummy hash, inside the same queue).
Sessions live 7 days (individuals) or 12 hours (firms), so honest users log in rarely. The iteration count must be calibrated on the VM to about 250 ms by a tool in S2 (GAPS G-19).

## 5. Database

ASSUMPTION per active user and season: 1.0 KiB account and membership, 76.0 KiB returns, inputs and two compute runs, 6.0 KiB document metadata (10 rows), 24.0 KiB audit (60 events), 107.0 KiB in all; indexes add 50% (factor 1.5). Money never sits in a column: amounts are inside encrypted blobs.

| scenario | size |
|---|---|
| all 100,000 users active in one season | 15.31 GiB |
| 50% active in one season | 7.65 GiB |
| 8 seasons retained, 50% active (default, OPEN_QUESTIONS Q1) | 61.23 GiB |
| 10 seasons retained, 50% active (the alternative) | 76.53 GiB |

Both retained figures fit the 100 GiB data volume at 80% fill, with little room to spare (T-CAP-46). Levers if needed: compress envelopes before encrypting (JSON compresses well; NOT_MEASURED), drop `workings` of superseded runs after a season, keep the audit chain.
InnoDB: `innodb_buffer_pool_size` 4 GiB (the hot set is the open returns of the current season, NOT_MEASURED), `max_connections` 40, utf8mb4, `innodb_flush_log_at_trx_commit` 1 (keep durability). Hot-query indexes are checked in T-DDL-05: list returns by status, client or period; clients visible to a staff member; latest runs of a return; audit by resource or actor; idempotency expiry.

## 6. Memory budget on 12 GiB

| component | GiB |
|---|---|
| OS and kernel | 1.0 |
| Nginx | 0.1 |
| JVM heap (`-Xms2g -Xmx2g`, G1, `MaxGCPauseMillis=100`, `-XX:+ExitOnOutOfMemoryError`; no heap dumps, they would hold personal data) | 2.0 |
| JVM metaspace, stacks, code cache | 0.7 |
| Python engine workers (2) | 0.2 |
| MySQL buffer pool | 4.0 |
| MySQL other (connections, redo, dictionary) | 0.8 |
| total | 8.8 GiB |

Headroom 3.2 GiB (26.7%), kept for the page cache and spikes (T-CAP-41). No allocation larger than the body cap (256 KiB) is ever made for a request, which keeps the heap's worst case small.

## 7. Pools and queues

HTTP handlers 32; compute gate 2; hash gate 1; engine workers 2; DB pool 8 (Little's law at the peak: 11.2 req/s x 20 ms x safety 4 gives 4 connections needed, T-CAP-45); `max_connections` 40 leaves room for backup, migration and an admin session. Every queue is bounded and answers 503 when full.

## 8. What Nginx serves and what the app serves

Nginx: TLS and HTTP/2, the static UI with long cache for hashed assets, gzip for JSON, JS and CSS (cheap phones and slow links get smaller payloads), `limit_req` and `limit_conn` per IP, `client_max_body_size` 2 MiB with a smaller cap on compute, 10 s header and body timeouts, `X-Request-Id` and `X-Forwarded-For`, no proxying of `/ready`, access logs without query strings or bodies.
App: authentication, authorisation, tenancy, validation, idempotency, compute, audit. Nothing security-relevant is delegated to Nginx alone.

## 9. Failure modes

- GC stall: bounded heap and bodies; alert when a pause exceeds 200 ms in the GC log.
- Single VM: one point of failure; the restore drill (OPS_CONTRACT) starts from nothing.
- Idle reclaim: Always Free instances can be reclaimed when idle; the criteria are NEEDS_VERIFICATION. Keep real health traffic, keep an off-box backup, rehearse a rebuild.
- Disk growth: audit rows and binlogs; alarm at 70% of the data volume.

## 10. Not measured

Everything on the target VM: login cost, engine service time, MySQL latency, GC behaviour, Nginx overhead, the real working set. Also not measured anywhere: localhost-HTTP transport, real packs, any run longer than a few seconds. DEV-09's tool on the VM is the first real number.
