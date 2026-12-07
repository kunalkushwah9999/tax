# Current application: TaxDesk 5.5.0

Run `python3 startup_app/run.py` from the extracted package root (or `python3 manage.py start`). Java 17+ and
Python 3 are required. The default app needs no ChatGPT Plus/API subscription.
Use synthetic accounts and data. What the newest releases changed, and what they leave open, is in
../STARTUP_RELEASE_V5_5_0.md (request-limit tables that cannot be filled to lock people out; the availability line in the server
log), ../STARTUP_RELEASE_V5_4_0.md (anonymous and signed-in session tables), ../STARTUP_RELEASE_V5_3_1.md (visitor address behind a
reverse proxy), V5_3 and V5_2 (the ITR form-applicability guide) and ../STARTUP_RELEASE_V5.md with ACCOUNT_SECURITY.md (MFA,
recovery codes, revocation). CAPACITY_BASELINE.md holds the measured limits of the starter profile.
Full production statutory tax/filing services remain unreleased; independent approvals are 0/30 (golden cases) and 0/12 (ITR-form
cases). Current evidence is in build; the evidence of each release is preserved under evidence/ (v5_5_0 is the latest).

---

# Earlier headline: TaxDesk 5.1.0

Run `python3 startup_app/run.py` from the extracted package root. Java 17+ and
Python 3 are required. The default app needs no ChatGPT Plus/API subscription.
Use synthetic accounts and data. See ../STARTUP_RELEASE_V5.md and ACCOUNT_SECURITY.md
for the newly implemented MFA, recovery-code and revocation workflows and limits.
Full production statutory tax/filing services remain unreleased; approvals are 0/30.
Current evidence is in build; V4 evidence is preserved under evidence/v4.

---

# Historical application: TaxDesk 4.0.0

Start with `python3 startup_app/run.py` from the extracted package root, or
`python3 run.py` from this module. Java 17+ and Python 3 are required. No ChatGPT
API key or Plus subscription is needed. Use synthetic information only.

The current release adds owner-private capital FIFO working, TDS observation
review and notice-response preparation. See TAX_WORKBENCH.md and
../STARTUP_RELEASE_V4.md for contracts, observed tests and limitations. These are
working papers; full statutory ITR/GST/capital-gains computation and live filing
remain unreleased. Independent tax approvals remain 0/30.

This module's current engineering reports are in build. V3 reports copied from
the prior delivery are preserved under evidence/v3 and retain their original
artifact/source bindings. Earlier notes below are historical.

---

# Startup module 3.0.0

Start with ../START_HERE.md and ../STARTUP_RELEASE_V3.md. New opt-in SQL/recovery
setup: CONCURRENT_STORAGE.md. Current implementation is a synthetic preparation
platform; no numerical tax approval, live charge, verified real CA or filing is
released. OWNER_HANDOFF.md distinguishes remaining code from external inputs.

Earlier module notes follow as history.

---

# TaxDesk startup module 2.0.0

See [../START_HERE.md](../START_HERE.md) for the default runnable setup and
[../STARTUP_RELEASE_V2.md](../STARTUP_RELEASE_V2.md) for the consolidated scope,
passed checks and production gates. [OPERATIONS.md](OPERATIONS.md) documents new
test billing, expert requests and feedback. [NATIVE_IMPORT.md](NATIVE_IMPORT.md)
documents optional native ITR-1 structural checks. There is no live money,
verified real CA status, numerical tax release or filing in this pilot.

Earlier module implementation notes follow as history.

---

# TaxDesk startup development/pilot application 1.3.0

This is the integrated **local development release** for the India-focused
preparation product. It contains customer accounts, persisted sample cases,
explicit confirmation, source review, preparation-team sharing, administration,
planning quotes, support and activity history. The existing Java arithmetic and
result-safety components are reused unchanged.

