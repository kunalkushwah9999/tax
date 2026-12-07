# TaxDesk capacity baseline (starter profile, 5.5.0)

Synthetic data only. This is a **baseline of the starter profile on one small machine**. It is not a capacity claim for the
production stack and it is **not a 100,000-user claim**: the `measured_100000_user_capacity` gate stays `false`, and every
probe report carries `capacity_for_100000_users: false`. What it does give you is measured per-operation costs, the hard
ceilings of this build, three real weaknesses that the measurement found (the shared proxy address, fixed in 5.3.1; the shared
session table, fixed in 5.4.0; the request-limit tables that could be filled to lock people out, fixed in 5.5.0) and the
arithmetic to size a host.

Finding F34 asked for a workload model and measured p95/p99. The model and the measurements for the starter profile are
below. The same measurement on the MySQL profile, behind real Nginx with TLS, on the real host, with a declared load, is still
to be done and needs infrastructure that does not exist here.

## What was measured, and how

| | |
|---|---|
| Build | 5.5.0, the shipped JAR (SHA-256 `37ce6c3f4effe80876635795fdd81531596489dfb866de54ebb936f170c18c31`), measured on 22 November 2026. The previous 5.4.0 JAR (`e55481b2…`) was run too: through the four new request-limit scenarios (what they gave before the fix) and back to back with 5.5.0 on the same machine. The 18 November report of 5.4.0 and the earlier ones of 5.3.1 and 5.3.0 are in `evidence/v5_4_0/capacity/` and `evidence/v5_3_1/capacity/` |
| Machine | 2 vCPU Intel Xeon 2.10 GHz, 8 GB RAM, Linux 6.18, JDK 21, a shared virtual machine |
| Load generator | `startup_app/tools/load_probe.py` (Python standard library), on the **same machine**, so it takes CPU from the server (0.3 to 0.8 of a core) |
| Network | loopback, no TLS, no Nginx, no latency |
| Storage | the starter profile: one encrypted local file, no MySQL |
| JVM | default heap (a quarter of RAM), unless the row says `-Xmx256m` (what the cloud service unit uses) |
| Users | simulated browsers, each with its own address and session; paced so that slow answers do not slow the offered load (latency is measured from the moment a request was due, which avoids hiding queueing) |
| Data | synthetic accounts and cases created by the probe in a throw-away directory, deleted afterwards |

The probe talks only to a server it starts itself on loopback; it has no option to target another host. Two connection
patterns are measured: **connection per request**, which is what the shipped Nginx configuration does (there is no upstream
pool), and **keep-alive**, which is a browser talking directly or a proxy with an upstream pool. A reused connection that the
server closed while idle is retried once on a fresh connection, as browsers do, and those retries are counted, never hidden.

Treat every number as an order of magnitude. This is a shared virtual machine and it varies from run to run and from day to
day. **On 22 November it was about 15 to 25 % faster than on 18 November on paths that 5.5.0 does not touch** (sign-up cost 181 ms
of CPU against 220 ms; sign-in 168 to 170 ms against 190 to 230 ms; static files with a connection per request and one client
1,469 against 1,155 requests/s), so do not compare this table with the 5.4.0 table for speed. The comparison that means something is
the paired one. Run back to back on 22 November, three rounds in each order (the 5.4.0 and the 5.5.0 JAR alternating on the same
machine, the same probe functions: 60 sign-ups, sign-ins one and four at a time, static files with 16 clients), the medians over
six runs each were: sign-in one at a time 176.3 against 178.5 ms of CPU (+1.3 %), four at a time 170.5 against 171.0 ms (+0.3 %) and
11.4 sign-ins per second for both; static files with 16 clients 3,099 against 3,029 requests/s with keep-alive (-2.3 %) and 2,324
against 2,315 with a connection per request (-0.4 %); **sign-up 193.7 against 198.4 ms of CPU (+2.5 %)**. The sign-up figure was
higher for 5.5.0 in 5 of the 6 pairs (by 6 ms on average). I found no cause in the code (what 5.5.0 adds to that path is a few table
look-ups under a lock and one counter increment, microseconds) and cannot tell a small real cost from noise, because single runs of
the same JAR spread from 183 to 211 ms; 5 ms is 3 % of the 170 ms that the password hash costs. The reports are in
`evidence/v5_5_0/capacity/`. The clearest example of day-to-day movement is the store-growth step at 600 cases: the median save was
173 to 852 ms in eight runs on 14 and 15 November, 1,156 ms on 18 November and 308 ms on 22 November (750 ms with `-Xmx256m`).
Part of the spread is the machine; part is the load itself: at 600 cases eight saves per second ask for more than one core can
give (8 x 0.15 s), so a queue builds during the step and the median depends on how long it grew. CPU per save (104 to 149 ms
across those runs, 125 ms on 22 November) is the steadier figure. The request-limit change costs nothing visible: page views
averaged 1.7 ms (first 100) and 0.9 ms (last 100) while 1,100 of them arrived in a row, and 9,000 page requests from 9,000
addresses were answered in 3.4 s (an admission is a map look-up plus removing the expired prefix; not micro-measured). The server
has one more thread than before (27 against 26): the timer of the availability line.

