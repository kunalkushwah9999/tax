# DEV-08 WEB_REVIEW - static review of `web/` (Z1)

Verdict: **DRAFT_UNAPPROVED**, ready for Team Lead engineering review. This is not a legal or CA sign-off.

Scope read: `web/SPEC.md`, `web/GAPS.md`, `web/index.html`, `web/styles/main.css`, `web/src/{api,format,i18n,main,payload,render}.js`, `web/messages/{en,hi}.json`, `web/tests/{test_web.py,check_mutations.py}`, `web/make_manifest.py`, `web/MANIFEST.sha256`.

Status legend: `PASS` = checked and currently clean; `FIXED` = confirmed defect fixed in this zip; `OPEN` = knowingly left for Z2/Z3 or external review.

| ID | Area | Severity | Evidence / finding | Status |
|---|---|---:|---|---|
| F-01 | XSS sinks | H | No `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function`, or string `setTimeout` exists in product JS. `web/tools/check_web.py` now fails the tree if any appear. | PASS |
| F-02 | Inline handlers / CSP | H | `index.html` has strict CSP meta and no inline `<script>`, `<style>`, `style=`, or `on*=` handlers. | PASS |
| F-03 | External requests | H | No external URL, CDN, font, analytics, or cloud-document link exists in product source. | PASS |
| F-04 | URL handling | H | No `location.href/assign/replace` assignment or `window.open`; API and i18n fetches use same-origin paths and `credentials: "same-origin"`. | PASS |
| F-05 | Error echo | H | Before Z1, `api.js` composed `err.message` from raw server `code` + `detail`. Fixed: messages are mapped by status and only machine-safe codes are shown; raw detail stays on `err.problem`, not in UI text. | FIXED |
| F-06 | Malformed API body | H | Before Z1, `resp.json()` could throw an unreadable SyntaxError. Fixed: text is parsed defensively and malformed success becomes `API_BAD_RESPONSE`. | FIXED |
| F-07 | Unsafe problem code | M | Server-controlled `code` is now validated against `^[A-Z][A-Z0-9_]{2,39}$`; unsafe values fall back to `API_ERROR`. | FIXED |
| F-08 | Console / logs | M | No `console.*` calls exist in product JS; checker forbids them. | PASS |
| F-09 | Web storage privacy | H | No `localStorage`, `sessionStorage`, or `document.cookie` use in product JS; bearer token remains in memory only. | PASS |
| F-10 | PII literals | H | No real-looking PAN, Indian mobile literal, or non-example email is present; only `user1@example.invalid` appears. | PASS |
| F-11 | Focus management | M | Before Z1, nav clicks changed sections but left focus on the nav button. Fixed: target section receives `tabindex="-1"` and focus. | FIXED |
| F-12 | Keyboard path | M | No keyboard trap found: controls are native, `details` is native, no modal captures Tab. | PASS |
| F-13 | Static labels | M | Static inputs/selects in `index.html` have matching `label for` / `id` pairs; parser checks this. | PASS |
| F-14 | Dynamic labels | H | Before Z1, wizard employer and house-property rows created visible labels without programmatic association. Fixed: generated stable ids and `htmlFor` are set. | FIXED |
| F-15 | Dead remove control | M | Before Z1, the only employer row had a Remove button that did nothing. Fixed: remove is disabled when one row remains. | FIXED |
| F-16 | Result announcements | H | Before Z1, some dynamically replaced status nodes were not announced. Fixed: result and status regions have `aria-live="polite"` and `aria-atomic="true"`. | FIXED |
| F-17 | Status announcements | M | `session-pill`, `wiz-return-status`, `auth-msg`, `privacy-status`, and `priv-action-msg` now have status semantics or live regions. | FIXED |
| F-18 | Visible focus | M | `:focus-visible` exists and the focus token was darkened to `#92400e` for stronger contrast. | FIXED |
| F-19 | Colour contrast | M | Manual rule-based review found body text and badge combinations acceptable; focus colour was the weak point and is fixed. External accessibility scanners are still not used. | PASS |
| F-20 | Money float risk | H | Product JS has no `parseFloat`, `toFixed`, or `Number(` money conversion. Formatting and sums use string/BigInt paise logic. | PASS |
| F-21 | Strict money input | H | Before Z1, `1.0` and Western-style `1,000.00` were silently normalized. Fixed: fractions require exactly two decimals; grouped input must match Indian grouping such as `12,34,567.00`; hostile types return `null`/documented payload errors. | FIXED |
| F-22 | Money sums | M | `sumMoneyStrings` uses BigInt paise and preserves two-decimal output on carries and huge values. | PASS |
| F-23 | Payload contract | M | Quick calculator emits `RETURN_INPUT_V1` style period, taxpayer, salary, interest, deductions, credits, fact status, completeness, and screening fields; blank taxes paid remain `UNKNOWN`, not guessed zero. | PASS |
| F-24 | I18n parity | M | `en.json` and `hi.json` have identical key sets; `hi.json` stays marked `DRAFT_TRANSLATION`; empty strings and overclaims are checked. | PASS |
| F-25 | Hindi completeness | M | Main landmarks and SC09 next-step strings are translated. Many dynamic wizard/account strings remain English-first and need Z2 human draft translation. | OPEN |
| F-26 | DRAFT banner | H | Permanent DRAFT disclaimer exists in `index.html`; every compute render starts with disclaimer plus `approved=false filing_ready=false ca_reviewed=false`. | PASS |
| F-27 | Belated regime advice | H | Before Z1, belated runs still rendered summary lines after only phrase filtering. Fixed: belated BOTH runs suppress recommendation, saving line, summary lines, and side-by-side table; single-regime runs remain non-comparative. Payload also blocks advice phrases. | FIXED |
| F-28 | SC09 calm path | M | Scope-blocked panel previously listed reasons but did not give next steps. Fixed: it now tells the user to ask a CA, keep documents, and recheck later. | FIXED |
| F-29 | Claims flags | H | No UI path sets a claim flag true; API results are displayed with all claim values false and no filing readiness statement. | PASS |
| F-30 | CSP compliance | H | Browser CSP meta and server CSP agree on `self` sources; no inline style/script path remains. | PASS |
| F-31 | Checker self-defence | H | A checker that is weakened must not silently pass. `run_rule_fixture_checks()` injects one known violation per rule into a temp copy and requires detection. | FIXED |
| F-32 | Double submit | M | Primary async buttons are disabled and labelled while busy; form submissions are prevented and re-enabled in `finally`. | PASS |
| F-33 | Offline/slow network | M | No fabricated online claim is made; user-facing network failures become safe mapped errors. Rich offline/slow-state copy remains Z2 work. | OPEN |
| F-34 | Print stylesheet | M | No print stylesheet exists yet for CA packet printing. This is explicitly scheduled for Z2. | OPEN |
| F-35 | Mobile / 200 percent zoom | M | CSS uses fluid grids and table scroll containers, but real 360px and 200 percent zoom evidence requires Z2/Z3 browser runs. | OPEN |
| F-36 | Browser evidence | H | No real-browser SC01..SC09 drive is claimed in Z1. Chromium/Playwright checks, screenshots, console/CSP/network assertions are scheduled for Z3. | OPEN |

## Fixed files in Z1

- `web/src/api.js` - safe Problem mapping and defensive JSON parsing.
- `web/src/format.js` - strict string-only money normalization with Indian grouping validation.
- `web/src/payload.js` - stricter user-facing money error and broader belated phrase guard.
- `web/src/render.js` - belated comparison suppression and SC09 next-step guidance.
- `web/src/main.js` - dynamic label ids, focus management, remove-button state, ASCII-only UI strings.
- `web/index.html` - aria-live/status semantics and autocomplete attributes.
- `web/styles/main.css` - higher-contrast focus token and reduced-motion guard.
- `web/messages/{en,hi}.json` - SC09 next-step strings; Hindi remains DRAFT_TRANSLATION.
- `web/tools/check_web.py` - new static delivery gate with self-fixtures.
- `web/tests/test_web.py` - runs static gate, same-origin HTTP checks, and Node logic tests when Node exists.
- `web/tests/check_mutations.py` - expanded to 44 product/checker mutants.
- `web/tests/*.test.mjs`, `web/package.json` - Node logic tests for format/payload/i18n/api.
- `web/SPEC.md`, `web/GAPS.md`, `web/MANIFEST.sha256` - updated.
