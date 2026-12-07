# TaxDesk 5.5.0 — request-limit tables can no longer be filled to lock people out; the server reports its own limits

Synthetic data only. 5.5.0 builds on 5.4.0 and changes **no tax logic**: the form guide (17 declarations, 37 rules, rule set
`ITR_FORM_APPLICABILITY_AY2026_27_V2`), the scope-versus-declaration check and every calculation are unchanged. Everything here
is guidance for preparing a draft. It is not tax advice, not a CA opinion, not an official determination and not a filing.
Independent approvals are unchanged and still **0/30** golden cases and **0/12** ITR-form reviewer cases.

5.5.0 (25 November 2026) supersedes 5.4.0 (18 November 2026; see `STARTUP_RELEASE_V5_4_0.md`). Everything below was re-run on the
5.5.0 JAR.

Runtime JAR: `startup_app/build/tax-platform-startup-5.5.0.jar`,
SHA-256 `37ce6c3f4effe80876635795fdd81531596489dfb866de54ebb936f170c18c31`.

## What changed in 5.5.0 (25 November 2026)

**Why this release exists.** The 5.4.0 note listed the request-limit tables as an open item and said that evicting instead of
refusing "would let an attacker flush the counters that stop password guessing, so the lever is in front of the application".
Looking at the code again for this release showed that the open item was worse than that note said, and that it was not the only
place where a cheap flood locked people out:

- the table that limits **sign-in and sign-up attempts** held three kinds of counter in one map of 2,048 entries: one per client
  address, one per user name, and one per address for **deletion-receipt checks**. A new entry was refused once the map was full.
  About **70 addresses sending 30 sign-in attempts each with different invalid user names** (nothing is hashed, so each attempt is
  cheap), or receipt checks from about 2,100 addresses, filled it, and from then on **every new sign-in and sign-up from an
  address the table did not know got 429 for up to 15 minutes**. People who were already signed in kept working; nobody new could
  start, and nothing on the server said so.
- the table that limits **page requests** (2,048 entries, 180 requests a minute each) did the same to page views for up to a
  minute once 2,048 distinct identities had been seen in that minute (a visit that browses uses two of them).

5.5.0 removes both weaknesses and adds the operator-visible line that was missing. It is availability hardening of the starter
profile, **not a capacity claim**.

**The fix.**

- **Four tables instead of two shared ones.** *Page requests* (per session, per client address while there is no session):
  **8,192** identities, 180 a minute. *Sign-in and sign-up attempts per client address*: **16,384** identities, 30 per 15 minutes.
  *Sign-in attempts per user name*: **16,384** identities, 10 per 15 minutes. *Deletion-receipt checks per client address*:
  **4,096** identities, 30 per 15 minutes. A receipt check can no longer use up places that sign-ins need.
- **Evict, never refuse for lack of room.** When a table is full, a newer identity takes the place of the one that has been
  remembered longest; the newcomer is admitted. The per-identity rules are unchanged (181st page request in a minute: 429; 31st
  sign-in attempt from one address or 11th against one user name in 15 minutes: 429).
- **One small class.** `RequestLimiter` holds one table: identities in insertion order, all windows of one table have the same
  length, so insertion order is also expiry order and removing the expired identities is removing a prefix. Every call runs under
  one lock. It has its own tests (below).
- **The availability line.** The server now writes JSON lines to its standard output (journald under the shipped service unit)
  with **numbers only**: an `availability_limits` line once after the start-up banner, and an `availability` line **at most once a
  minute and only when something noteworthy happened** (a request refused by a limit, an identity evicted from a table, an
  anonymous session dropped, a 503 `SESSION_CAPACITY`, a connection shed because the four workers were busy and the 64-place
  queue was full, or any 5xx answer), plus one last line when the server stops. It never contains an address, a user name, a
  session or a token. How to read it: `startup_app/README.md`, section "The availability line".
- **A page icon.** The two pages now declare a small inline SVG icon (`<link rel="icon" href="data:image/svg+xml,…">`; the
  Content-Security-Policy already allows `img-src 'self' data:`) so that a browser does not ask the server for `/favicon.ico`,
  which the server answered with 404 (and counted against the 180-a-minute page budget). Measured with the Chromium 153 that the browser
  tests use (headless; the two pages of each JAR served by a throw-away loopback server that logs every path asked for): on the 5.4.0
  pages the browser asked for `/favicon.ico`, on the 5.5.0 pages it did not (`startup_app/evidence/v5_5_0/favicon_requests.json`).
  One browser, one run. The mark is a placeholder (a lowercase "t" in the app's two greens; rendered at 128, 32 and 16 px and looked
  at, `favicon_rendered_128_32_16px.png`), not a logo design.