## Results (5.5.0, starter profile, 2 vCPU, 22 November)

A **save** below is one case read plus one write of the 17 form declarations (two requests).

| Operation | Load | Result |
|---|---|---|
| Static page and script | connection per request, 1 / 4 / 16 clients | 1,469 / 1,949 / 2,214 requests/s; median 0.6 / 1.6 / 5.7 ms; 99th percentile 2.4 / 6.4 / 21 ms |
| | connection per request, 64 clients | 2,292 requests/s; **9.6 % of requests reset** (1,764 of 18,374; 3.0 % on 5.4.0 on 18 November, 7.5 % on 5.3.1 on 15 November: the share moves from run to run); median 20 ms; the slowest request took 1.1 s |
| | keep-alive, 1 / 4 / 16 / 64 clients | 1,538 / 3,099 / 3,343 / 3,621 requests/s, no failures; at 64 clients median 15 ms, 99th percentile 55 ms |
| Public form guide (stateless POST) | 25 / 100 / 250 users at 2 requests/s each | 50 / 200 / 499 requests/s offered and served, no failures; median 0.9 to 1.4 ms; 99th percentile 1.7 to 5.1 ms; 0.37 to 1.5 ms of CPU each. With 250 keep-alive users the client had to reconnect 746 times because the server drops idle connections beyond 200; every retry was answered and counted |
| Sign-up | 120 accounts, 2 at a time | median 182 ms, 95th percentile 235 ms; **181 ms of CPU each** (PBKDF2, 600,000 iterations) |
| Sign-in | 1 / 2 / 4 at a time | 5.9 / 11.0 / 11.4 per second; median 160 / 168 / 332 ms; **168 to 170 ms of CPU each**; 1.9 of 2 cores busy from 2 at a time |
| Save | 8 users, 1 per second, 8 cases stored | median 21 ms, 95th percentile 40 ms, 23 ms of CPU |
| | 8 users, 120 cases stored | median 46 ms, 95th percentile 81 ms, 41 ms of CPU |
| | 32 users, 1 per second each, 120 cases | **saturated**: 20.4 saves/s completed of 32 offered; median 2.5 s, 95th percentile 4.6 s; one core, always |
| | 120 users, 1 per second each, 120 cases | **overloaded**: 796 of 960 saves failed with a connection reset; the 164 that finished took 2.2 s (median) |
| Cost of one save as the store grows | 8 users, 1 per second | 40 cases (120 KB file): 22 ms median, 23 ms CPU. 200 cases (406 KB): 67 ms, 57 ms CPU. 600 cases (1.08 MB): 308 ms median, 619 ms at the 95th percentile, 125 ms CPU (see the note above on the spread at 600 cases) |
| Same, with `-Xmx256m` | 600 cases | median **750 ms**, 95th percentile 1.5 s, 148 ms CPU (200 cases: 72 ms median, 62 ms CPU; 40 cases: 26 ms, 26 ms CPU; the heap is spent copying the store on every read) |
| Memory | | 110 MB resident idle, 27 threads; about 505 MB after 120 accounts and the save load (default heap) |

## Hard ceilings of this build

Measured with a fresh server per test. Rows 1 to 4 and 7 are limits written into the code, row 5 is the design of the server's
thread pool, row 6 is the cost of the password hash, row 8 is the JDK server's own limit and row 9 is the design of the local store.

