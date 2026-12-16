# GAPS - Team Docs (`team/`)

| ID | Severity | Description | Impact | Next Step |
|---|---|---|---|---|
| `G-TM-01` | **M** | Root `README.md`, `HANDOFF.md`, `INTEGRATION_LOG.md`, and `team/README.md` remain unpatched in working tree until founder/Team Lead applies `team/DOC_HYGIENE.patch`. | Stale Drive / 9-dev wording stays live on `main` until patch application. | Founder or Team Lead runs `patch -p0 -i team/DOC_HYGIENE.patch` during `Z3` merge. |
| `G-TM-02` | **M** | `ADR-014` revisit thresholds (`0.5% SQLITE_BUSY`, `300 ms` Oracle VM compute p95) are operational decision triggers, not empirically calibrated breakpoints on Oracle Ampere A1. | Stage B trigger thresholds may be tuned after initial VM telemetry. | Founder updates thresholds after `ops/loadtest` runs on real Oracle VM. |
| `G-TM-03` | **L** | `DOC_HYGIENE.patch` targets exact `8dc64dd` / `8af498c` / `220c374` line content; later edits to `INTEGRATION_LOG.md` or `README.md` on `main` would require trivial offset/hunk refresh. | Patch merge could need 3-way rebase if root files change before `Z3` lands. | Re-run `patch --dry-run -p0` at merge time. |
