# Evidence snapshot for 5.3.0

> Superseded by `../v5_3_1` (15 November 2026). This folder describes the 5.3.0 JAR and is kept for history.

Copied from `startup_app/build` and the browser run after the final 5.3.0 build (JAR SHA-256
`407f8329c050c827765259a6b5e2507ef854f7d85228c60e10d41e2814ab38fe`). These files describe the 5.3.0 JAR on a local-file
profile with synthetic data. `release_preflight_results.json` is the preflight output for the same state.
5.3.0 added the comparison between a draft's ITR scope answers and its form declarations and was re-run in full (build, every
unit and HTTP suite, the differential test against the independent Python verifier, all compiled-defect suites, the real
Chromium run and the preflight), so these files replace the 5.2.1 snapshot in `../v5_2_1`, which is kept for history.

Compared with `../v5_2_1` this folder also holds the three compiled-defect results that the 5.2.1 snapshot left out
(`mutation_results.json`, `self_service_mutation_results.json`, `operations_mutation_results.json`).

NOT in this folder: MySQL and native-worker evidence. Those files in `startup_app/build` still describe the 5.1.0 JAR and the
preflight reports them as stale (`backend_evidence.stale_or_missing`). The 5.1.0 originals are in `../v5`.

`form-guide-*.png` are screenshots of the guide from the real Chromium run (desktop case tab, mobile case tab, mobile public
section, and the new notice that appears when a scope answer contradicts a saved declaration). They show synthetic answers
only. This is engineering evidence, not tax approval or an accessibility audit.