| Ceiling | Measured behaviour | Why it matters |
|---|---|---|
| 1. Sign-in and sign-up: **30 per client address per 15 minutes** (and 10 per username) | the 31st attempt from one address is refused with 429 | Mobile carriers, campuses and offices often put many people behind one IPv4 address, so a busy shared address can lock out honest users. IPv6 visitors are counted by /64. |
| 2. **500 anonymous sessions**, 30 minutes each, the oldest dropped first (page views, cancelled sign-ins and pending second-factor challenges are anonymous) | a crowd of 1,100 page views from 10 addresses: **all 1,100 answered**, exactly the newest 500 sessions kept (page views 600 to 1,099), the oldest 600 got 401 `SESSION_REQUIRED` on their next action (the page says "Refresh this page to open a session"); the person who had signed in before the crowd was untouched; page views took 1.7 ms (first 100) and 0.9 ms (last 100) on average | A flood of page views can no longer lock anybody out or end a signed-in session. It makes the slowest anonymous visitors reload: one address may make 180 page views a minute, which turns 500 slots over in under three minutes, and the oldest session by creation, not by last use, goes first. A reload gets a new session at once. |
| 3. **1,000 signed-in sessions**, 30 minutes each; nobody is dropped | 1,000 sign-ups from 40 addresses took 92 s (median 354 ms, 95th percentile 435 ms, 179 ms of CPU each, 263 MB resident) and all were admitted. The 1,001st sign-up and an existing account signing in were refused with **503 `SESSION_CAPACITY` before the password was hashed**, no account was created, and a new anonymous page view still got a session (200). After one person signed out, the existing account could sign in again | Only 1,000 people can be signed in at the same time. Sustained sign-ins above 1,000 per 30 minutes (0.55 per second) fill it unless people sign out, which is far below the 10 per second the CPU can hash. Sign-ups from 34 addresses (30 each per 15 minutes) fill it in 15 minutes; one address needs about 8.3 hours. Two sign-ups racing for the last slot: exactly one is admitted, the other can get 503 after its account was created (the Java suite proves the first part; the second is a known residual). |
| 4. **Four request-limit tables that evict the identity remembered longest when full** (page requests: 8,192 identities for one minute; sign-in and sign-up per client address: 16,384 for 15 minutes; sign-in per user name: 16,384 for 15 minutes; deletion-receipt checks per client address: 4,096 for 15 minutes) | 2,300 and 9,000 distinct addresses, one page request each (1.3 s and 3.4 s): **all answered**, a new visitor served at once. 75 addresses sending 30 sign-in attempts each with different invalid user names (2,250 attempts): all answered (400), and a registered person then signed in from a new address (200). 2,700 receipt checks from 2,700 addresses: all answered (404), and the same sign-in then got 200. The allowances per identity still hold: the 181st page request in a minute from one address, the 31st sign-in attempt from one address and the 11th against one user name in 15 minutes are refused with 429 `REQUEST_LIMIT` | A newcomer is never refused for lack of room, so a crowd of addresses can no longer lock out new visitors or new sign-ins (5.4.0 did: see the 5.5.0 section below). The price is that an identity pushed out early starts again with a full allowance; for the user-name table that is about 0.02 extra password guesses per address per 15 minutes, bounded by the speed of hashing. More than about 136 new page-request identities a second (8,192 a minute) start evicting live ones; the availability line counts every eviction. A visit that only browses uses two page-request identities (its address before it has a session, then its session; derived from the code, not measured with real browsers). Static files do not use the tables; `/api/health` does. |
| 5. **4 workers and a queue of 64** (68 requests in flight) | 250 simultaneous clients: **45 to 46 % of requests were reset** (8,546 of 19,097 with a connection per request; 9,196 of 20,098 with keep-alive; 41 to 50 % on 18 November); about 1,350 to 1,560 requests/s still got an answer | Overload is shed by closing the connection, not with an HTTP 503. Behind Nginx a visitor sees 502. Since 5.5.0 every shed connection is counted (`connections_shed` in the availability line). |
| 6. **Password hashing runs on the request threads** | about 11 sign-ins per second use both cores of this machine; 4 at once keep every worker busy for about 0.33 s | A sign-in burst delays every other request, including static pages, for about 0.4 s per round. This is the cost of PBKDF2 at 600,000 iterations and does not depend on the storage profile. |
| 7. **1,000 accounts** in the local store (409 `LOCAL_ACCOUNT_LIMIT`), 50 cases per customer, 180 API requests per minute per session (per client address while there is no session) | after 1,000 accounts existed, a new sign-up got 409 as soon as a session slot was free | The account limit is permanent while the accounts exist, the session limits are not. |
| 8. The JDK server keeps at most **200 idle keep-alive connections** | with 250 idle connections held, the server closed 50 of them and every other request on a reused connection failed (200, then a reset) | Not a problem with the shipped Nginx configuration (it holds no idle upstream connections). If you add `keepalive` to an Nginx `upstream`, keep the total below 200. |
| 9. Local store: **everything in one encrypted file**, rewritten and fully copied on each operation, at most 8 MiB | the cost of a save grows by about 0.1 ms per KB of file (table above); the encrypted file was 120 KB with 40 cases, 406 KB with 200 and 1.08 MB with 600 (about 1.7 KB per added case) | This is a development store (`VaultStore` says so). At 8 MiB a save would cost roughly 1 s of CPU (extrapolated, not measured). Use the MySQL profile for anything beyond a demonstration. |

