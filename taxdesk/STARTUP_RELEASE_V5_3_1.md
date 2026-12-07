# TaxDesk 5.3.1 — visitors behind a proxy no longer share one limit; capacity baseline of the starter profile

> Superseded by 5.4.0 (18 November 2026): see STARTUP_RELEASE_V5_4_0.md. 5.4.0 fixes a weakness that this build had in its
> session table (anonymous page views and signed-in sessions shared one pool of 1,000, so a flood of page views locked out every
> new visitor) and re-measures the capacity of the starter profile. Nothing in this file about the client-address fix or the
> form guide changed. This file records 5.3.1 with its evidence and is kept for history.

Synthetic data only. 5.3.1 builds on 5.3.0 and changes **no tax logic**: the form guide (17 declarations, 37 rules, rule set
`ITR_FORM_APPLICABILITY_AY2026_27_V2`), the scope-versus-declaration check and every calculation are unchanged. Everything here
is guidance for preparing a draft. It is not tax advice, not a CA opinion, not an official determination and not a filing.
Independent approvals are unchanged and still **0/30** golden cases and **0/12** ITR-form reviewer cases.

5.3.1 (15 November 2026) supersedes 5.3.0 (11 November 2026; see `STARTUP_RELEASE_V5_3.md`). Everything below was re-run on the
5.3.1 JAR.

Runtime JAR: `startup_app/build/tax-platform-startup-5.3.1.jar`,
SHA-256 `e9c9ef81f0745b61623291d58ccdd72247cd9c7d8fa9bcef531f584bfa1eb112`.

## What changed in 5.3.1 (15 November 2026)

**Why this release exists.** Finding F34 in `findings_register.md` asks for measured capacity. A baseline of the starter profile
was measured with a new probe (`startup_app/tools/load_probe.py`), and the measurement found a real defect. Both are in this
release; the baseline is described in `startup_app/CAPACITY_BASELINE.md`.

