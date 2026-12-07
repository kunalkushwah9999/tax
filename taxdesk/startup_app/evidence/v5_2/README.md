# Evidence snapshot for 5.2.0

Copied from `startup_app/build` and the browser run after the final 5.2.0 build (JAR SHA-256
`a1615a1fb70c1e2285a050ca739c1945e2b60fd8d4204e5558985573f516cf81`). These files describe the 5.2.0 JAR on a local-file
profile with synthetic data. `release_preflight_results.json` is the preflight output for the same state.

NOT in this folder: MySQL and native-worker evidence. Those files in `startup_app/build` still describe the 5.1.0 JAR and the
preflight reports them as stale (`backend_evidence.stale_or_missing`). The 5.1.0 originals are in `../v5`.

`form-guide-*.png` are screenshots of the new guide from the real Chromium run (desktop case tab, mobile case tab, mobile public
section). They show synthetic answers only. This is engineering evidence, not tax approval or an accessibility audit.

Superseded by `../v5_2_1` (5.2.1, 10 Nov 2026). Kept for history; the rules in this snapshot include a wrong ITR-4 section 194N bar that 5.2.1 removed.