Sessions live in the process: a restart ends every session, and a second node needs sticky routing or a shared session store.

## A weakness the measurement found, fixed in 5.5.0

The 5.4.0 version of this document listed the request-limit tables (row 4) as an open item: they refused newcomers once 2,048
identities were remembered, and evicting the oldest identity instead looked like a way to let an attacker flush the counters that
stop password guessing. Looking at the code again showed that the open item was worse than that description:

- **The sign-in table was one map of 2,048 entries for three kinds of counter**: one per client address, one per user name, and
  one per address for deletion-receipt checks. About 70 addresses sending 30 sign-in attempts each with different invalid user
  names (nothing is hashed, so this is cheap), or receipt checks from about 2,100 addresses, filled it. From then on **every new
  sign-in and sign-up from an address the table did not know got 429 for up to 15 minutes**. People who were already signed in kept
  working, nobody new could start, and nothing on the server said so.
- **The page-request table did the same to page views for up to a minute** once 2,048 distinct identities had been seen (a visit
  that browses uses two of them).

5.5.0 keeps four tables (page requests 8,192 identities; sign-in per address 16,384; sign-in per user name 16,384; receipt
checks 4,096). When one is full it **evicts the identity it has remembered longest and admits the newcomer**; the allowances per
identity are unchanged. The server also writes an availability line (numbers only) when anything was refused, evicted, dropped or
shed, so that the pressure is visible (`README.md`, section "The availability line"). Measured with the same probe on each JAR on 22
November, a fresh server per scenario, source addresses standing in for visitors:

| Scenario | 5.4.0 (`e55481b2…`) | 5.5.0 (`37ce6c3f…`) |
|---|---|---|
| 2,300 distinct addresses, one page request each (0.9 s on 5.4.0, 0.8 s on 5.5.0) | 2,047 answered, **253 refused (429)**; a new visitor straight afterwards got **429** and was served again after 60 s | all 2,300 answered; a new visitor served at once |
| 9,000 distinct addresses, one page request each (3.3 s on 5.4.0, 3.4 s on 5.5.0) | 2,047 answered, **6,953 refused (429)**; a new visitor straight afterwards got **429** and was served again after 57 s | all 9,000 answered; a new visitor served at once |
| 75 addresses send 30 sign-in attempts each with different invalid user names (2,250 attempts, 1.3 s), then a registered person signs in from a new address | 273 attempts refused once the table was full, and the **registered person's sign-in got 429** | all 2,250 attempts answered (400, not hashed); the sign-in got **200** |
| 2,700 deletion-receipt checks from 2,700 addresses (900 a minute, so the page-request table never fills), then the same sign-in | 900 and 900 answered, then 246 answered and **654 refused**; the sign-in got **429** | all 2,700 answered (404); the sign-in got **200** |

Tests: 22 Java unit groups (`RequestLimitTests`: the limiter's allowance, window end, evict-oldest, expired-first, capacity
invariant, validation and concurrency; the availability line's quiet interval, content, limits line, timer, final line and a failing
sink; the shed policy; the server's wiring: the shipped sizes, a flood larger than the page table, the allowances, receipt checks in
their own table, no personal data in the line), 67 compiled defects each caught by a behaviour assertion (19 in the limiter, 15 in the
availability line, 33 in how the server uses them; `check_request_limit_mutations.py`), and 8 real-HTTP groups with the shipped sizes
on a real server process (`test_request_limits.py`; it passed in three consecutive runs on the final JAR). The same 8 groups run
against the 5.4.0 JAR fail, all 8: group 1 (more addresses than the old page table held) because of the weakness itself, group 6
because 5.4.0 writes no limits line, and the other six because the flood in group 1 had left the 5.4.0 table refusing everybody,
so even their first page view got 429. They share one server, which is why the four fresh-server scenarios above, not this
cascade, are the independent proof of each weakness (record in `evidence/v5_5_0/`).

