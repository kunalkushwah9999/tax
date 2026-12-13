# DEV-09 handoff after S2

State: S1 and S2 done and tested. S3 (CI), S4 (perf kit) and S5 (defect notes) are next; if this chat ends, another account continues from `qa/` as unzipped.

Next 3 steps:
1. S3: `.github/workflows/ci.yml` + `codeql.yml`, `qa/run_all_pack_tests.py`, a local workflow syntax check, `qa/FOUNDER_SETUP.md`. Use pinned action versions (check the latest with `git ls-remote --tags https://github.com/actions/checkout`).
2. S4: `qa/perf/` load generator (JDK `java.net.http`), 100,000-user seeder with a test-DB guard, `RUN_ON_ORACLE.md`.
3. S5: keep writing `qa/defects/` notes for every zip the founder attaches (`verify_delivery.py <zip> --notes notes.md`).

NEEDS_FOUNDER_INPUT: (a) delete `incoming-zips/` from the repo after the six zips are reviewed and change the sharing of the Drive file named in `qa/defects/2026-12-12_FOR_DEV-05.md`; (b) the Team Lead confirms or removes the four PROPOSED waivers in `qa/waivers.json`; (c) the lead decides the reading-level vocabulary (OFFICIAL_SUMMARY_READ).
Never edit `qa/namespaces.json` or `qa/waivers.json` from a delivery of another developer.
