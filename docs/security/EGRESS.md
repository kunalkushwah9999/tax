# Egress Control & Session Hardening (`docs/security/EGRESS.md`)

Status: DRAFT_UNAPPROVED (`WP C17`, implements `contrib/RELAY/MASTER_PROMPT.md` section `5.9` rules `P1`-`P8`, `P11`, `P12`).

## 1. Closed Response Allow-Lists (`autoca/backend/egress.py`)

Every identity, client, staff, DPDP export, reveal, and error response on `autoca/backend/server.py` passes through closed allow-lists (`RESPONSE_SCHEMAS`). Internal keys (`tenant_id`, `password_hash`, `salt`, `dek`, `dek_b64`, `token_hash`, `pan_enc`) and session tokens (`access_token`, `refresh_token`, `id_token`, `session_id`) are never emitted in JSON bodies. Nested saved-return and compute payloads are scrubbed recursively by `scrub_nested()`.

| Field Class | Default Egress Rule (`P3`) | Example Output (Synthetic) | Reveal Allowed? (`P4`) |
|---|---|---|---|
| `PAN` | Last 4 characters only | `******234F` | Yes (`POST /api/v2/reveal`, step-up) |
| `Aadhaar` | Last 4 digits only | `********1234` | Schema-reserved |
| `Bank account / card` | Last 4 digits only | `**********3456` | Schema-reserved |
| `IFSC + account` | Fully masked when paired (`***********`) | `***********` | Never paired in default response |
| `Phone` | Last 4 digits only | `******3210` | Schema-reserved |
| `Email` | First char + domain | `p***@example.invalid` | Yes (`POST /api/v2/reveal`, step-up) |
| `Date of birth` | Dropped (age band at most) | `NORMAL` / `null` | Never partial |
| `Address` | City and state only (no street / PIN) | `Indore, MP` | Not emitted in default views |
| `tenant_id` / `token_hash` / `dek` | Never leaves server | *(omitted)* | Never |
| `access_token` | Never in browser JSON body | *(cookie or opt-in header)* | Never in JSON |

## 2. Step-Up Reveal (`POST /api/v2/reveal`, `P4`)

- Requires authenticated session (`401` if anonymous) and CSRF header on cookie mutations (`403`).
- Closed body schema: `{"field_class": "pan" | "email", "record_id": "<id>", "password": "<optional if recently stepped up>"}`.
- Step-up window: `10` minutes (`600 s`) verified server-side against PBKDF2 password hash stored on `sessions.step_up_ms`.
- Rate limit: `10` reveal calls per `60 s` per user (`429 Retry-After`).
- Cross-tenant or missing record: `404 NOT_FOUND`; `STAFF` role denied (`403 FORBIDDEN`).
- Response carries `expires_in_s: 30`, `one_time: true`, `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, and `X-Contains-Personal-Data: true`.
- Audit event (`pii.reveal`) records actor, field class, and record id only — never the clear value.

## 3. Sessions & Cookies (`P6`)

- Default (`secure_cookies=True`): cookie **`__Host-ac_sid`** with `Path=/; HttpOnly; SameSite=Strict; Secure; Max-Age=86400`.
- Opt-out plain-HTTP local dev mode (`--insecure-local-cookies` / `secure_cookies=False`): cookie `ac_sid` without `Secure` (both modes covered by unit tests).
- Browser JSON bodies for `POST /api/v2/auth/register` and `POST /api/v2/auth/login` omit `access_token`.
- Non-browser API clients may pass `X-Auth-Mode: bearer` to receive the session token in response header `X-Session-Token` (never in JSON body).
- Idle timeout: `15` minutes (`900 s`), absolute timeout: `24` hours (`86400 s`). Logout deletes the session row server-side immediately.

## 4. Headers, Errors & Exports (`P5`, `P7`, `P11`)

- Every API response includes `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, and `X-Request-Id`.
- Error bodies pass through `scrub_text()` (redacting PAN, Aadhaar, email, phone, IFSC, long digit runs, bearer tokens, and `ten_*` IDs) and always include `request_id`.
- `GET /api/v2/me/export` returns a masked, allow-listed JSON attachment (`Content-Disposition: attachment`, `X-Contains-Personal-Data: true`, `Cache-Control: no-store`, audit event `dpdp.export` with zero PII).

## 5. Retention & Synthetic Policy

- Sessions pruned after expiry; audit chain retains action, resource id, and field class only.
- All automated tests, fixtures, and `egress_probe.py` use synthetic placeholder PANs and `example.invalid` email addresses only.
