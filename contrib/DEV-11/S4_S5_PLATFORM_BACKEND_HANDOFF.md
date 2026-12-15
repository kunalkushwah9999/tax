# S4/S5 Handoff - Platform HTTP API & Persistence (`DEV-11`)

## Entrypoints for S6 Web UI & S8 End-to-End Browser Verification

- **HTTP + Same-Origin Static Server:**
  `python -I -B integration/platform/server.py --host 127.0.0.1 --port 8790`
  Serves `/api/v1/*`, `/health`, `/ready` AND static `web/` assets on `/` (`/styles/*`, `/src/*`, `/messages/*`, `/favicon.ico`) with strict same-origin CSP (`default-src 'self'; script-src 'self'; style-src 'self'`).
- **Key Contracts Used by `web/`:**
  - Anonymous quick calculator: `POST /api/v1/compute` with `{"ici": <RETURN_INPUT_V1 or ICI>, "include_workings": true}` -> returns OpenAPI `ComputeResult` whose final pack in `packs[]` (`ASSEMBLER_FY2526`) provides `by_regime`, `comparison` (with R16 `recommendation_suppressed`), `open_questions` (`ADR-011`), `workings`, `warnings`, `scope_blocked`, and `pack_manifest`.
  - Authenticated wizard & workbench: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET/POST /api/v1/consents`, `POST /api/v1/returns`, `GET/PUT /api/v1/returns/{id}/income-inputs` (`If-Match`), `POST /api/v1/returns/{id}/compute` (`Idempotency-Key`), `GET /api/v1/returns/{id}/results`, `POST /api/v1/me/export-requests`, `POST /api/v1/me/erasure-requests`.

## Next Milestone

Start `S6`: build vanilla ES module web UI under `web/` (`index.html`, `styles/`, `src/`, `messages/en.json`, `messages/hi.json`) covering `SC01..SC09`, strict CSP, permanent DRAFT disclaimer, Indian rupee comma grouping (`12,34,567.00`), bilingual `en`/`hi` switching, keyboard/focus accessibility, and static/unit/mutation tests.
