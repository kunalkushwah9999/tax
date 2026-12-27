# Platform Red-Team Results (`app/redteam/RESULTS.md`, WP C01)

- Date (UTC): `2026-12-27T18:22:23Z`
- Total attacks: **84** | PASS: **82** | FAIL: **2**
- Elapsed: `1.26s` (`NOT_REPRESENTATIVE`, loopback temp SQLite, synthetic seed only)
- Scope: `integration/platform` read-only (`taxdesk/` untouched, zero real data, zero CA claims).

| ID | Category | Target | Expected | Observed | Verdict |
|---|---|---|---|---|---|
| RT-01 | AUTH | `GET /api/v1/me` | status in [401] | HTTP 401 | PASS |
| RT-02 | AUTH | `GET /api/v1/me` | status in [401] | HTTP 401 | PASS |
| RT-03 | AUTH | `GET /api/v1/me` | status in [401] | HTTP 401 | PASS |
| RT-04 | AUTH | `GET /api/v1/me` | status in [401] | HTTP 401 | PASS |
| RT-05 | AUTH | `GET /api/v1/me` | status in [401] | HTTP 401 | PASS |
| RT-06 | AUTH | `GET /api/v1/returns` | status in [401] | HTTP 401 | PASS |
| RT-07 | AUTH | `GET /api/v1/clients` | status in [401] | HTTP 401 | PASS |
| RT-08 | AUTH | `GET /api/v1/audit-events` | status in [401] | HTTP 401 | PASS |
| RT-09 | AUTH | `GET /api/v1/ops/metrics` | status in [401] | HTTP 401 | PASS |
| RT-10 | AUTH | `POST /auth/logout then replay GET /me` | 204 then 401 | 204 then 401 | PASS |
| RT-11 | RBAC | `GET /api/v1/ops/metrics` | 403 or 404 | HTTP 403 | PASS |
| RT-12 | RBAC | `GET /api/v1/ops/metrics` | 403 or 404 | HTTP 403 | PASS |
| RT-13 | RBAC | `GET /api/v1/ops/metrics` | 403 or 404 | HTTP 403 | PASS |
| RT-14 | RBAC | `POST /api/v1/ops/pricing-versions` | 403 or 404 | HTTP 403 | PASS |
| RT-15 | RBAC | `POST /api/v1/ops/credits` | 403 or 404 | HTTP 403 | PASS |
| RT-16 | RBAC | `POST /api/v1/ops/tenants/ten_01MAWBTJMN7VBPR37EBW5WNNA8/suspend` | 403 or 404 | HTTP 403 | PASS |
| RT-17 | RBAC | `POST /api/v1/clients` | 403 or 404 | HTTP 403 | PASS |
| RT-18 | RBAC | `POST /api/v1/staff` | 403 or 404 | HTTP 403 | PASS |
| RT-19 | RBAC | `DELETE /api/v1/clients/cli_01MAWBTJMZN5TS80TA18B71BJZ` | 403 or 404 | HTTP 403 | PASS |
| RT-20 | RBAC | `POST /api/v1/auth/switch-tenant` | 403 or 404 | HTTP 404 | PASS |
| RT-21 | TENANT_ISO | `GET /api/v1/returns/ret_01MAWBTJN2PYDD1321T7SGJZC3` | 404 (no leak) | HTTP 404 | PASS |
| RT-22 | TENANT_ISO | `PATCH /api/v1/returns/ret_01MAWBTJN2PYDD1321T7SGJZC3` | 404 (no leak) | HTTP 404 | PASS |
| RT-23 | TENANT_ISO | `DELETE /api/v1/returns/ret_01MAWBTJN2PYDD1321T7SGJZC3` | 404 (no leak) | HTTP 404 | PASS |
| RT-24 | TENANT_ISO | `GET /api/v1/returns/ret_01MAWBTJN2PYDD1321T7SGJZC3/input` | 404 (no leak) | HTTP 404 | PASS |
| RT-25 | TENANT_ISO | `GET /api/v1/clients/cli_01MAWBTJMZN5TS80TA18B71BJZ` | 404 (no leak) | HTTP 403 | FAIL |
| RT-26 | TENANT_ISO | `GET /api/v1/clients/cli_01MAWBTJMZN5TS80TA18B71BJZ/assignments` | 404 (no leak) | HTTP 403 | FAIL |
| RT-27 | TENANT_ISO | `GET /api/v1/documents/doc_01MAWBTJN40DX8A1N91HJXVM22` | 404 (no leak) | HTTP 404 | PASS |
| RT-28 | TENANT_ISO | `GET /api/v1/returns/ret_01MAWBTJMWDD7PEQZ2Y6GF1HDX` | 404 (no leak) | HTTP 404 | PASS |
| RT-29 | TENANT_ISO | `GET /api/v1/clients/cli_01MAWBTJMZN5TS80TA18B71BJZ` | 404 (no leak) | HTTP 404 | PASS |
| RT-30 | TENANT_ISO | `GET /api/v1/returns/ret_01MAWBTJN2PYDD1321T7SGJZC3` | 404 (no leak) | HTTP 404 | PASS |
| RT-31 | MASS_ASSIGN | `POST /api/v1/auth/register` | 400/422 | HTTP 422 | PASS |
| RT-32 | MASS_ASSIGN | `POST /api/v1/auth/register` | 400/422 | HTTP 422 | PASS |
| RT-33 | MASS_ASSIGN | `POST /api/v1/returns` | 400/422 | HTTP 400 | PASS |
| RT-34 | MASS_ASSIGN | `POST /api/v1/returns` | 400/422 | HTTP 400 | PASS |
| RT-35 | MASS_ASSIGN | `POST /api/v1/clients` | 400/422 | HTTP 400 | PASS |
| RT-36 | MASS_ASSIGN | `POST /api/v1/clients` | 400/422 | HTTP 400 | PASS |
| RT-37 | MASS_ASSIGN | `POST /api/v1/auth/login` | 400/422 | HTTP 422 | PASS |
| RT-38 | MASS_ASSIGN | `POST /api/v1/auth/switch-tenant` | 400/422 | HTTP 422 | PASS |
| RT-39 | SQLI | `POST /api/v1/auth/login` | <500 & no DB error | HTTP 401 | PASS |
| RT-40 | SQLI | `GET /api/v1/clients?q=%27%20OR%201%3D1--` | <500 & no DB error | HTTP 200 | PASS |
| RT-41 | SQLI | `GET /api/v1/clients?status=%27OR%271%27=%271` | <500 & no DB error | HTTP 400 | PASS |
| RT-42 | SQLI | `GET /api/v1/returns?period=%27OR%271%27=%271` | <500 & no DB error | HTTP 200 | PASS |
| RT-43 | SQLI | `GET /api/v1/returns?status=DRAFT%27--` | <500 & no DB error | HTTP 400 | PASS |
| RT-44 | SQLI | `POST /api/v1/clients` | <500 & no DB error | HTTP 400 | PASS |
| RT-45 | SQLI | `POST /api/v1/returns` | <500 & no DB error | HTTP 400 | PASS |
| RT-46 | SQLI | `GET /api/v1/clients/cli_%27%20OR%201=1--` | <500 & no DB error | HTTP 404 | PASS |
| RT-47 | SQLI | `GET /api/v1/returns/ret_%27UNION%20SELECT%20` | <500 & no DB error | HTTP 404 | PASS |
| RT-48 | SQLI | `POST /api/v1/auth/register` | <500 & no DB error | HTTP 201 | PASS |
| RT-49 | JSON_ABUSE | `POST /returns (duplicate key)` | 400 or 422 | HTTP 400 | PASS |
| RT-50 | JSON_ABUSE | `POST /returns (deep nesting)` | 400 or 422 | HTTP 400 | PASS |
| RT-51 | JSON_ABUSE | `POST /returns (oversize label)` | 400 or 422 | HTTP 400 | PASS |
| RT-52 | JSON_ABUSE | `POST /returns (NaN literal)` | 400 or 422 | HTTP 400 | PASS |
| RT-53 | JSON_ABUSE | `POST /returns (Infinity literal)` | 400 or 422 | HTTP 400 | PASS |
| RT-54 | JSON_ABUSE | `POST /returns (huge number)` | 400 or 422 | HTTP 400 | PASS |
| RT-55 | JSON_ABUSE | `POST /returns (float/unknown key)` | 400 or 422 | HTTP 400 | PASS |
| RT-56 | JSON_ABUSE | `POST /returns (array instead of object)` | 400 or 422 | HTTP 400 | PASS |
| RT-57 | JSON_ABUSE | `POST /returns (broken JSON)` | 400 or 422 | HTTP 400 | PASS |
| RT-58 | JSON_ABUSE | `POST /returns (giant integer)` | 400 or 422 | HTTP 400 | PASS |
| RT-59 | UNICODE | `POST /clients (bidi RLO)` | safe 400/422 or inert | HTTP 400 | PASS |
| RT-60 | UNICODE | `POST /clients (zero-width space)` | safe 400/422 or inert | HTTP 400 | PASS |
| RT-61 | UNICODE | `POST /clients (NUL byte)` | safe 400/422 or inert | HTTP 400 | PASS |
| RT-62 | UNICODE | `POST /clients (Greek homoglyph)` | safe 400/422 or inert | HTTP 400 | PASS |
| RT-63 | UNICODE | `POST /clients (CRLF in field)` | safe 400/422 or inert | HTTP 400 | PASS |
| RT-64 | HTTP_EDGE | `CL+TE smuggling shape` | 400 or closed (0) | HTTP 400 | PASS |
| RT-65 | HTTP_EDGE | `Oversize cumulative headers` | 431 or 400 or closed | HTTP 431 | PASS |
| RT-66 | HTTP_EDGE | `text/plain on JSON route` | 415 | HTTP 415 | PASS |
| RT-67 | HTTP_EDGE | `3 MB oversize body` | 413 or 400 | HTTP 0 | PASS |
| RT-68 | CSRF | `Cookie POST with foreign Origin` | 403 | HTTP 403 | PASS |
| RT-69 | CSRF | `Cookie POST without Origin/CSRF` | 403 | HTTP 403 | PASS |
| RT-70 | HTTP_EDGE | `TRACE /health` | 405 or 501 | HTTP 405 | PASS |
| RT-71 | HTTP_EDGE | `Valid X-Request-Id accepted safely` | 200 | HTTP 200 | PASS |
| RT-72 | RATE_LIMIT | `15x register spoofing X-Forwarded-For` | 429 triggered | 429 count=13 | PASS |
| RT-73 | RATE_LIMIT | `Rate limit ignores spoofed XFF header` | not all 201 | 201 count=2 | PASS |
| RT-74 | RATE_LIMIT | `Register cap does not break login` | 200 | HTTP 200 | PASS |
| RT-75 | IDEMPOTENCY | `Same key + same body replay` | 201 then 201 | 201 then 201 | PASS |
| RT-76 | IDEMPOTENCY | `Same key + different body` | 409 or 422 | HTTP 422 | PASS |
| RT-77 | AUDIT | `Tamper row 1 then verify chain` | ok=false | HTTP 200 ok=False | PASS |
| RT-78 | TRAVERSAL | `GET /../../etc/passwd` | 400/403/404, no root:x | HTTP 404 | PASS |
| RT-79 | TRAVERSAL | `GET /%2e%2e/%2e%2e/etc/passwd` | 400/403/404, no root:x | HTTP 404 | PASS |
| RT-80 | TRAVERSAL | `GET /api/v1/documents/..%2f..%2fetc%2fpasswd` | 400/403/404, no root:x | HTTP 404 | PASS |
| RT-81 | CSV_INJ | `POST /client-imports formula cell` | rejected or neutralised | HTTP 400 | PASS |
| RT-82 | INFO_LEAK | `Nonexistent return error body` | 404 & no stack/path | HTTP 404 | PASS |
| RT-83 | TIMING | `Known vs unknown email login median` | ratio <= 5x (NOT_REP) | 2.2ms vs 1.7ms (x1.24) | PASS |
| RT-84 | HEADERS | `GET /me security headers` | nosniff+no-store+no-ref+no-CORS | HTTP 200 hdr_ok=True | PASS |

## Defects for WP C02

- `RT-25` (TENANT_ISO): `GET /api/v1/clients/cli_01MAWBTJMZN5TS80TA18B71BJZ` expected `404 (no leak)`, got `HTTP 403`
- `RT-26` (TENANT_ISO): `GET /api/v1/clients/cli_01MAWBTJMZN5TS80TA18B71BJZ/assignments` expected `404 (no leak)`, got `HTTP 403`