It is **not an approved production tax service**. Use synthetic information only.
Numerical tax release, payment collection, full ITR/filing, credential verification,
real document ingestion and public production hosting are unavailable. The optional
MySQL pilot and strict HTTPS proxy mode are implemented and tested; setup is in
[deploy/MYSQL_SETUP.md](deploy/MYSQL_SETUP.md).
See ../startup_implementation_v1.md and ../INDIA_LAUNCH_PLAN.md.

## Optional native ITR-1 intake

An owner-only native file preview validates synthetic AY 2026–27 ITR-1 return
JSON against a pinned official schema, masks private fields and can create
separately confirmed estimated income proposals. It is disabled by default and
needs an explicitly configured local worker/reference cache. No schema download
occurs during document handling. See [NATIVE_IMPORT.md](NATIVE_IMPORT.md).
This does not approve business rules, tax arithmetic, statutory form eligibility,
source authenticity or filing. Native GST remains unreleased after primary schema
endpoints returned 403; normalized GST observation checking is still available.

## New self-service and recovery workflows

Owner-only ITR scope/task preparation and normalized GST invoice-observation
reconciliation are integrated into the saved-case UI. See [SELF_SERVICE.md](SELF_SERVICE.md).
These do not determine statutory form/ITC eligibility, release tax or file returns.
Existing preparation-sharing consent does not expose these new private datasets.

Dedicated-key encrypted logical backup, offline authentication and fresh-MySQL
isolated restore are implemented. See [deploy/BACKUP_RESTORE.md](deploy/BACKUP_RESTORE.md).
The restored database refuses normal app startup; production restore promotion,
current-control reconciliation, offsite/physical recovery and key rotation remain pending.
Existing 1.1.0 SQL databases require an explicit --init-mysql migration with their
original key before 1.2.0 starts; V002 adds the recovery-state control table.

## Run the complete development application

Java 17+ and Python 3 are required. No Maven, npm, pip package, model, API key,
database or external network service is required for the packaged local version.
Keep startup_app, local_app, java_result_safety and tax_engine as siblings.
From the extracted root, optionally create the two operator roles first:

```sh
python3 startup_app/run.py --create-operator ADMIN
python3 startup_app/run.py --create-operator PREPARER
```

Each command prompts for a username, display alias and password without putting
the password into command arguments. There are **no seeded users or passwords**.
Stop the server before these setup commands: a second store writer is refused.
Operators are created locally, never through the public registration API.

Then start:

```sh
python3 startup_app/run.py
```

Open **http://127.0.0.1:8788** using that exact address. `localhost` is not an
accepted Host. Windows: use `py -3` in place of `python3`, or start.bat from the
package root. Another port is `--port 8789`; stop with Ctrl+C.

Register a CUSTOMER from the UI, or sign in with an operator created above.
PREPARER is an unverified preparation role, **not a credentialed CA identity**.
ADMIN sees aggregate operations, price configuration, support and amount-free
activity. ADMIN cannot inspect another customer's private financial case.

## Try the implemented flows

1. Create a draft and enter gross salary and separated interest. Save proposals,
   inspect exact values and confirm each separately, including intended zeros.
2. Fill sample profile/scope and eligible-deduction declarations. Profile changes
   reset checkpoints. Complete the income and deduction reviews.
3. Check the saved scenario. Both existing arithmetic implementations run, but
   only readiness and the signed blocked result are returned.
4. Compare normalized sample observations. Record a known-gross source choice,
   check complete annual coverage/classification and replacement, then create an
   estimated income proposal. Sample salary can transfer; conflicting savings
   cannot. TDS is never transferred as income or credit.
5. Declare document availability. This is a checklist, not authenticated evidence.
6. Share one draft with a specific PREPARER for 1–30 days with explicit consent.
   That account can read the draft and add snapshot-bound preparation comments.
   It cannot edit income, export the owner's data or grant CA/filing approval.
   Revocation/expiry deny later reads and old comment retries.