**What the fix costs, stated plainly.** An identity pushed out of a table early starts again with a full allowance. For the
page-request table that is harmless (the window is one minute). For the **user-name table**: an attacker who sends 16,384 *other*
sign-in attempts with different names inside one 15-minute window, from at least 547 addresses (30 attempts each), gets 10 more
password guesses against one account. Those attempts are cheap (invalid names are not hashed), so what it costs the attacker is
addresses, not CPU. Per 15 minutes a crowd of N addresses buys about 0.02 × N extra guesses against one account (30 attempts per
address ÷ 16,384 names per flush × 10 guesses), and the guesses themselves are hashed (about 11 a second here), so the speed of
hashing bounds the total either way. Second-factor codes have their own persistent failure counter, which this does not touch.
5.4.0 refused instead: no extra guesses for anybody, but about 70 addresses could lock every new sign-in out. A limit in front of
the application (Nginx `limit_req`) is still the real answer to a determined crowd. The sizes are arithmetic, not measurements of
real traffic: the page-request table holds what 136 new identities a second would fill in a minute, and the sign-in tables hold more
than the 9,000 attempts that four request threads can hash in 15 minutes on this machine.

**What 5.5.0 deliberately leaves open:**

- A flood of more than about 136 new page-request identities a second (8,192 a minute) evicts live identities. Nobody is refused,
  but they are not limited as tightly meanwhile; the availability line counts it (`limit_entries_evicted_general`).
- A pending second-factor challenge is an anonymous session and a page-view flood can still drop it (the person signs in again).
  No test of its own proves that; neither was a page-view flood together with a sign-in burst run.
- The sign-up that loses the race for the last signed-in slot can still have created its account before it gets 503 (unchanged).
- The availability line is an early warning, not monitoring: no history, no alert, and a process that is stuck or killed with
  `kill -9` writes nothing (the last line is written by the shutdown hook, which a SIGTERM runs).

## A weakness the measurement found, fixed in 5.4.0

Under 5.3.1 the 1,000 sessions were one pool and every page view took a slot (the page asks for a session to get its CSRF
token). The 1,001st live session was refused with 503 `SESSION_CAPACITY` and nobody was dropped. A client making about 0.6
page views a second (1,000 slots over the 1,800 seconds a session lives), far below the 180 per minute that one address may
make, could therefore keep the table full, and for as long as it went on **every new visitor, every sign-up and every
returning sign-in got 503**. People who were already signed in kept working; nobody new could start. Unit tests could not see
it because no test held a thousand sessions.

5.4.0 keeps two tables. Anonymous sessions are limited to 500, and a newer visitor takes the place of the oldest one. Signed-in
sessions are limited to 1,000, are never dropped for anyone, and a sign-in that would exceed the limit is refused at once with
503 before the password is hashed and before an account is created (the visitor keeps the page they have). A person who is
already signed in and signs in again reuses their own slot. Measured with the same probe on each JAR on 18 November:

| Scenario | 5.3.1 | 5.4.0 |
|---|---|---|
| 1,100 page views from 10 addresses, one person already signed in | 999 answered, **101 refused with 503**; nobody dropped | **all 1,100 answered**; the newest 500 kept, the oldest 600 asked to reload; the signed-in person untouched |
| 1,000 people signed in, a new visitor opens the page | **503** | 200 |
| ... the 1,001st person signs up | cannot start: the page view got no session (503), the sign-up then 401 `SESSION_REQUIRED` | 503 `SESSION_CAPACITY` before hashing, no account created |
| ... an existing account signs in | cannot start (401 `SESSION_REQUIRED`) | 503 `SESSION_CAPACITY` before hashing; works again after one sign-out |