**The price of evicting, stated plainly.** An identity that was pushed out of a table early starts again with a full allowance.
For the page-request table that is harmless (the window is one minute). For the **user-name table** it means: an attacker who
sends 16,384 *other* sign-in attempts with different names inside one 15-minute window, from at least **547 addresses** (30
attempts each), gets 10 more password guesses against one account. Those 16,384 attempts are cheap (invalid names are not
hashed), so the cost to the attacker is addresses, not CPU. Per 15 minutes a crowd of N addresses buys about 0.02 × N extra
guesses against one account (30 attempts per address ÷ 16,384 names per flush × 10 guesses); the guesses themselves are hashed,
so the speed of hashing (about 10 sign-ins a second on the 2-vCPU test machine) bounds the total either way. Second-factor codes
have their own persistent failure counter, which this change does not touch. **5.4.0 refused instead**, which gave the opposite
trade: no extra guesses for anybody, but about 70 addresses could lock every new sign-in out. A limit in front of the
application (Nginx `limit_req`, not added to the templates because `nginx -t` cannot be run here) is still the real answer to a
determined crowd. The sizes (16,384 / 16,384 / 8,192 / 4,096) are guesses with arithmetic behind them (the page-request table
holds what 136 new identities a second would fill in a minute; the sign-in tables hold more than the 9,000 attempts that four
request threads can hash in 15 minutes on the test machine), not measurements of real traffic.

**What it deliberately leaves open.**

- A flood of more than 8,192 distinct page-request identities a minute (about 136 new visitors a second) evicts live identities,
  which start again with a full allowance. Nobody is refused for it, but nothing then limits them as tightly. The availability
  line reports it (`limit_entries_evicted_general`).
- A **pending second-factor challenge** is an anonymous session and can still be dropped by a flood of page views (the person
  signs in again). The 5.4.0 note said that no test of its own proves it; that is still so.
- The sign-up that loses the race for the last signed-in slot can still have created its account before it gets 503 (5.4.0
  residual, unchanged).
- The availability line is an early warning, **not monitoring**: no history, no alert, no dashboard, and a process that is stuck
  writes nothing. A real deployment needs the log shipped and an alert on any 5xx, on `connections_shed` and on
  `limit_entries_evicted_*`.
- Password hashing still runs on the request threads, 1,000 signed-in sessions and 1,000 accounts stay constants of the starter
  profile, and sessions are lost on restart (all unchanged from 5.4.0).

**Measured on the same machine with the same probe on 22 November** (`startup_app/CAPACITY_BASELINE.md`; reports in
`startup_app/evidence/v5_5_0/capacity/`). Every scenario has a fresh server, source addresses stand in for different
visitors, and the previous 5.4.0 JAR was run through exactly the same scenarios:

| Scenario | 5.4.0 JAR (`e55481b2…`) | 5.5.0 JAR (`37ce6c3f…`) |
|---|---|---|
| 2,300 distinct addresses, one page request each (0.9 s on 5.4.0, 0.8 s on 5.5.0) | 2,047 answered, **253 refused (429)**; a new visitor straight afterwards got **429** and was served again after 60 s | all 2,300 answered; a new visitor served at once |
| 9,000 distinct addresses, one page request each (3.3 s on 5.4.0, 3.4 s on 5.5.0) | 2,047 answered, **6,953 refused (429)**; a new visitor straight afterwards got **429** and was served again after 57 s | all 9,000 answered; a new visitor served at once |
| 75 addresses send 30 sign-in attempts each with different invalid user names (2,250 attempts, 1.3 s), then a registered person signs in from a new address | 273 attempts refused once the table was full, and the **registered person's sign-in got 429** | all 2,250 attempts answered (400, not hashed); the sign-in got **200** |
| 2,700 deletion-receipt checks from 2,700 addresses (900 a minute, so the page-request table never fills), then the same sign-in | 900 and 900 answered, then 246 answered and **654 refused**; the sign-in got **429** | all 2,700 answered (404); the sign-in got **200** |

Each scenario was run twice on the 5.4.0 JAR and three times on the 5.5.0 JAR (twice standalone, once inside the full probe) with
identical counts; only the seconds differ.