7. ADMIN can create an immutable future price version. After it becomes active,
   customers can generate immutable planning quotes. No charge, tax invoice,
   subscription or premium capability is created.
8. Open an in-app support request; the owner and ADMIN can update that thread.
   No external email, SMS or notification is sent.
9. Export owner-only preparation JSON, archive/restore or delete a sample case.
   The export is not ITR JSON. Old create retries cannot resurrect deleted cases.

## Persistence and bounds

The default profile below is local. The optional explicit MySQL profile stores
AES-GCM encrypted records transactionally, binds ciphertext to record identity
and revision, uses certificate/hostname-verified database TLS and has no local
fallback on SQL failure. Schema initialization uses a separate operator account.
Its single control-row lock serializes all writes and its payload limit is 16 MiB.
Some namespace operations still scan bounded collections; sessions remain local.
This is a pilot, not the final normalized/indexed/pooled Spring repository or a
large-scale deployment. See [../mysql_persistence_v1_1.md](../mysql_persistence_v1_1.md).


The development store is a single encrypted aggregate, at most 8 MiB, protected
by AES-256-GCM with a fresh nonce per replacement. The random key is a separate
file under runtime-data/keys; the encrypted records are under runtime-data/records.
Both are **runtime secrets/data and excluded from all delivery archives**.
Losing the key loses access to the data. Do not copy runtime-data into Git or share
it. This local profile is not managed KMS or a production credential vault.

A process file lock prevents concurrent writers. Transactions work on a private
copy, flush the replacement and atomically rename it on the same filesystem.
Directory syncing is platform-dependent. Actual close/reopen and process-restart
flows are tested; power-loss, storage-controller failure, multi-node concurrency,
backup restore and disaster recovery are not established. The whole aggregate is
rewritten per transaction; this deliberate local profile does not support a
large production workload. The production target remains Java/Spring + MySQL.

Passwords have unique random salts and PBKDF2-HMAC-SHA256 at 600,000 iterations.
HTTP cookies are opaque, HttpOnly, host-only and SameSite=Strict. The loopback
HTTP profile does not set Secure. Explicit `--public-origin https://YOUR_HOSTNAME`
selects exact external Host/Origin checks, Secure `__Host-` cookies and HSTS behind
a trusted TLS proxy; it does not trust X-Forwarded-* authority. In that mode, and only in that mode, the visitor's
address for the sign-in and request limits is the one literal IP address in a single `X-Real-IP` header, which the proxy
must set itself (`proxy_set_header X-Real-IP $remote_addr;`, already in `deploy/nginx.conf.example`). IPv6 visitors are
counted by their /64 prefix, an IPv4-mapped IPv6 address counts as the IPv4 address, and a missing, repeated or malformed
header falls back to the proxy's own address (one shared, stricter bucket). Without `--public-origin` the header is never
read. Sessions expire after 30 minutes and disappear
on server restart; accounts/cases persist. There is no email verification,
password recovery, MFA, SSO or production onboarding. No real identity is verified.

Configured local limits: 1,000 accounts, 50 cases per customer, sessions (500 anonymous, 1,000 signed in: see below),
2,000 sharing grants, 2,000 quotes, 2,000 support threads, 200 price versions,
50 preparation comments/case, 30 support messages/thread, 10,000 amount-free
request receipts and 5,000 amount-free operational events. Requests: 64 KiB JSON,
180 API requests/minute per session (anonymous requests grouped by client address),
30 login/register attempts per client address and 10 per username per 15 minutes; four workers
and a 64-item queue. The normalized source parser keeps its own 32 KiB/200-row
limit. These are bounds, **not capacity benchmarks**.

