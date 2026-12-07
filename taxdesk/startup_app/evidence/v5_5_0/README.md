# Evidence snapshot for 5.5.0

Copied from `startup_app/build` and the browser run after the final 5.5.0 build (JAR SHA-256
`37ce6c3f4effe80876635795fdd81531596489dfb866de54ebb936f170c18c31`). These files describe the 5.5.0 JAR on a local-file
profile with synthetic data. `release_preflight_results.json` is the preflight output for the same state (no engineering
issues; the 15 MySQL and native-worker files are still reported stale).

5.5.0 changes no tax logic. It replaces the two fail-closed request-limit maps of 5.4.0 (2,048 identities each; the sign-in map
was shared by the per-address, per-user-name and deletion-receipt counters) with four tables that evict the identity remembered
longest instead of refusing a newcomer (page requests 8,192; sign-in per address 16,384; sign-in per user name 16,384; receipt
checks 4,096), adds a numbers-only availability line to the server log, and declares an inline page icon so that browsers stop
asking for `/favicon.ico`. The code change is in `RequestLimiter.java` and `Availability.java` (both new), `Server.java`, the two
pages and the version strings. It sits on the request path of every endpoint, so every unit and HTTP suite, the differential test
against the independent Python verifier, all compiled-defect suites, the real Chromium run and the preflight were re-run on the
final JAR. These files replace the 5.4.0 snapshot in `../v5_4_0`, which is kept for history.

Result files that belong to this release: `request_limit_unit_test_results.json` (22 groups),
`request_limit_mutation_results.json` (67 compiled defects, each caught by a behaviour assertion: 19 in the limiter, 15 in the
availability line, 33 in how the server uses them) and `request_limit_local_http_test_results.json` (8 real-HTTP groups on a real
server process with the shipped sizes: more addresses than the old tables held, the allowances per identity, the user-name table,
receipt checks, the limits line and the last line written when the server is stopped).

- `request_limit_http_suite_three_consecutive_runs.txt`: the final `test_request_limits.py` (SHA-256 `e44c1b82cf0edba38f9ce16f78bea084ddc35e6a8ceee458a091a4dc81a2503f`) against the 5.5.0 JAR, three runs
  in a row, each OK (about 2 minutes each). Between run 6 and run 7 the machine was restarted; run 7 had been interrupted
  inside group 8 and had written no result, so it was repeated from its start (the file says so). The result file stored by
  the suite is byte-identical after all three runs and holds no run time.
- `request_limit_http_suite_first_run_of_final_file.txt`: **the first run of that file failed in group 8.** The expectation in the
  test was wrong, not the server: on the shared server the earlier groups had left the receipt table and the anonymous-session table
  full, so the one new address in group 8 also pushed out one receipt identity and one anonymous session, and the line written at
  shutdown correctly said so. The test was corrected and ran clean three times in a row afterwards. It is kept because a first run that
  fails for the test's own reason is part of how far the suite can be trusted. A second thing in the test was found only
  later, by extracting the finished package into an empty folder and running everything there: the result file the suite
  stores contained the run time (`seconds`), so running the suite inside the extracted package changed a file that
  `manage.py verify` protects and the verification failed afterwards. The field was removed (the time is printed, not
  stored), and the three runs named above are of that final file; the package was rebuilt after it.
- `request_limit_http_suite_against_5_4_0.json` and `.txt`: the same 8 groups run against the **5.4.0 JAR** (a scratch copy of
  the project in which that JAR carries the 5.5.0 file name). All 8 fail: group 1 (more addresses than the old page table held)
  because of the weakness itself; group 6 because 5.4.0 writes no limits line; the other six (2, 3, 4, 5, 7, 8) because the flood
  in group 1 left the 5.4.0 table refusing everybody, so even their first page view got 429 (the groups share one server). This shows
  that the suite can see the weakness; it is not eight independent detections. The independent before/after proof of each weakness
  is in `capacity/` (fresh server per scenario).
- `favicon_requests.json`, `favicon_check.py`, `favicon_rendered_128_32_16px.png`: what a real Chromium 153 asked a throw-away
  loopback server for when loading the two pages of each JAR (`/favicon.ico` on the 5.4.0 pages, not on the 5.5.0 pages), the
  script, and the inline icon rendered at three sizes. One browser, one run; how the icon looks in a real tab was not checked.

Pipeline dates. The JAR was built once, on 20 November 2026, with the Java unit suites right after it. The HTTP suites and the
compiled-defect suites ran on 21 November. The real Chromium run, the preflight, the capacity probe and the paired comparison ran on 22 November.
The last three runs of the request-limit HTTP suite (and its comparison run against the 5.4.0 JAR) ran on 24 and 25 November,
after the stored result file no longer held a run time. The JAR was not rebuilt. Only Python tooling changed after the
build (`test_request_limits.py`, `tools/load_probe.py`, `tools/release_preflight.py`) and documents; no Java source and no web
resource. Every result that names a JAR carries the same hash, and the preflight re-checks that binding.

`capacity/` holds the load-probe reports behind `CAPACITY_BASELINE.md`; see `capacity/README.md`. They are measurements of one
small shared machine over loopback, not a production or 100,000-user claim (`claims` is all `false` in every report).

NOT in this folder: MySQL and native-worker evidence. Those files in `startup_app/build` still describe the 5.1.0 JAR and the
preflight reports them as stale (`backend_evidence.stale_or_missing`). The 5.1.0 originals are in `../v5`.

Not proved by anything here: that a pending second-factor challenge is dropped like any other anonymous session when a flood
arrives (it is counted as anonymous in the code; no test of its own), nor a page-view flood together with a sign-in burst; that
two sign-ups racing for the last signed-in slot never leave an account behind for the loser (the loser can get 503 after the
account was created; the Java suite proves exactly one is admitted); how many extra password guesses a real crowd could buy by
flushing the user-name table (the arithmetic is in `CAPACITY_BASELINE.md`; no security test was run, and hashing speed bounds it
either way); that the sizes of the four tables fit real traffic (they come from arithmetic); the availability line behind a
real log shipper (it is written to standard output; nothing here reads it from a service manager); the real Nginx header setting,
TLS, a real network, MySQL and the native worker.

`form-guide-*.png` are screenshots from the real Chromium run (desktop case tab, mobile case tab, mobile public section, and the
notice that appears when a scope answer contradicts a saved declaration); they are byte-for-byte identical to the 5.4.0 ones
(compared with `cmp`), as expected from a release that changes no page content. `desktop.png`, `mobile.png`, `capital-*.png`, `security-*.png` and
`notices-mobile.png` are the other screenshots the same run takes (workspace, capital working, account security and notices, at
1440 px and 390 px). They show synthetic answers only. This is engineering evidence, not tax approval, a security audit or an
accessibility audit.
