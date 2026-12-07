# Evidence snapshot for 5.2.1

> Superseded by `../v5_3_0` (11 November 2026). This folder is kept for history; it describes the 5.2.1 JAR only.

Copied from `startup_app/build` and the browser run after the final 5.2.1 build (JAR SHA-256
`7dd67df7b3d3b2ad8a97be77e4f64263f4ff9bcd879777d2ef76cd33c63a9893`). These files describe the 5.2.1 JAR on a local-file
profile with synthetic data. `release_preflight_results.json` is the preflight output for the same state.
5.2.1 changed the form guide's rules (one wrong rule removed, six official sources added) and was re-run in full, so these
files replace the 5.2.0 snapshot in `../v5_2`, which is kept for history.

NOT in this folder: MySQL and native-worker evidence. Those files in `startup_app/build` still describe the 5.1.0 JAR and the
preflight reports them as stale (`backend_evidence.stale_or_missing`). The 5.1.0 originals are in `../v5`.

`form-guide-*.png` are screenshots of the guide from the real Chromium run (desktop case tab, mobile case tab, mobile public
section). They show synthetic answers only. This is engineering evidence, not tax approval or an accessibility audit.