Session limits (5.4.0). A session lasts 30 minutes and lives in memory. At most **500 are anonymous**: a page view, a cancelled
sign-in or a pending second-factor challenge. When a new visitor arrives at that limit the anonymous session with the earliest
expiry (the oldest) is dropped; its owner gets `401 SESSION_REQUIRED` on the next write and reloads the page. At most **1,000 are
signed in**: at that limit sign-up and sign-in answer `503 SESSION_CAPACITY` before the password is hashed or an account is created,
and no signed-in session is ever dropped to make room, so a crowd of page views cannot end anybody's session or block a sign-in.
(A person who is already signed in can sign in again at the limit: their own slot is reused.) 5.3.1 had one shared limit of 1,000,
so about 0.6 page views a second from one address (the per-address limit allows 3) could fill it and turn every new visitor
away with 503 for as long as the attack lasted. What 5.4.0 does **not** change is listed in `CAPACITY_BASELINE.md` (password hashing on the request threads, the
2,048-entry request-limit table, the 1,000-account cap).

Request limits (5.5.0). The request counters are four separate tables. **Page requests** are counted per session (per client address
while there is no session): 8,192 identities, 180 a minute. **Sign-in and sign-up attempts per client address**: 16,384 identities,
30 per 15 minutes. **Sign-in attempts per user name**: 16,384 identities, 10 per 15 minutes. **Deletion-receipt checks per client
address**: 4,096 identities, 30 per 15 minutes. When a table is full, a newer identity takes the place of the one that has been
remembered longest; a newcomer is never refused for lack of room. 5.4.0 had one table of 2,048 identities that failed closed and was
shared by sign-ins, sign-ups and receipt checks: receipt checks from about 2,100 addresses, or invalid-user-name sign-ins from about 70
addresses, filled it and then refused every new sign-in for up to 15 minutes, and 2,048 new addresses in a minute did the same to page
views. **The price of evicting:** an identity that was pushed out early starts again with a full allowance. For a user name that takes at
least 547 addresses sending 30 different names each inside one 15-minute window (16,384 other names) and it buys 10 more password
guesses against that name; the speed of password hashing (about 10 sign-ins a second on the 2-vCPU test machine) bounds the total number
of guesses either way, and second-factor codes have their own persistent failure counter that this change does not touch. A limit in
front of the application (Nginx `limit_req`, not shipped because `nginx -t` cannot be run here) is still the real answer to a determined
crowd.

The availability line (5.5.0). The server writes two kinds of JSON line to its standard output, which the service manager collects
(`journalctl -u taxdesk -o cat | grep '"event":"availability'`). `availability_limits` is written once after the start-up banner and
holds the limits that later numbers are measured against. `availability` is written **at most once a minute and only when something
noteworthy happened** since the previous line: a request refused by a limit, an identity pushed out of a request table, an anonymous
session dropped, a `503 SESSION_CAPACITY`, a connection shed because all four workers were busy and the 64-place queue was full, or
any 5xx answer. A quiet minute writes nothing, and one last line is written when the server stops. The fields are `seconds` (the
time the line covers), `events` (counts since the previous line), `responses` (HTTP status to count since the previous line) and `gauges`
(the values now: anonymous and signed-in sessions held, identities in each table, workers busy, queued requests). **It holds numbers
only**: never an address, a user name, a session or a token, and it is never sent to a browser. A real example, from a server that was
started, sent 186 page requests from one address inside a minute and was stopped (the last line is the one written at the stop):

```
{"event":"availability_limits","limits":{"anonymous_sessions":500,"signed_in_sessions":1000,"general":{"identities":8192,"attempts":180,"window_seconds":60},"sign_in_address":{"identities":16384,"attempts":30,"window_seconds":900},"sign_in_account":{"identities":16384,"attempts":10,"window_seconds":900},"receipts":{"identities":4096,"attempts":30,"window_seconds":900},"workers":4,"queued_requests":64}}
{"event":"availability","seconds":7,"events":{"request_limit_general":6},"responses":{"200":180,"429":6},"gauges":{"anonymous_sessions":0,"signed_in_sessions":0,"general_identities":1,"sign_in_address_identities":0,"sign_in_account_identities":0,"receipts_identities":0,"workers_busy":0,"queued_requests":0}}
```

