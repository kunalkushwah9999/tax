# Gaps (Step 3: hostile reviewer, CA, ordinary taxpayer on a cheap phone, founder-ops)

Status: DRAFT_UNAPPROVED. Severity H, M, L. Nothing here was hidden: each row says what to do next.

## Fixed during the gap check (S1)

| id | found by | what | fix |
|---|---|---|---|
| F1 | own hostile-input test | the stand-in pack accepted `"1.00\n"` because Python `re.match` with `$` allows a trailing newline | `fullmatch`; vector-independent test T-BEN-41; rule written into API_CONVENTIONS section 2 and T-OAS-12 |
| F2 | T-DDL-06 | `sessions.role` had no CHECK constraint | added `ck_sessions_role` |
| F3 | design review of the ops role | an ops session needs a membership, but memberships only knew firm and individual workspaces | single PLATFORM tenant kind that owns no data; role list aligned in DDL and OpenAPI |
| F4 | T-OAS-11 | catalogue listed 405 with no response component | added `E405` |
| F5 | benchmark | unfair 30-way contention made p95 3 to 20 times the fair-gate value | fair FIFO admission is now a design rule (ADR-013, CAPACITY_MODEL section 3) |

## Open

| id | sev | seen by | gap | next step |
|---|---|---|---|---|
| G-01 | H | lead | the repo at commit 21635dd was unreachable (stale 2026-11-04 snapshot): ICI field names, ADR-011/012 text and the F-1/F-2 descriptions were not read; `IciDocument` and the inner envelope fields are opaque | S2 starts by reading them; tighten the schemas; contract test against the ICI examples |
| G-02 | H | hostile | the DDL ran through a static lint only, never on MySQL | founder runs schema and `verify_schema.sql` on the VM; S2 integration tests |
| G-03 | H | hostile | no official OpenAPI validator offline; only the stdlib lint of T-OAS-* | run a validator where a network exists; S3 generates requests from the spec |
| G-04 | H | founder | the benchmark is NOT_REPRESENTATIVE: 1 CPU, x86, JDK 21, synthetic pack, no MySQL or TLS | DEV-09's tool on the VM |
| G-05 | H | taxpayer | no e-mail or SMS provider: no password reset, no e-mail verification, `register` reveals existing accounts (EMAIL_TAKEN, per-IP limited) | choose a provider in M2; TOTP backup codes meanwhile |
| G-06 | M | hostile | anonymous compute is a CPU abuse vector; defences are designed (per-IP limit, 64 KiB, fair gate, queue) but unbuilt; the client IP must come only from the Nginx header | S3 abuse tests; Nginx `limit_req`; the flag turns it off |
| G-07 | M | hostile | a dropped audit tail is undetectable without the off-box anchor; the job does not exist | DEV-07 job; S2 `verify-audit-chain` command |
| G-08 | M | hostile | the master key lives on the same VM; F-2 (folder mode) is unfixed; no KMS or HSM | S2 fix; evaluate a cloud key vault (cost NEEDS_VERIFICATION); offline key backup |
| G-09 | M | founder | per-request session, membership and assignment lookups on 2 cores | S2 measures; a few-second cache only if numbers demand it (deactivation must stay near-immediate) |
| G-10 | M | hostile | the escalation rules (last owner, admin limits) are text in permissions.json, not code | S2 code, S3 one attack per constraint |
| G-11 | M | founder | no consented support access: the founder cannot help with a customer's return without seeing too much or too little | M2 tenant-granted, time-boxed, audited support grant |
| G-12 | M | CA | document bytes are not in API v1 M1 (metadata only); no upload size policy, malware scan or storage design | S5 |
| G-13 | M | taxpayer on a cheap phone | a stored run with workings can be tens of KiB; gzip is planned, `include_workings` exists, no conditional GET for results | measure real sizes in S4; add a summary view |
| G-14 | M | taxpayer | problem `title` is English only | the UI localises from `code` (Hindi and others); no server change |
| G-15 | L | CA | all dates are UTC; due dates and the belated-return deadline are IST concepts | date logic stays in packs and parameters, never in the platform |
| G-16 | M | founder | the free VM can be reclaimed (criteria NEEDS_VERIFICATION) and is a single point of failure; no restore was rehearsed | DEV-07 drill; keep an off-box image and backup |
| G-17 | M | hostile | Java was compiled at source level 17 on JDK 21; an API from 18 to 21 could slip in unnoticed | compile with a real JDK 17 or `--release 17` on the VM; the known 18 to 21 APIs were avoided on purpose |
| G-18 | H | hostile | the strict JSON parser, HTTP hardening and slow-body defence do not exist yet; hand-rolled code is bug surface | S2 build, S3 abuse and fuzz suite |
| G-19 | M | hostile | 600,000 PBKDF2 iterations is the OWASP figure recalled from memory; cost on Ampere unmeasured | S2 calibration tool; verify the figure |
| G-20 | M | hostile | audit rows serialise per tenant on a counter row; a bulk import could contend | batch audit writes per request (S2), measure in S4 |
| G-21 | M | lawyer | privacy-law items beyond erasure (notice text, grievance contact, breach notice, children, data region) are not designed; consent purposes are ASSUMED | OPEN_QUESTIONS Q5 |
| G-22 | M | hostile | replayed idempotent responses hold personal data and are capped at 64 KiB: the encryption and the `Location` fallback are design only | S2 |
| G-23 | M | founder | no per-tenant quota: one firm importing 2,000 clients and computing could slow others for seconds | per-tenant concurrency caps in S2, measured in S4 |
| G-24 | M | CA | the CA workbench is thin: no checklists, reminders, reconciliation, notes or multi-year client view; document statuses are ASSUMED_API | S5 with DEV-05's model |
| G-25 | M | hostile | audit DENY events can flood the table; the per-actor rate cap is designed, not built | S2 |
| G-26 | L | reviewer | `Money` is defined but no typed money field exists in S1 (amounts are inside ICI and the packs); a future price or fee field must use it | S6 |
| G-27 | L | founder | Python version on the VM is not verified (3.12 here); `-I` semantics are the same, stdlib only | check on the VM |
| G-28 | L | reviewer | the mutation check covers the design files and the Java store, not the future server | S2 and S3 get their own |
| G-29 | M | CA | `display_name` uses an accent-insensitive collation; search is forgiving, so no unique constraint may rely on names | already respected (no unique on names, T-DDL-12) |
| G-30 | L | reviewer | no total count in lists: a UI cannot say "page 2 of 9" | accepted trade-off |
