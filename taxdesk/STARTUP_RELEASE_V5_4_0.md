# TaxDesk 5.4.0 — a flood of page views can no longer lock out new visitors; anonymous and signed-in sessions are limited separately

Synthetic data only. 5.4.0 builds on 5.3.1 and changes **no tax logic**: the form guide (17 declarations, 37 rules, rule set
`ITR_FORM_APPLICABILITY_AY2026_27_V2`), the scope-versus-declaration check and every calculation are unchanged. Everything here
is guidance for preparing a draft. It is not tax advice, not a CA opinion, not an official determination and not a filing.
Independent approvals are unchanged and still **0/30** golden cases and **0/12** ITR-form reviewer cases.

5.4.0 (18 November 2026) supersedes 5.3.1 (15 November 2026; see `STARTUP_RELEASE_V5_3_1.md`). Everything below was re-run on the
5.4.0 JAR.

Runtime JAR: `startup_app/build/tax-platform-startup-5.4.0.jar`,
SHA-256 `e55481b2df1cbda86c77d43868e9841896d7878f7ae202e68123f08dcce2027f`.

## What changed in 5.4.0 (18 November 2026)

**Why this release exists.** The 5.3.1 delivery listed, among the things to do before real users, "not spending a session slot on
anonymous page views". Measuring the session table showed what that costs in practice (below). 5.4.0 removes that weakness and
documents what it leaves open. It is availability hardening of the starter profile, **not a capacity claim**.

**The weakness (5.3.1 and every earlier build).** The server keeps its sessions in memory, at most 1,000 for 30 minutes each, in
one pool, and every page view takes one (the page asks for a session to get its CSRF token). The 1,001st live session was refused
with 503 `SESSION_CAPACITY` and nobody was dropped. A client making about 0.6 page views a second (1,000 slots over the 1,800
seconds a session lives), far below the 180 per minute that one address may make, could keep the table full, and for as long as
it went on **every new visitor, every sign-up and every returning sign-in got 503**. People who were already signed in kept
working; nobody new could start. The unit tests could not see it because no test held a thousand sessions.

**The fix.**

- **Two tables.** *Anonymous* sessions (page views, cancelled sign-ins, pending second-factor challenges) are limited to **500**.
  When that table is full a new visitor takes the place of the oldest anonymous session (the oldest by creation; every session
  lives 30 minutes from creation, so that is the one that would have expired first). The dropped visitor's next action is refused
  with 401 `SESSION_REQUIRED`, the page says "Refresh this page to open a session", and a reload gets a new session at once.
  *Signed-in* sessions are limited to **1,000** and are never dropped to make room for anyone: no number of page views can end a
  signed-in session.
- **Early refusal.** A sign-in or sign-up that would exceed the signed-in limit is refused with 503 `SESSION_CAPACITY`
  **before the password is hashed** (the expensive step) and **before an account is created**; the visitor keeps the page they have
  and the page says "Too many people are signed in right now. Please try again in a few minutes." A person who is already signed
  in and signs in again reuses their own slot and is not refused.
- **Concurrency.** Every session is added under one lock and by nothing else, so code running at the same moment can only remove
  sessions. The counts can therefore only be too high, never too low, and a limit is never exceeded. With four sign-ups racing for
  the last signed-in slot exactly one is admitted (a deterministic Java test).
- **A residual that is documented, not fixed.** The sign-up that loses such a race can find that its account was created a moment
  before the slot was taken: it gets 503, loses its anonymous session, and signs in once a slot is free.
