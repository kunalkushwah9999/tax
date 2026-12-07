# Evidence snapshot for 5.4.0

Copied from `startup_app/build` and the browser run after the final 5.4.0 build (JAR SHA-256
`e55481b2df1cbda86c77d43868e9841896d7878f7ae202e68123f08dcce2027f`). These files describe the 5.4.0 JAR on a local-file
profile with synthetic data. `release_preflight_results.json` is the preflight output for the same state (no engineering
issues; the 15 MySQL and native-worker files are still reported stale).

5.4.0 splits the in-memory session table of the starter profile in two: **500 anonymous sessions** (page views, cancelled
sign-ins, pending second-factor challenges), of which the oldest is dropped when a newer visitor arrives, and **1,000 signed-in
sessions**, which page views can never end. A sign-in that would exceed the signed-in limit is refused with 503
`SESSION_CAPACITY` before the password is hashed and before an account is created. In 5.3.1 all sessions shared one limit of
1,000, so a single address making about 0.6 page views a second could fill the table and every new visitor got 503. The code
change is confined to `Server.java` (issuing and limiting sessions), two messages in `app.js` and the version strings; it touches
the session lifecycle, so every unit and HTTP suite, the differential test against the independent Python verifier, all
compiled-defect suites, the real Chromium run and the preflight were re-run on the final JAR. These files replace the 5.3.1
snapshot in `../v5_3_1`, which is kept for history.

Three new result files belong to this release: `session_capacity_unit_test_results.json` (6 groups, small injected limits),
`session_capacity_mutation_results.json` (19 compiled defects, each caught by a behaviour assertion) and
`session_capacity_local_http_test_results.json` (5 real-HTTP groups on a real server with the shipped limits: a crowd of 1,100
page views, then exactly the newest 500 sessions are kept and nobody who was signed in loses a session).
`session_capacity_http_suite_against_5_3_1.json` and `.txt` record the same 5 HTTP groups run against the 5.3.1 JAR: 4 fail
(everyone beyond the 1,000th gets 503; 997 old sessions are kept instead of the newest 500; a dropped page cannot be told to
reload because nothing is dropped; the version string differs). That is the evidence that the tests can see the defect. The
signed-in limit itself is proved by the Java suite with small limits, not over HTTP: reaching 1,000 signed-in sessions takes
1,000 password hashes, which `capacity/5_4_0_final_jar_default_heap.json` measures (`signed_in_fill`) but no pass/fail suite
asserts.

The test pipeline ran on 18 November 2026 in foreground chunks (build, HTTP suites, compiled-defect suites in two groups, browser
run and preflight). The JAR was built once, before all of them, and was not rebuilt afterwards. Every result that names a JAR
carries the same hash, and the preflight re-checks that binding. The capacity measurements and the paired comparison were made
afterwards on the same JAR with no source change.

`capacity/` holds the load-probe reports behind `CAPACITY_BASELINE.md`; see `capacity/README.md`. They are measurements of one
small shared machine over loopback, not a production or 100,000-user claim (`claims` is all `false` in every report).

NOT in this folder: MySQL and native-worker evidence. Those files in `startup_app/build` still describe the 5.1.0 JAR and the
preflight reports them as stale (`backend_evidence.stale_or_missing`). The 5.1.0 originals are in `../v5`.

Not proved by anything here: that a pending second-factor challenge is dropped like any other anonymous session when a flood
arrives (it is counted as anonymous in the code; no test of its own); that two sign-ups racing for the last signed-in slot never
leave an account behind for the loser (the loser can get 503 after the account was created; the Java suite proves exactly one is
admitted); the real Nginx header setting, TLS, a real network, MySQL and the native worker.

`form-guide-*.png` are screenshots from the real Chromium run (desktop case tab, mobile case tab, mobile public section, and
the notice that appears when a scope answer contradicts a saved declaration). They show synthetic answers only. This is
engineering evidence, not tax approval, a security audit or an accessibility audit.