In the 5.3.1 probe report the field `signed_in_person_from_before_the_crowd_still_works` reads `false`. That is not a lost
session (5.3.1 never drops one): the person's first request after the crowd was refused with 429 `REQUEST_LIMIT` because the
request-limit table (row 4) was full, and the same session worked after a minute. The replays are in
`evidence/v5_4_0/capacity/5_3_1_veteran_check_replay.txt`. Read that field as "a person who has not made a request since the
crowd began can still make one"; the session rules themselves are asserted by the Java suite and by `test_session_capacity.py`.

Tests: 6 Java groups (the documented limits; oldest dropped first and a reload recovers; page views never end a signed-in
session; early refusal before hashing and account creation; signing in again at the limit; a deterministic race for the last
slot, then 120 concurrent page views), 19 compiled defects each caught by a behaviour assertion, and 5 real-HTTP groups with the
shipped limits on a real server. The same 5 HTTP groups run against the 5.3.1 JAR fail in 4 of 5: three because of the behaviour
and one because it checks the new version string; the fifth, that people who were signed in survive a crowd, 5.3.1 also passes
(record in `evidence/v5_4_0/`).

**What 5.4.0 deliberately leaves open** (each one is a decision, not an oversight):

- A flood still makes slow anonymous visitors reload (row 2). It cannot block a page load or a sign-in, or end a signed-in session.
  There is no per-address session cap because many honest people share one address behind a carrier or campus network.
- A pending second-factor challenge is held as an anonymous session and could be dropped by a flood; the person would sign in again.
  The code counts it as anonymous; no test of its own proves it.
- The request-limit tables (row 4) still fail closed. Evicting the oldest identity instead would let an attacker flush the
  counters that stop password guessing. The lever is in front of the application (Nginx `limit_req`, below), not inside it.
  **Changed in 5.5.0:** this open item was worse than it looked (see the 5.5.0 section above); the tables now evict.
- Password hashing still runs on the request threads (row 6). Limiting how many hashes run at once would protect the other
  requests; it is a design change that needs its own tests and is not worth it before a sign-in rate near 10 per second is expected.
- The 1,000 signed-in and 1,000 account limits stay constants of the starter profile. Raising them needs a memory budget and, for a
  second node, a shared session store.

## A defect the measurement found earlier, fixed in 5.3.1

Behind a reverse proxy every connection comes from the proxy, so the 5.3.0 server counted **all visitors as one address**.
With the shipped Nginx configuration that meant **30 sign-ins or sign-ups per 15 minutes for the whole site**, and 180
anonymous page views per minute for the whole site. The 31st person to try got "too many attempts" whoever they were.

5.3.1 added `ClientAddress`: when the server is started with `--public-origin`, the visitor is the single literal IP address in
the `X-Real-IP` header that Nginx sets (`proxy_set_header X-Real-IP $remote_addr;`, in both shipped Nginx templates). IPv6
is grouped by /64, IPv4-mapped IPv6 counts as IPv4, nothing is ever looked up, and a missing, repeated or malformed header
falls back to the proxy's own address (a shared, stricter bucket). Without `--public-origin` the header is never read, so a
browser cannot pick its own bucket. Measured on each JAR, 45 sign-ups from 45 different visitors: 5.3.0 accepted 30 and refused
15; 5.3.1 accepted 45. One visitor behind the proxy and a browser that sends the header directly are still limited to 30 (checked
again on the 5.4.0 JAR: 45 attempts gave 30 accepted and 15 refused in both cases). Tests: 13 unit groups, 17 compiled defects and 8
real-HTTP groups on two real servers; the same HTTP groups fail in 5 of 8 on the 5.3.0 JAR (`evidence/v5_3_1/`).

## Workload model for sizing (assumptions are yours to change)

Costs below are the measured CPU per operation on this machine on 22 November (the 18 and 15 November values are in brackets where they
differ much). A faster or slower CPU scales them.

| Operation | CPU per operation | Ceiling on this machine |
|---|---|---|
| Sign-in or sign-up | 0.17 to 0.18 s (0.19 to 0.23 s on 18 November; 0.165 to 0.18 s on 15 November) | about 11 per second (measured 11.4; 10.2 on 18 November; 11 to 12 on 15 November) |
| Static file through the Java server | 0.32 to 0.64 ms | about 1,470 to 3,620 per second (measured, with the load generator on the same machine) |
| Public form guide | 0.37 to 1.5 ms | at least 500 per second (the highest rate tried, using about a quarter to a third of a core) |
| Case save, local store | 23 to 150 ms (grows with the file; one core, one writer) | about 20 per second at 120 cases (measured, saturated); at 600 cases 8 per second offered were nearly kept up with on 22 November (7.8 per second completed) and not on 18 November (6.5); about 1 at the 8 MiB cap (extrapolated) |
| People signed in at the same time | one slot of 1,000 for 30 minutes or until sign-out | 1,000 at once; sustained 0.55 sign-ins per second without sign-outs |

