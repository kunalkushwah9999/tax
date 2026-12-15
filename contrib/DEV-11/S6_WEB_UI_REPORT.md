# S6 Report - Vanilla ES Module Web UI (`web/`, `DEV-11`)

Date: 2026-12-15   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed).

## 1. Deliverables Built (`web/`, `15` manifest files + `MANIFEST.sha256`)

1. **`index.html` & `styles/main.css`:**
   - Strict CSP meta (`default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'`), zero inline `<script>` / `<style>` / `style=` / `on*=` attributes, zero external hosts.
   - Skip-to-content landmark, `:focus-visible` keyboard ring, `360px`+ responsive grid (`min(100%, 260px)`), permanent `DRAFT` disclaimer banner, `<noscript>` fallback, and static `SC04` plan summary readable without JS.
2. **Vanilla ES Modules (`web/src/`):**
   - `format.js`: Pure string Indian rupee grouping (`formatInr`, e.g. `Rs 12,34,567.00`) + BigInt paise summation (`zero float math`).
   - `i18n.js`, `messages/en.json`, `messages/hi.json`: Same-origin EN / HI (`status: "DRAFT_TRANSLATION"`) live switcher with exact key parity.
   - `api.js`: Same-origin REST client attaching `Bearer` token, `Idempotency-Key`, `If-Match`, and structured RFC 9457 error handling.
   - `payload.js`: `RETURN_INPUT_V1` builder + client-side R16 belated banned-phrase guard (`sanitizeSummaryLineForTimeliness`).
   - `render.js` & `main.js`: XSS-safe DOM rendering (`textContent` only) for `SC01` anonymous calculator + quick presets, `SC02` side-by-side comparison, `SC03` registration/login/TOTP, `SC05` full wizard (multi-employer salary, HRA, PT, NPS, house property, incomplete deductions `G30` mode, screening toggles), `SC06` workings/warnings/`ADR-011` open questions/pinned hashes, `SC08` DPDP Privacy Centre + audit hash-chain verify, and `SC09` calm `SCOPE_BLOCKED` panel.
3. **Tests & Mutations (`web/tests/`):**
   - `test_web.py`: Static CSP/XSS/float/i18n/R16 hygiene checks + same-origin HTTP asset serving & path traversal defense against `integration/platform/`.
   - `check_mutations.py`: `22` targeted HTML/CSS/JS/i18n mutants.

## 2. Verification Results

| Check | Command | Result |
|---|---|---|
| `web/` manifest | `python -I -B web/make_manifest.py --check` | `manifest OK: 15 file(s)` |
| `web/` static & HTTP tests | `python -I -B -m unittest discover -s web/tests -p "test*.py"` | `2` tests OK (`0.046s`) |
| `web/` mutation check | `python -I -B web/tests/check_mutations.py` | `mutants planted: 22, killed: 22` |
| Security & hygiene scan | `python -I -B integration/scan_repo.py web` | `scan_repo: CLEAN (0 findings)` |
| Seal check | `git rev-parse "HEAD^{tree}:taxdesk"` | `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact |

## 3. What I Did NOT Do

- Did not execute live headless browser clicking/visual verification in this step — that runs end-to-end against the full live server in `S8` (next after `S7`).
- Did not send Hindi copy for human statutory translation review (`hi.json` stays marked `DRAFT_TRANSLATION`).