**The defect (5.3.0 and every earlier build).** Behind a reverse proxy, which is how the shipped Nginx templates deploy the
application, every connection reaches the Java server from the proxy. The abuse limiters count by the connecting address:
30 sign-in or sign-up attempts per client address per 15 minutes, and 180 anonymous requests per minute. Behind the proxy that
address was always the proxy, so **the whole site shared one allowance**: after 30 sign-in or sign-up attempts by anyone within
15 minutes, everybody else was refused until the window passed (one person guessing passwords could block sign-up for every
visitor), and after 180 anonymous requests in a minute (a visitor's first call has no session yet) further new visitors were
refused. Measured on the 5.3.0 JAR with 45 sign-ups from 45 different visitors behind the proxy: 30 accepted, 15 refused. This is
a fairness and availability defect, not a way into anyone's account: the shared bucket was stricter, never looser.

**The fix.** A new class, `ClientAddress`, decides which address a request is counted under.

- **Trusted only behind the proxy.** The visitor's address is read from the `X-Real-IP` header only when the server was started
  with `--public-origin` (the TLS proxy deployment). Without that flag the header is never read, so a browser cannot pick its
  own bucket.
- **One header, one literal address.** Exactly one `X-Real-IP` header holding one IPv4 or IPv6 literal is accepted. A missing,
  repeated or malformed header falls back to the connecting address (behind the proxy: one shared bucket, as before, never a
  looser one). `X-Forwarded-For` and `Forwarded` are never read.
- **IPv6 by /64.** One subscriber normally holds a whole /64, so addresses are grouped by it; an IPv4-mapped IPv6 address counts
  as the IPv4 address it carries.
- **No lookups.** The address is parsed by hand. The JDK's own parser falls through to a DNS lookup for names that merely look
  like hexadecimal, so it is never called, and a test checks that the class never refers to a name resolver.
- **Nginx.** Both shipped templates (`startup_app/deploy/nginx.conf.example`, `release/templates/cloud/taxdesk-proxy.conf`) now
  contain `proxy_set_header X-Real-IP $remote_addr;`, which replaces whatever the browser sent. A release test fails if the
  generated config loses that line or the service unit loses `--public-origin`.
- **What the operator must keep true.** The Java listener binds `127.0.0.1` only and has no option to bind anything else, so
  only a process on the same machine can reach it. With `--public-origin` the server believes the header from whoever connects:
  never forward the Java port to a network. Behind a CDN or a second proxy, `$remote_addr` must be made the visitor's address
  (Nginx `real_ip_header` and `set_real_ip_from`), or all visitors of that CDN share a bucket again.
- **Known limit.** Many people behind one carrier-grade NAT or office address share that address's 30 attempts per 15 minutes.
  The limits are set in the code (`README.md`, "Configured local limits"); change them only with a rebuild and the full test run.

**The capacity baseline.** One 2-vCPU shared machine, loopback, synthetic accounts, a local-file store, no TLS, no Nginx, no
MySQL. Details and the sizing arithmetic are in `startup_app/CAPACITY_BASELINE.md`; the reports are in
`startup_app/evidence/v5_3_1/capacity/`.

| What | Measured |
|---|---|
| Sign-in and sign-up | 0.165 to 0.18 s of CPU each (PBKDF2, 600,000 iterations): about 11 to 12 per second on 2 cores |
| Static page and script | about 2,200 to 3,500 requests/s, load generator on the same machine |
| Public form guide (no account) | at least 500 requests/s, using about a quarter of a core |
| Saving a case (local store) | 22 ms of CPU with a small store, about 140 ms at 600 cases (a 1 MB file); one writer, so about 21 saves/s at 120 cases and about 7/s at 600 |
| Overload (4 workers and a queue of 64) | at 250 simultaneous clients, 38 to 47 % of requests were reset instead of answered |
| Sessions | 1,000 in memory for 30 minutes, and an anonymous page view takes one; new visitors get a 503 when they run out |

The same probe also found, and documents without changing, the limits the starter profile has by design: password hashing runs
on the four request threads, the local store copies its whole state on every read and write (an 8 MiB cap), the JDK server drops
idle keep-alive connections beyond 200, and the abuse-limiter tables hold 2,048 identities and fail closed. **This is not a
capacity claim for 100,000 users or for the production stack** (`measured_100000_user_capacity` stays `false`; every probe
report carries `claims` that are all `false`). The local store is a development and demo store; real users belong on the MySQL
concurrent profile behind Nginx, measured on the real host with a declared load. `CAPACITY_BASELINE.md` ends with the list of
what to do before real users and the list of what was not measured.

**Compared with 5.3.0.** The added code costs about 0.1 microseconds per request for an IPv4 visitor and 0.6 microseconds for an
IPv6 one (micro-measured). Run back to back on the same machine, twice each, 5.3.0 and 5.3.1 gave the same store-growth result
within the run-to-run noise (600 cases: median 801 and 685 ms against 394 and 440 ms; CPU per save 138 and 136 ms against 129
and 130 ms). On a shared virtual machine the same step varied between 173 and 852 ms across eight runs, so only paired runs on
one machine can be compared.

**Other.** Version 5.3.1 across the tooling and the evidence snapshot `startup_app/evidence/v5_3_1/`, which also records that the
new HTTP suite run against the 5.3.0 JAR fails 5 of its 8 groups (four because of the shared limit, one because it checks the new
version string): the proof that the tests can see the defect.

## Evidence for this build

All rows below were run against the 5.3.1 JAR above on a local-file profile with synthetic data, and are bound to it by hash in
`startup_app/build/*results.json`. `python3 -I startup_app/tools/release_preflight.py` re-checks the bindings (no engineering
issues). The pipeline ran in two parts, on 14 and 15 November 2026, because the first run was stopped when a working session
ended; the JAR was built once, before both parts, and not rebuilt afterwards. The interrupted compiled-defect suite and everything
after it were run again from the start.

| Check | Result |
|---|---|
| **New:** client-address unit groups (including 3,000 random IPv6 addresses in five spellings each) | 13 |
| **New:** compiled defects in the client-address rules, each detected by a behaviour assertion | 17 of 17 |
| **New:** client-address HTTP groups on two real servers, direct and behind `--public-origin` | 8 (5 of 8 fail on the 5.3.0 JAR) |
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

Run against the same 5.3.1 JAR after the checksum manifests were regenerated (the release tools refuse to render when any
shipped file differs from its manifest):

| Check | Result |
|---|---|
| Installable web layer generator (`release/test_release.py`; the proxy-header and `--public-origin` assertions are new) | 8 groups |
| Real TLS handshakes and operations tooling (`release/test_operations.py`) | 13 groups; actual TLS Java probes; no Android build, no cloud deployment |
| Generated site in real Chromium 153 with a service worker, desktop and 390 px (`release/test_browser.py`) | 14 checks, 0 JS errors; Nginx and Android not run |
| Delivery tooling (`test_manage.py`) | 14 groups |

**Clean extraction.** The candidate ZIP (SHA-256 `344c8100c8c1aa1765e010303f13e033d75d95f934b7c62ef832bd73b0bcd2ea`) was extracted into an empty directory with no
compiled classes and checked without any rebuild: manifest verification of 614 files, `manage.py doctor`
(`ready_to_run_synthetic_app` true; MySQL and native evidence reported not current), the engineering preflight (no issues),
privacy HTTP (13 groups, 1 expected skip), form-guide HTTP (13 groups), client-address HTTP (8 groups), release tool tests
(8 groups) and delivery tool tests (14 groups). The packaged launcher started and answered health (version 5.3.1), bootstrap and
the public form-guide catalog (17 questions, rule set `ITR_FORM_APPLICABILITY_AY2026_27_V2`, 6 official and 4 secondary sources,
11 open points, 0 reviewer cases approved). The shipped capacity probe ran in its quick mode from the extracted package against
the packaged JAR. `run.py --storage mysql` was **refused** while the MySQL evidence is stale, and `--allow-stale-backend-evidence`
got past that gate. The final ZIP differs from the tested candidate only in `final_delivery_checks.json`, this document and the
root checksum manifest (verified entry by entry when the ZIP was built).

Evidence files: `deployment_release_checks.json`, `operations_tool_checks.json` (both rewritten from these runs) and
`startup_app/evidence/v5_3_1/` (the 5.3.0 snapshot stays in `v5_3_0` for history). `privacy_release_checks.json` still records
5.1.0 and says so in an `evidence_status` block.

## Not re-run for this build

- **A real Nginx.** No Nginx is installed here. The template change is checked as text by a release test, and the HTTP suite
  plays the proxy's part by sending the header over loopback to a server started with `--public-origin`. That the real Nginx
  sets the header as written is not shown by any test; check it once on the real host (send a request with a forged
  `X-Real-IP` and confirm that the application counts the real address).
- **MySQL profile.** 15 evidence files (`*mysql*`, restore and concurrent-writer suites) still describe the 5.1.0 JAR
  (`2149851f…`). There is no MySQL server here. `ClientAddress` runs before any storage call and does not touch storage, but
  that is reasoning, not evidence. To refresh it, run `startup_app/test_mysql.py` with a disposable MySQL server and JDBC jar as
  described in `startup_app/CONCURRENT_STORAGE.md`.
- **Native ITR-1 worker.** `native_http_test_results.json` and two browser checks need a separate Python environment and the
  pinned official schema and PDF files, which could not be fetched here.
- The preflight lists every stale file under `backend_evidence.stale_or_missing`; `manage.py doctor` shows
  `mysql_evidence_current_for_this_jar` and `native_evidence_current_for_this_jar`.

## What the tests cannot prove

- **The measurements are one machine on one day.** A shared virtual machine moves a lot (see above), the load generator shares the
  two cores with the server, nothing crosses a network, and TLS, Nginx and MySQL are absent. The numbers show where the starter
  profile bends and why. They do not predict how many people the production stack carries; only a measurement of that stack with a
  declared load can.
- **The proxy assumption is a deployment duty, not a check the server makes.** The tests prove that the server counts what the
  header says and ignores it otherwise. They cannot prove that an operator's proxy sets it, or that the Java port stays private.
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
   consider moving password hashing off the request threads, `limit_req` on the sign-in, sign-up and bootstrap paths, and not
   spending a session slot on anonymous page views.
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
cd startup_app && python3 build.py  # rebuild and unit suites; then: test_http.py, test_client_address.py, check_client_address_mutations.py
python3 startup_app/tools/load_probe.py --quick --output /tmp/probe.json   # a short capacity probe (loopback, synthetic)
```

## Owner note (Hinglish)

5.3.1 me capacity naapte waqt ek asli bug mila aur theek hua: Nginx ke peeche saare visitors server ko ek hi address se
dikhte the, isliye "30 login/sign-up per 15 minute" poori site ke liye ek hi limit ban jati thi (45 alag visitors me se sirf
30 sign-up hue, 15 mana). Ab server `X-Real-IP` header se visitor pehchanta hai, lekin sirf jab `--public-origin` se chalu ho
aur Nginx ne header khud lagaya ho (dono Nginx templates me ab lagaya hua hai, aur release test check karta hai ki woh line na
hate). Galat ya dohra header aaye to purana, zyada sakht shared bucket hi lagta hai. Capacity ka jo number mila woh sirf chhote
starter profile ka hai (ek 2-core machine, local file store): 11-12 login/sec, ek save 22 ms se 140 ms tak (store badhne par),
aur bhaari load me 38-47% requests reset. Ye "100,000 users" ka dava nahi hai, aur asli users ke liye MySQL + Nginx wali profile
ko asli machine par naapna baaki hai. Approvals ab bhi 0/30 aur 0/12 hain, MySQL/native evidence is machine par naya nahi ho
saka, aur real Nginx yahan chala nahi, to use asli host par ek baar check karna hai. Ise "guidance" kahiye, "tax advice" nahi.
