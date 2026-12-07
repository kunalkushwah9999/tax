# Evidence snapshot for 5.3.1

> Superseded by the 5.4.0 snapshot in `../v5_4_0`; kept for history.

Copied from `startup_app/build` and the browser run after the final 5.3.1 build (JAR SHA-256
`e9c9ef81f0745b61623291d58ccdd72247cd9c7d8fa9bcef531f584bfa1eb112`). These files describe the 5.3.1 JAR on a local-file
profile with synthetic data. `release_preflight_results.json` is the preflight output for the same state (no engineering
issues; the 15 MySQL and native-worker files are still reported stale).

5.3.1 added `ClientAddress` (visitors behind a trusted reverse proxy are told apart by `X-Real-IP`), a capacity probe
(`startup_app/tools/load_probe.py`) and a measured baseline of the starter profile (`startup_app/CAPACITY_BASELINE.md`). The code
change is small and touches the abuse limiters, so every unit and HTTP suite, the differential test against the independent
Python verifier, all compiled-defect suites, the real Chromium run and the preflight were re-run on the final JAR. These files
replace the 5.3.0 snapshot in `../v5_3_0`, which is kept for history.

Three new result files belong to this release: `client_address_unit_test_results.json` (13 groups),
`client_address_mutation_results.json` (17 compiled defects, each caught by a behaviour assertion) and
`client_address_local_http_test_results.json` (8 real-HTTP groups on two real servers, direct and behind `--public-origin`).
`client_address_http_suite_against_5_3_0.json` and `.txt` record the same 8 HTTP groups run against the 5.3.0 JAR: 5 fail
(four because all visitors behind the proxy share one limit, one because it checks the new version string). That is the
evidence that the tests can see the defect.

The test pipeline ran in two parts, on 14 and 15 November 2026, because the first run was stopped when a working session ended.
The JAR was built once, before both parts, and was not rebuilt afterwards. The suites that had already finished were not
repeated; the interrupted compiled-defect suite and everything after it were run again from the start. Every result that names a JAR
carries the same hash, and the preflight re-checks that binding.

`capacity/` holds the load-probe reports behind `CAPACITY_BASELINE.md`; see `capacity/README.md`. They are measurements of one
small shared machine over loopback, not a production or 100,000-user claim (`claims` is all `false` in every report).

NOT in this folder: MySQL and native-worker evidence. Those files in `startup_app/build` still describe the 5.1.0 JAR and the
preflight reports them as stale (`backend_evidence.stale_or_missing`). The 5.1.0 originals are in `../v5`.

`form-guide-*.png` are screenshots from the real Chromium run (desktop case tab, mobile case tab, mobile public section, and
the notice that appears when a scope answer contradicts a saved declaration). They show synthetic answers only. This is
engineering evidence, not tax approval, a security audit or an accessibility audit.