How to read the counters:

| Counter in `events` | What happened | Reading it |
|---|---|---|
| `request_limit_general` | a session or address made more than 180 page requests in a minute and got 429 | one noisy client is normal; many in one line means a crowd or a bot |
| `request_limit_sign_in_address` | more than 30 sign-in or sign-up attempts from one address in 15 minutes | a script, or a shared address (a campus or carrier network) |
| `request_limit_sign_in_account` | more than 10 attempts against one user name in 15 minutes | someone guessing a password, or one person who forgot theirs |
| `request_limit_receipts` | more than 30 deletion-receipt checks from one address in 15 minutes | a script |
| `limit_entries_evicted_*` | a request table was full and the identity remembered longest was forgotten (one counter per table) | more distinct clients than the table holds inside its window: 8,192 in a minute for page requests, 16,384 in 15 minutes for the sign-in tables, 4,096 for receipts. A crowd or a flood; the number says how hard |
| `anonymous_sessions_dropped` | the 500-place anonymous table was full and the oldest anonymous session was dropped | slow visitors reload the page; signed-in people are never affected |
| `session_capacity` | a sign-in or sign-up got 503 because 1,000 people are signed in | the starter profile's ceiling; see `CAPACITY_BASELINE.md` |
| `connections_shed` | a connection was reset with no answer: four workers busy and 64 requests queued | the host is overloaded; the lever is in front of the application or a bigger host |

This is an operator's early warning, not a monitoring system: it has no history, no alert and no dashboard, and a process that is
stuck writes nothing. A real deployment needs the log shipped somewhere and an alert on any 5xx, `connections_shed` or
`limit_entries_evicted_*` (see `deploy/PRODUCTION_HANDOFF.md`, where monitoring is still listed as pending).

Deleting a case removes current inputs, profile, source text, notes and grants
from the active aggregate. Operational events and amount-free idempotency receipts
remain bounded to prevent resurrection and preserve accepted outcomes. This does
not prove physical erasure of old filesystem blocks, snapshots or backups. A
reviewed production retention/deletion policy is still required. No real PAN,
Aadhaar, bank document, credentials, customer database or test account is packaged.

## Rebuild and verify

A full Java 17+ JDK with jdk.compiler, jdk.jartool and jdk.httpserver is needed to
build; a Java runtime with jdk.httpserver is sufficient to run the packaged JAR.

```sh
python3 startup_app/build.py
python3 startup_app/test_http.py
python3 startup_app/test_https.py
python3 startup_app/check_mutations.py
python3 startup_app/check_self_service_mutations.py
```

Observed on 1.3.0: 18 native policy groups; 21 actual validator groups plus 28
generated rejections; 20 native real-worker HTTP groups on local and 20 on MySQL;
four actual controlled-child-process fault groups. Six compiled native protocol
and six targeted worker defects were detected. Refreshed existing suites include
27 workspace groups/12 generated ownership checks, 27 preparation groups/60
component changes, eight archive groups, 49 local API groups, 20 SQL groups/four
writer rounds, 48 SQL API groups passed with one local-file-only skip, nine real
isolated-restore groups and 12 HTTPS proxy groups. Existing six business/six
preparation/three SQL compiled defects were rerun. No accuracy percentage follows.

JavaScript syntax and static ID references pass. Desktop landing layout and
signup navigation were inspected in the supported browser preview, which served
**static assets only**. Authenticated browser flows, mobile viewport, keyboard/
accessibility audit and a production browser environment remain unverified.
Actual Java API behavior was tested separately through local HTTP, MySQL-backed
HTTP and a TLS proxy fixture. An attempted headless browser installation returned
an invalid/truncated download; no new browser/mobile/keyboard pass is claimed.
