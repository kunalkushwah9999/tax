# SPEC - Team Governance Docs & Unified Hygiene Patch (`team/`)

Status: **DRAFT_UNAPPROVED** (`DEV-10` Stage A governance deliverables).

## Deliverables

1. `team/DOC_HYGIENE.patch`: Unified diff (`patch -p0`) updating `README.md`, `HANDOFF.md`, `team/README.md`, and `INTEGRATION_LOG.md` to:
   - Remove all Google Drive (`AI-DEVELOPMENT-TEAM`, `on Drive`, `to Drive`, `through Drive`) and stale `nine developers` / `DEV-01 ... DEV-09` references.
   - Document the active 11-developer workflow (`DEV-01..DEV-10` reproducible zips + `DEV-11` branch `neon/work`), automated delivery gate (`qa/verify_delivery.py`, `scan_repo.py`), Team Lead review, and founder-only `main` pushes.
   - Leave original protected root files (`README.md`, `HANDOFF.md`, `INTEGRATION_LOG.md`) and `team/README.md` unedited on disk until the Team Lead / founder applies the patch.
2. `team/ADR-014_stack-decision.md`: Formal Architecture Decision Record adopting Python stdlib + SQLite WAL + vanilla JS web for Stage A, deferring Java + MySQL 8 to Stage B, naming Founder as Owner, enumerating single-process/SQLite-lock/no-horizontal-scale risks, and setting explicit measurement-based revisit triggers.
3. `team/verify_team_docs.py`, `team/test_team_docs.py`, `team/check_mutations.py`, `team/make_manifest.py`, `team/MANIFEST.sha256`.