**Compared with 5.4.0.** Paired runs on the same machine on 22 November: the 5.4.0 and the 5.5.0 JAR alternating, three rounds in
each order (six runs of each), the same probe functions, a fresh server each time. Medians over the six runs: sign-in one at a time
176.3 → 178.5 ms of CPU (+1.3 %), four at a time 170.5 → 171.0 ms (+0.3 %), 11.4 sign-ins a second for both; static files with 16
clients 3,099 → 3,029 requests/s with keep-alive (−2.3 %) and 2,324 → 2,315 with a connection per request (−0.4 %); **sign-up 193.7
→ 198.4 ms of CPU (+2.5 %), higher for 5.5.0 in 5 of the 6 pairs.** I found no cause in the code (the new work on that path is a few
table look-ups under a lock and a counter increment, microseconds) and cannot tell a few real milliseconds from noise: single runs
of one JAR spread from 183 to 211 ms, and the password hash itself costs about 170 ms. Nothing here shows a cost that matters; it
does not prove there is none (`startup_app/evidence/v5_5_0/capacity/paired_ab_5_4_0_vs_5_5_0.json`). The full probe was run on the
5.5.0 JAR as well; absolute figures from different days are not comparable (the machine was 15 to 25 % faster on 22 November than on
18 November on paths the change does not touch; see `startup_app/CAPACITY_BASELINE.md`).

**None of this is a capacity claim for 100,000 users or for the production stack** (`measured_100000_user_capacity` stays
`false`; every probe report carries `claims` that are all `false`).

**Other.** Version 5.5.0 across the tooling; the capacity probe gained `--only request_limits` and four request-limit
scenarios that run against any build (`page_requests_2300_addresses`, `page_requests_9000_addresses`,
`invalid_user_name_flood`, `receipt_checks_then_sign_in`); the evidence snapshot `startup_app/evidence/v5_5_0/` also records
that the new HTTP suite run against the 5.4.0 JAR fails all 8 of its groups: group 1 (more addresses than the old page table
holds) because of the weakness itself, group 6 because 5.4.0 writes no limits line, and the other six because the flood in group 1
left the 5.4.0 table refusing everybody (the groups share one server), so that even their first page view got 429. That run shows
that the suite can see the weakness; the four fresh-server scenarios above are the independent proof of each.

## Evidence for this build

All rows below were run against the 5.5.0 JAR above on a local-file profile with synthetic data, and are bound to it by hash in
`startup_app/build/*results.json`. `python3 -I startup_app/tools/release_preflight.py` re-checks the bindings (no engineering
issues). The JAR was built once, on 20 November 2026, with the Java unit suites right after it; the HTTP suites and the
compiled-defect suites ran on 21 November; the real Chromium run, the preflight, the capacity probe and the paired comparison ran
on 22 November (the preflight was run again on 25 November with identical output); the last three passes in a row of the
request-limit HTTP suite ran on 24 and 25 November (the machine was restarted between the first and the second; the interrupted
run was repeated from its start). The JAR was not rebuilt. After the build only Python tooling and documents changed (the
expectations in `test_request_limits.py` described below, the probe, the preflight registry); no Java source and no web
resource (checked by file time against the JAR).

While the new HTTP suite was written, four things in the tests themselves were wrong and were corrected; none was a defect of the
server: the JVM prints its own `Picked up JAVA_TOOL_OPTIONS` line first when that variable is set; a possible timer race in the
group that reads the line written at shutdown; in the first run of the final file, a comparison of the whole event dictionary of
that last line, which ignored that the earlier groups had left two tables full (the server correctly reported the one entry
pushed out of each); and, found only by the clean-extraction check, the suite's result file stored the run time, so running the
suite inside an extracted package changed a shipped file and made `manage.py verify` fail afterwards. The file now stores nothing
that varies from run to run (the time is printed, not stored); it was compared byte for byte across three runs. The failing
group-8 run is kept in `startup_app/evidence/v5_5_0/`; the final file passed three runs in a row, and the package was rebuilt and
extracted again after that last change.

