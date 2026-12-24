# Route Coverage Matrix (`docs/testing/browser/ROUTE_COVERAGE_MATRIX.md`)

**Date:** `2026-12-24`  
**Total Executed in Phase 33:** `48` route checks across `3` apps (`32` AutoCA + `13` Slice 1 + `3` Sealed `8788`), **`48/48` matching expected status**.

## 1. AutoCA (`8795` / isolated temp) — `32/32 PASS`
| Route / URL | Expected | Actual | Result | Notes |
|---|---:|---:|---|---|
| `GET /`, `/?unknown=1#badtab`, refresh `/` | `200` | `200` | `PASS` | `text/html`, zero external resources |
| `GET /health`, `/ready`, `/metrics` | `200` | `200` | `PASS` | JSON health/ready, zero-PII Prometheus metrics |
| `GET /robots.txt`, `/sitemap.xml`, `/manifest.webmanifest`, `/icon.svg` | `200` | `200` | `PASS` | Draft-safe `noindex`, PWA manifest & SVG icon |
| `GET /styles/app.css`, `/src/app.js` | `200` | `200` | `PASS` | Same-origin ES modules |
| `GET /nonexistent-page-xyz`, `/../../etc/passwd` | `404` | `404` | `PASS` | Traversal blocked |
| `GET /api/v2/auth/me`, `/returns`, `/losses` (anon) | `200` | `200` | `PASS` | Demo/unauthenticated local mode (`authenticated: false`, `LOCAL_DEMO` / `DEMO_PUBLIC`, zero tenant data) |
| `GET /api/v2/clients`, `/tasks`, `/firm/dashboard`, `/audit/verify` (anon) | `401` | `401` | `PASS` | Protected tenant routes fail closed |
| `GET /api/v2/presets`, `/stats`, `/rules/catalog`, `/verifier/metrics`, `/complex/demo`, `/advisor/demo`, `/compliance/calendar`, `/gst/demo`, `/import/demos` | `200` | `200` | `PASS` | Public draft/demo metadata |

*Note: All `60` `/api/v2/` backend routes are additionally covered by `autoca/tests/test_authz_matrix_autoca.py` (inside `122/122` unit tests). Unexecuted as direct browser-bar GETs: `POST/PUT/PATCH/DELETE` API mutations without UI forms (covered via UI flows & API tests).*

## 2. Slice 1 Workbench (`8790` / isolated temp) — `13/13 PASS`
| Route / URL | Expected | Actual | Result | Notes |
|---|---:|---:|---|---|
| `GET /`, `/health`, `/ready`, `/api/v1/pricing/current` | `200` | `200` | `PASS` | Zero external resources |
| `GET /api/v1/me`, `/returns`, `/clients`, `/ops/metrics`, `/ops/pricing-versions`, `/audit-events/verify` (anon) | `401` | `401` | `PASS` | `application/problem+json` |
| `GET /nonexistent-route` | `401` | `401` | `PASS` | Intentional fail-closed AuthZ gate before route dispatch |
| `GET /../../etc/passwd` | `404` | `404` | `PASS` | Static traversal guard |

## 3. Sealed Java `5.5.0` (`8788`, read-only) — `3/3 PASS`
| Route / URL | Expected | Actual | Result | Notes |
|---|---:|---:|---|---|
| `GET /` (`HEAD /` -> `405`) | `200` | `200` | `PASS` | Protected baseline UI |
| `GET /account-deletion` | `200` | `200` | `PASS` | Direct link loads cleanly |
| `GET /nonexistent-p33` | `404` | `404` | `PASS` | Clean error response |

## 4. Not Directly Navigated in Browser Bar
- Authenticated deep-links by raw ID (`/api/v2/returns/{id}`, `/api/v1/returns/{id}`) were exercised through UI flows and `fetch()` probes (`404`/`403` isolation), not standalone URL bookmarks (both apps are single-page tab workspaces without client-side History API sub-routes).