Cores needed for sign-ins alone: `cores ≈ sign-ins per second × 0.2 ÷ 0.7` (0.2 s of CPU each, rounded up from 0.17 to 0.23; the last figure keeps 30 %
headroom). For example, 1,000 sign-ins in the busiest ten minutes (1.7 per second) is 0.5 of a core; 5,000 in ten minutes (8.3 per
second) is 2.4 cores; 20,000 in ten minutes (33 per second) is 9.5 cores. In this profile the session table binds first:
1,000 signed-in people at once is the ceiling whatever the CPU can hash. How many sign-ins a given number of registered customers
produces in a peak ten minutes (a filing-deadline evening) is your assumption, not something measured here. Do not read this
as 100,000 users supported: it ignores the database, Nginx, TLS, uploads, OCR, payments and the native ITR worker.

## Before real users

1. Run the MySQL concurrent profile behind the shipped Nginx template. The starter vault is not a multi-user store.
2. Keep `proxy_set_header X-Real-IP $remote_addr;` and never publish the Java port. Behind a second proxy or a CDN, make
   Nginx's `$remote_addr` the visitor's address (Nginx `real_ip` module), or every visitor shares one bucket again.
3. Serve static files from Nginx (suggestion, not yet in the template or measured) so page loads stay off the 4 workers.
4. Put Nginx `limit_req` on `/api/login`, `/api/register` and `/api/bootstrap` (suggestion, validate with `nginx -t` on the
   host; not in the templates because it could not be tested here). It is the lever against a crowd that wants to flush the
   evicting request-limit tables (5.5.0 section above) and against one that wants to turn the anonymous sessions over: bots are
   slowed down before they take identities, sessions and hashing time. Ship the server's availability line to a log service and
   alert on any 5xx, on `connections_shed` and on `limit_entries_evicted_*` (`README.md`, section "The availability line").
5. Plan for 4 or more cores if sign-ins can exceed about 10 per second. Sessions live in the process, so a second node needs
   sticky routing or a shared session store first, and the 1,000 signed-in sessions are per node.
6. Repeat this measurement on the real stack with a load you declare, using the probe as the starting point, and keep the gate
   `false` until that report exists.

## Not measured

TLS, Nginx, a real network, the MySQL profile, more than one node, real browsers (and with them the real number of request
identities a visit uses), accounts beyond the 1,000 of the fill scenario, stores beyond 600 cases, a long soak (hours), memory
growth over days, uploads, OCR, payments and webhooks under load, the native ITR worker, the full load under `-Xmx256m` (only the
growth step was run with it), a page-view flood and a sign-in burst at the same time, a pending second-factor challenge
under a flood, the sizes of the request-limit tables against real traffic (they come from arithmetic), how many extra password
guesses a real botnet could buy by flushing the user-name table (the arithmetic is in the 5.5.0 section; the guesses are bounded
by hashing, and no security test was run), and the availability line behind a real log shipper.

## Re-running

```sh
cd startup_app
python3 tools/load_probe.py --quick                       # about 1 minute smoke run (600-page-view crowd; skips the two long ceiling scenarios)
python3 tools/load_probe.py --only load                   # about 4 minutes
python3 tools/load_probe.py --only growth --heap-mb 256   # about 1 minute, with the cloud unit's heap
python3 tools/load_probe.py --only ceilings               # about 6 minutes (the 1,000 sign-ups take about 95 s; it includes the four request-limit scenarios)
python3 tools/load_probe.py --only request_limits         # about 3 minutes: the four request-limit scenarios alone (they run against any build's JAR)
```

`--only` groups merge into one `--output` file when the build and JVM options match. The result is written after every phase.
The reports behind this document are in `evidence/v5_5_0/capacity/` (those of 5.4.0 and earlier are in `evidence/v5_4_0/capacity/` and `evidence/v5_3_1/capacity/`).