| Check | Result |
|---|---|
| **New:** request-limit unit groups (the limiter, the availability line, the shed policy, the server's wiring with the shipped sizes) | 22 |
| **New:** compiled defects in the limiter / the availability line / how the server uses them, each detected by a behaviour assertion | 19 + 15 + 33 = 67 of 67 |
| **New:** request-limit HTTP groups on a real server with the shipped sizes (9,000-address flood, allowances, user-name table, receipts, limits line, last line at shutdown) | 8, in three runs in a row (all 8 fail on the 5.4.0 JAR) |
| Session-capacity unit groups / compiled defects / HTTP groups | 6 / 19 of 19 / 5 |
| Client-address unit groups / compiled defects / HTTP groups | 13 / 17 of 17 / 8 |
| Startup unit / self-service / workbench unit groups | 27 / 27 / 26 |
| Form-guide unit groups (22,432 generated declarations) | 27 |
| Form-guide HTTP groups on the real server | 13 |
| Java vs independent Python verifier | 15 groups; 52,385 valid + 269 invalid declarations and 34,166 scope-and-declaration combinations identical |
| Compiled defects in the form guide | 35 of 35 |
| Existing HTTP / HTTPS proxy / operations / workbench HTTP | 49 / 13 / 36 / 24 |
| Security HTTP (1 expected skip) / privacy HTTP (1 expected skip) | 25 / 13 |
| Existing compiled-defect checks: startup / self-service / operations / workbench / security | 6 of 6 / 6 of 6 / 8 of 8 / 8 of 8 / 10 of 10 |
| Real Chromium 153, desktop 1440 px and mobile 390 px | 43 checks passed, 2 optional native checks skipped, 0 JS errors |
| Engineering preflight | no issues; 15 MySQL and native-worker files reported stale (they describe the 5.1.0 JAR) |

## Release-site and delivery checks

Run against the same 5.5.0 JAR after the checksum manifests were regenerated (the release tools refuse to render when any
shipped file differs from its manifest):

| Check | Result |
|---|---|
| Installable web layer generator (`release/test_release.py`) | 8 groups |
| Real TLS handshakes and operations tooling (`release/test_operations.py`) | 13 groups; actual TLS Java probes; no Android build, no cloud deployment |
| Generated site in real Chromium 153 with a service worker, desktop and 390 px (`release/test_browser.py`) | 14 checks, 0 JS errors; Nginx and Android not run |
| Delivery tooling (`test_manage.py`) | 14 groups |

**Clean extraction.** The tested candidate ZIP (SHA-256 `07522fb2c185956d774b2185cc7f8fb2e560b5ec5e37c645a6850a3eac101d31`,
740 files) was extracted into an empty folder and checked there with the interpreter in isolated mode (`python3 -I`), without a
rebuild and with `JAVA_TOOL_OPTIONS` emptied:

- `manage.py verify` (739 files, integrity ok; run again after all the suites below, still ok), `manage.py doctor` (ready to run
  the synthetic app, `production_ready` false, MySQL and native evidence not current for this JAR) and the engineering
  preflight (no issues; 15 stale files);
- the real-server suites inside the extracted package: privacy 13 groups (1 expected skip), form guide 13, client address 8,
  session capacity 5, **request limits 8** (about two minutes; the stored result file stayed byte-identical, which the first
  attempt of this check had not, see above), the installable web layer generator 8 groups and the delivery tooling 14 groups;
- the MySQL profile is refused while its evidence is stale, and the explicit override gets past that gate to the launcher;
- the packaged launcher starts and answers: health 5.5.0, bootstrap 200, public form guide with 17 facts, rule set
  `ITR_FORM_APPLICABILITY_AY2026_27_V2`, 6 official sources read by the tool, 11 open review points, 0 reviewer cases approved;
- a quick load probe run from the extracted package (`load_probe.py --quick`): 600 page views, all answered, 500 anonymous
  sessions kept, a person signed in before the crowd still working; with 250 simultaneous clients about half of the requests
  were answered and the rest were refused by closing the connection, as the shed policy intends. `--quick` leaves out the
  request-limit table scenarios; those ran in the full probe on the project tree (above).

The final ZIP differs from the tested candidate in exactly four files: this document, `final_delivery_checks.json`,
`NEXT_SESSION.md` (one more lesson in the 5.5.0 checkpoint) and the root `checksums.sha256` (compared entry by entry); it was
extracted and verified once more.

Evidence files: `deployment_release_checks.json`, `operations_tool_checks.json` (both rewritten from these runs) and
`startup_app/evidence/v5_5_0/` (the 5.4.0 snapshot stays in `v5_4_0` for history). `privacy_release_checks.json` still records
5.1.0 and says so in an `evidence_status` block.

## Not re-run for this build

- **A real Nginx.** No Nginx is installed here. The template checks are text checks, and the HTTP suites play the proxy's part
  over loopback. That the real Nginx sets `X-Real-IP` as written is not shown by any test; check it once on the real host (send a
  request with a forged `X-Real-IP` and confirm that the application counts the real address). The same applies to a future
  `limit_req`.
- **MySQL profile.** 15 evidence files (`*mysql*`, restore and concurrent-writer suites) still describe the 5.1.0 JAR
  (`2149851f…`). There is no MySQL server here. The request-limit tables, the sessions and the availability line are in the
  process and do not touch storage, but that is reasoning, not evidence. To refresh it, run `startup_app/test_mysql.py` with a
  disposable MySQL server and JDBC jar as described in `startup_app/CAPACITY_BASELINE.md`'s companion `CONCURRENT_STORAGE.md`.
- **Native ITR-1 worker.** `native_http_test_results.json` and two browser checks need a separate Python environment and the
  pinned official schema and PDF files, which could not be fetched here.
- The preflight lists every stale file under `backend_evidence.stale_or_missing`; `manage.py doctor` shows
  `mysql_evidence_current_for_this_jar` and `native_evidence_current_for_this_jar`.

## What the tests cannot prove

- **The sizes of the tables.** 8,192 / 16,384 / 16,384 / 4,096 come from arithmetic (what a minute or 15 minutes of the offered
  rates would fill, and what four request threads can hash), not from real traffic. A real launch will teach better numbers.
- **The abuse trade-off against a real crowd.** The tests show that a flood of 9,000 / 17,000 / 4,200 distinct addresses
  locks nobody out and that one identity is still stopped at its own allowance. They do not show how many extra password guesses
  a real botnet can buy by flushing the user-name table (the arithmetic is above: about 0.02 guesses per address per 15 minutes),
  and they are not a security test.
- **A concurrency defect that only shows up sometimes.** The compiled defect `limiter_not_synchronized` (the lock removed) is
  detected by a test that hammers the limiter from eight threads; whether a given run sees the race depends on timing. It was
  detected in 30 of 30 repeated runs when the test was sized; that is a measured rate, not a proof, and the other 66 defects are
  deterministic.
- **What happens when the process does not stop politely.** The last availability line is written by the shutdown hook, which a
  `SIGTERM` (a service restart or deploy) runs and a `kill -9`, a power loss or an out-of-memory kill does not. A process that is
  stuck writes nothing either.
- **A pending second-factor challenge under a flood**, and **a page-view flood together with a sign-in burst**, were not run.
- **The signed-in limit over real HTTP.** Reaching 1,000 signed-in sessions takes 1,000 password hashes. The Java suite proves the
  rule with small limits and the probe measures the 1,000-sign-up fill once, but no pass/fail HTTP suite asserts it.
- **The measurements are one machine on one day.** A shared virtual machine moves a lot (see above), the load generator shares the
  two cores with the server, nothing crosses a network, and TLS, Nginx and MySQL are absent. The numbers show where the starter
  profile bends and why. They do not predict how many people the production stack carries; only a measurement of that stack with a
  declared load can. The number of request identities a browser visit uses was derived from the code (two for browsing, three for
  a visit that signs in), not measured with real browsers.
- **Tax rules.** The verifier was written by the same author from the same reading of the same sources, so it catches
  **implementation slips**, not **wrong rules**. The form rules are unchanged from 5.2.1: mostly official pages and notified
  forms that an automated tool read and summarised, with some bars still resting on earlier-year recollection and secondary
  summaries, and the 11-row scope-to-declaration table is a product decision by the author. Only an independent reviewer working
  from the official instructions can catch a wrong rule, and the 12 expectations are blank.

## Still pending — these need people, accounts or approvals, not code

1. **Independent review.** A CA or other qualified reviewer fills the 12 form cases (and the 30 golden cases) without looking
   at TaxDesk output: `python3 itr_forms/review_forms.py packet --out DIR`, then `import`, then `check`.
2. **A person's check** of all 37 form rules and the 11 open points against the official instructions for the exact year, and
   of the 11-row scope-to-declaration table.
3. **Capacity on the real stack.** MySQL concurrent profile behind the shipped Nginx template with TLS, on the real host, with a
   declared load (sign-ins per second in the busiest ten minutes, saves, uploads), starting from the probe. Before real users also
   consider moving password hashing off the request threads, a shared session store, `limit_req` on the sign-in, sign-up and
   bootstrap paths, and shipping the availability line to a log service with an alert on any 5xx, `connections_shed` and
   `limit_entries_evicted_*`.
4. **Full statutory coverage.** The preparation pack covers salary and ordinary interest. ITR-2, ITR-3 and ITR-4 situations,
   capital gains, house property, business income and foreign income are *identified*, not prepared.
5. **Live integrations.** E-filing, real payments, identity verification and AIS/26AS retrieval are not connected. Each needs a
   provider or regulator agreement that must be confirmed with the relevant authority.
6. **Production release.** Hosting, TLS, backup and restore drills, an independent security review, privacy-law review for real
   personal data and support operations. `production_ready` stays `false`.

## Run and verify

```sh
python3 manage.py doctor            # integrity, Java/Python, engineering evidence; ready_to_run_synthetic_app
python3 manage.py start             # http://127.0.0.1:8788 (local profile; synthetic data only)
python3 -I startup_app/tools/release_preflight.py
cd startup_app && python3 build.py  # rebuild and unit suites; then: test_http.py, test_request_limits.py, check_request_limit_mutations.py
python3 startup_app/tools/load_probe.py --quick --output /tmp/probe.json   # a short capacity probe (loopback, synthetic)
python3 startup_app/tools/load_probe.py --only request_limits --output /tmp/limits.json   # the four request-limit scenarios (about 3 minutes)
```

## Owner note (Hinglish)

5.5.0 me request-limit wali kamzori theek hui. 5.4.0 me sign-in ka ek hi table tha (2,048 entries) jo teen cheezein ginta tha:
address, user name aur deletion-receipt checks. Bhar jaane par woh naye insaan ko mana kar deta tha. Lagbhag 70 addresses se
30-30 galat user name bhejne par (jo hash bhi nahi hote, to sasta hai) ya lagbhag 2,100 receipt checks se, har naye sign-in aur
sign-up ko 15 minute ke liye 429 milta tha; jo pehle se signed-in the unka kaam chalta rehta tha. Page-request table bhi isi tarah
page views ko ek minute ke liye rok sakta tha. Ab chaar alag table hain (8,192 / 16,384 / 16,384 / 4,096 identities) jo bhar jaane
par sabse purani entry hata kar naye ko jagah dete hain; naye insaan ko "jagah nahi hai" kehkar mana nahi karte. Maine same machine
par same probe se dono JAR naape (har scenario nayi server par). 2,300 alag addresses se ek-ek page request par 5.4.0 me 253 ko
429 mila aur naya visitor ek minute tak 429 hi pata raha; 9,000 par 6,953 ko. 5.5.0 me sab ko jawab mila. 75 addresses x 30
galat naam ke baad 5.4.0 me registered insaan ka sign-in 429 tha, 5.5.0 me 200; 2,700 receipt checks ke baad bhi yahi fark.

Iski keemat bhi saaf likhi hai: jo identity jaldi hata di jaye use naya allowance mil jata hai. Isliye user-name table ko flush
karne wala attacker har flush par ek account par 10 aur password guess pa sakta hai (iske liye kam se kam 547 addresses x 30
naam chahiye; N addresses par lagbhag 0.02 x N extra guess per 15 minute). Password hashing ki speed (yahan lagbhag 11 per second)
in guesses ko waise bhi seemit rakhti hai, MFA ka apna alag counter hai, aur asli ilaaj Nginx `limit_req` hai. Server ab log me ek
numbers-only "availability" line likhta hai jab kuch mana, hataya ya shed hua ya koi 5xx gaya (koi address, naam, session ya token
nahi), aur band hote waqt aakhri line bhi. Dono pages me chhota inline icon hai, to browser `/favicon.ico` nahi maangta (real
Chromium me naapa). Speed me paired runs me koi bada fark nahi: sign-in aur static files 3 % ke andar; sign-up CPU +2.5 % (6 me
se 5 jodiyon me thoda zyada; wajah code me nahi mili aur noise se alag nahi kar sakta).

Jo khula chhoda hai woh bhi saaf hai: ek second me lagbhag 136 se zyada naye visitors par live entries bhi hat sakti hain (kisi ko
mana nahi hota, par limit dheeli hoti hai; availability line gin leti hai); MFA challenge ke flood ka aur page-flood plus
sign-in-burst ka apna test nahi; table ke sizes arithmetic se aaye hain, asli traffic se nahi; availability line kisi asli log
service se padhi nahi gayi; password hashing ab bhi request threads par hai. Ye "100,000 users" ka dava nahi hai. Approvals ab bhi
0/30 aur 0/12 hain, MySQL/native evidence is machine par naya nahi ho saka, aur real Nginx yahan chala nahi, to use asli host par
ek baar check karna hai. Ise "guidance" kahiye, "tax advice" nahi.
