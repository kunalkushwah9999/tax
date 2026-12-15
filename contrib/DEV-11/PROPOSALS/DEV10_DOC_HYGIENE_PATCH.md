# Proposal for DEV-10 / Team Lead: Documentation Hygiene Patch

Protected root files (`README.md`, `HANDOFF.md`, `team/`) remain untouched per `R18`. Recommended edits for next maintainer sweep:

1. Replace references to *"nine developers"* across root `README.md` / `HANDOFF.md` / `team/README.md` with the current 11-track structure (`DEV-01..DEV-10` + `DEV-11` Neon).
2. Remove any legacy external Google Drive or cloud Docs share URLs from root or `team/` overview files.
3. Document updated contributor ownership (`SALEXEMP_FY2526`, `ASSEMBLER_FY2526`, `integration/engine`, `integration/platform`, `web`, `ops`, `docs/privacy`) and note `Q11-001` (JDK required on CI/release runner to execute `app/src/` Java suite).