- **UI.** Two messages were added to the error table of the page (`SESSION_CAPACITY`, and `SESSION_ENDED`, "This session ended.
  Refresh the page and sign in again.").
- **Unchanged limits.** 1,000 accounts, 50 cases per customer, 180 API requests per minute per session (per client address while
  there is no session), 30 sign-in or sign-up attempts per client address and 10 per username per 15 minutes, request-limit
  tables of 2,048 identities that fail closed, password hashing on the request threads, sessions lost on restart.

**What it deliberately leaves open** (each is a decision; reasons are in `startup_app/CAPACITY_BASELINE.md`):

- A flood still makes *slow* anonymous visitors reload. It cannot block a page load or a sign-in or end a signed-in session. There
  is no per-address session cap because many honest people share one address behind a carrier or a campus network.
- A pending second-factor challenge is an anonymous session and could be dropped by a flood (the person signs in again). The code
  counts it as anonymous; no test of its own proves it.
- The request-limit tables (2,048 identities, fail closed) can still be filled by about 34 new identities a second, roughly 17 new
  visitors a second, and then refuse every identity that is not in the table for up to a minute (measured: 2,300 distinct
  addresses in one second gave 2,047 answers and 253 refusals; a new visitor was served again after 60 s). Evicting instead would
  let an attacker flush the counters that stop password guessing, so the lever is in front of the application: Nginx `limit_req`
  (not added to the templates because `nginx -t` cannot be run here).
- Password hashing still runs on the request threads: about 10 sign-ins per second use both cores of the test machine.
- 1,000 signed-in sessions and 1,000 accounts stay constants of the starter profile. Only 1,000 people can be signed in at once;
  sustained sign-ins above 0.55 per second without sign-outs fill the table. That is a property of this profile, not of the
  production design, which needs a shared session store and the MySQL concurrent profile.

**Measured on the same machine, same probe, 18 November** (`startup_app/CAPACITY_BASELINE.md`; reports in
`startup_app/evidence/v5_4_0/capacity/`):

| Scenario | 5.3.1 JAR | 5.4.0 JAR |
|---|---|---|
| 1,100 page views from 10 addresses, one person already signed in | 999 answered, **101 refused with 503**, nobody dropped | **all 1,100 answered**; exactly the newest 500 kept, the oldest 600 asked to reload; the signed-in person untouched |
| 1,000 people signed in, a new visitor opens the page | **503** | 200 |
| ... the 1,001st person signs up | cannot start (no session could be opened) | 503 `SESSION_CAPACITY` before hashing; no account created |
| ... an existing account signs in | cannot start | 503 `SESSION_CAPACITY` before hashing; works after one sign-out |
| 1,000 sign-ups in a row (4 at a time, 40 addresses) | all admitted; 209 ms of CPU each | all admitted, median 403 ms, 95th percentile 509 ms; 204 ms of CPU each |

A note on the 5.3.1 column: the probe field `signed_in_person_from_before_the_crowd_still_works` reads `false` in the 5.3.1 report.
That is not a lost session (5.3.1 never drops one). The person's first request after the crowd was refused with 429 because the
request-limit table was full, and the same session worked a minute later; the replays are in
`startup_app/evidence/v5_4_0/capacity/5_3_1_veteran_check_replay.txt`.

**Compared with 5.3.1.** Run back to back on the same machine in both orders (three rounds each, medians over six runs), sign-up
and sign-in cost the same: sign-up 230.7 against 231.5 ms of CPU, sign-in one at a time 206.9 against 203.4 ms and four at a time
209.2 against 204.5 ms. Static-file throughput was 8 % lower for 5.4.0 with keep-alive (2,674 against 2,455 requests/s) and 2.5 %
lower with a connection per request on a path that the change never runs; the gap was 7 % when 5.3.1 ran first and 2 % when 5.4.0
ran first, which points to machine drift (an indication, not a proof). The machine itself was 15 to 25 % slower on 18 November than
on 15 November on unchanged paths, so the 5.4.0 table in `CAPACITY_BASELINE.md` must not be compared with the 5.3.1 table for speed.
**None of this is a capacity claim for 100,000 users or for the production stack** (`measured_100000_user_capacity` stays `false`;
every probe report carries `claims` that are all `false`).

**Other.** Version 5.4.0 across the tooling; the capacity probe gained the three scenarios above (`anonymous_crowd`,
`signed_in_fill`, `request_limit_table`; the last two are skipped in `--quick`); the evidence snapshot
`startup_app/evidence/v5_4_0/` also records that the new HTTP suite run against the 5.3.1 JAR fails 4 of its 5 groups (three because
of the behaviour, one because it checks the new version string): the proof that the tests can see the weakness.

## Evidence for this build

All rows below were run against the 5.4.0 JAR above on a local-file profile with synthetic data, and are bound to it by hash in
`startup_app/build/*results.json`. `python3 -I startup_app/tools/release_preflight.py` re-checks the bindings (no engineering
issues). The pipeline ran on 18 November 2026 in foreground chunks; the JAR was built once, before all of them, and not rebuilt
afterwards. The capacity measurements and the paired comparison were made afterwards on the same JAR with no source change.

| Check | Result |
|---|---|
| **New:** session-capacity unit groups (small injected limits; the shipped limits are asserted by reflection) | 6 |
| **New:** compiled defects in the session limits, each detected by a behaviour assertion | 19 of 19 |
| **New:** session-capacity HTTP groups on a real server with the shipped limits (a crowd of 1,100 page views) | 5 (4 of 5 fail on the 5.3.1 JAR) |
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

## Release-site and delivery checks

Run against the same 5.4.0 JAR after the checksum manifests were regenerated (the release tools refuse to render when any
shipped file differs from its manifest):

| Check | Result |
|---|---|
| Installable web layer generator (`release/test_release.py`) | 8 groups |
| Real TLS handshakes and operations tooling (`release/test_operations.py`) | 13 groups; actual TLS Java probes; no Android build, no cloud deployment |
| Generated site in real Chromium 153 with a service worker, desktop and 390 px (`release/test_browser.py`) | 14 checks, 0 JS errors; Nginx and Android not run |
| Delivery tooling (`test_manage.py`) | 14 groups |

**Clean extraction.** The candidate ZIP (SHA-256 `b0ed9fec83c4eeecbf38dab1c618e0fbc270eb9f21e4be79fd06c521ca2aa756`) was extracted into an empty directory with no
compiled classes and checked without any rebuild: manifest verification of 668 files, `manage.py doctor`
(`ready_to_run_synthetic_app` true; MySQL and native evidence reported not current), the engineering preflight (no issues; 15 stale backend
files reported), privacy HTTP (13 groups, 1 expected skip), form-guide HTTP (13 groups), client-address HTTP (8 groups), session-capacity HTTP
(5 groups), release tool tests (8 groups) and delivery tool tests (14 groups). The packaged launcher started and answered health (version
5.4.0), bootstrap and the public form-guide catalog (17 questions, rule set `ITR_FORM_APPLICABILITY_AY2026_27_V2`, 6 official and 4 secondary
sources, 11 open points, 0 reviewer cases approved). The shipped capacity probe ran in its quick mode from the extracted package against the
packaged JAR (a crowd of 600 page views left exactly the newest 500 sessions working). `run.py --storage mysql` was **refused** while the MySQL
evidence is stale, and `--allow-stale-backend-evidence` got past that gate. The final ZIP differs from the tested candidate only in
`final_delivery_checks.json`, this document and the root checksum manifest (verified entry by entry when the ZIP was built).

Evidence files: `deployment_release_checks.json`, `operations_tool_checks.json` (both rewritten from these runs) and
`startup_app/evidence/v5_4_0/` (the 5.3.1 snapshot stays in `v5_3_1` for history). `privacy_release_checks.json` still records
5.1.0 and says so in an `evidence_status` block.

## Not re-run for this build

- **A real Nginx.** No Nginx is installed here. The template checks are text checks, and the HTTP suites play the proxy's part
  over loopback. That the real Nginx sets `X-Real-IP` as written is not shown by any test; check it once on the real host (send a
  request with a forged `X-Real-IP` and confirm that the application counts the real address). The same applies to a future
  `limit_req`.
- **MySQL profile.** 15 evidence files (`*mysql*`, restore and concurrent-writer suites) still describe the 5.1.0 JAR
  (`2149851f…`). There is no MySQL server here. The session tables are in the process and do not touch storage, but that is
  reasoning, not evidence. To refresh it, run `startup_app/test_mysql.py` with a disposable MySQL server and JDBC jar as
  described in `startup_app/CONCURRENT_STORAGE.md`.
- **Native ITR-1 worker.** `native_http_test_results.json` and two browser checks need a separate Python environment and the
  pinned official schema and PDF files, which could not be fetched here.
- The preflight lists every stale file under `backend_evidence.stale_or_missing`; `manage.py doctor` shows
  `mysql_evidence_current_for_this_jar` and `native_evidence_current_for_this_jar`.

## What the tests cannot prove

- **The signed-in limit over real HTTP.** Reaching 1,000 signed-in sessions takes 1,000 password hashes. The Java suite proves the
  rule with small limits and the probe measures the 1,000-sign-up fill once, but no pass/fail HTTP suite asserts it.
- **A pending second-factor challenge under a flood**, and **a page-view flood together with a sign-in burst**, were not run.
- **The measurements are one machine on one day.** A shared virtual machine moves a lot (see above), the load generator shares the
  two cores with the server, nothing crosses a network, and TLS, Nginx and MySQL are absent. The numbers show where the starter
  profile bends and why. They do not predict how many people the production stack carries; only a measurement of that stack with a
  declared load can. The real number of request identities a browser visit uses was derived from the code (two for browsing,
  three for a visit that signs in), not measured with real browsers.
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
   consider moving password hashing off the request threads, a shared session store, and `limit_req` on the sign-in, sign-up and
   bootstrap paths.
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
cd startup_app && python3 build.py  # rebuild and unit suites; then: test_http.py, test_session_capacity.py, check_session_capacity_mutations.py
python3 startup_app/tools/load_probe.py --quick --output /tmp/probe.json   # a short capacity probe (loopback, synthetic)
```

## Owner note (Hinglish)

5.4.0 me session wali kamzori theek hui. Pehle 1,000 sessions ek hi pool me the aur har page view ek session leta tha, to ek
bot sirf 0.6 page view per second se poora pool bhar ke har naye visitor, sign-up aur sign-in ko 503 de sakta tha (jo pehle se
signed-in the unka kaam chalta rehta tha). Ab do alag table hain: 500 anonymous sessions (bhar jaye to sabse purana hat jata hai,
aur hata hua visitor page reload karte hi naya session le leta hai) aur 1,000 signed-in sessions (koi page view inhe kabhi khatam
nahi kar sakta). Agar signed-in table bhar jaye to naya sign-in 503 se pehle hi mana ho jata hai, password hash hone se pehle
aur account bane bina. Maine same machine par same probe se dono JAR naape: 1,100 page views par 5.3.1 me 101 ko 503 mila, 5.4.0
me sab 1,100 ko jawab mila. Sign-in/sign-up ka CPU cost dono me barabar nikla (paired runs). Jo khula chhoda hai woh bhi saaf likha
hai: bahut tez flood me slow anonymous visitor ko page reload karna pad sakta hai, request-limit table (2,048) ab bhi bhar sakti
hai (lagbhag 17 naye visitor/sec par), password hashing ab bhi request threads par hai, aur sirf 1,000 log ek saath signed-in
reh sakte hain. Ye "100,000 users" ka dava nahi hai. Approvals ab bhi 0/30 aur 0/12 hain, MySQL/native evidence is machine par
naya nahi ho saka, aur real Nginx yahan chala nahi, to use asli host par ek baar check karna hai. Ise "guidance" kahiye, "tax
advice" nahi.
