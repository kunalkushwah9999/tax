# Google Search & Technical SEO Readiness Report (Phase 28)

**Status:** **`DRAFT_READY_NOINDEX` (Intentionally blocked from indexing until public launch gates pass)**  
**Search Console Verification / Indexing / Rankings:** **NOT performed** (zero claims of indexing, traffic, or ranking).

## 1. Delivered Technical SEO Artifacts (`autoca/web/`)

| Item | Status | Details |
| --- | --- | --- |
| `robots.txt` | **PASS (served `200 text/plain`)** | Allows `/` (launch day); **strictly disallows** `/api/`, `/metrics`, `/ready`, `/vault`, `/firm`, `/admin` so private/API routes are never crawled |
| `sitemap.xml` | **PASS (served `200 application/xml`)** | Lists only public landing `/` (uses RFC 2606 `https://tax.example.invalid/` placeholder until launch) |
| `<meta name="robots">` | **SAFE (`noindex, nofollow`)** | Prevents accidental Google indexing of `DRAFT_UNAPPROVED` localhost prototype |
| `<meta name="description">` & Open Graph | **PASS** | Accurate draft description (`og:title`, `og:description`, `og:type`), **zero external `https://` URLs** inside `autoca/web/index.html` (passes `test_web_static_csp_hygiene`) |
| `manifest.webmanifest` + `icon.svg` | **PASS (`200`)** | Installable mobile-web metadata (`manifest-src 'self'`) |
| Landmarks & Heading Hierarchy | **PASS** | `<h1>` = `1`, `<main>` = `1`, zero duplicate IDs, zero unnamed buttons, explicit `aria-label` on textareas & task `<select>` |
| HTTPS / Mobile Usability | **PARTIAL** | `0 px` overflow across `320px..1920px`; HTTPS enforced on OCI via `nginx.conf.example` |
| Structured Data (JSON-LD) | **DEFERRED** | Add `SoftwareApplication` JSON-LD only after real domain, approved Pricing/Terms, and legal review |

## 2. Launch-Day Switch Checklist (ONLY After All External Blockers Clear)

1. Replace `https://tax.example.invalid/` in `autoca/web/robots.txt` and `autoca/web/sitemap.xml` with the live production HTTPS domain.
2. Add `<link rel="canonical" href="https://<real-domain>/">` and switch `<meta name="robots" content="noindex, nofollow">` -> `content="index, follow"` **only** on the public marketing/landing page (keep authenticated vault/firm/admin screens `noindex, nofollow` + `X-Robots-Tag: noindex, nofollow`!).
3. Publish final **lawyer-approved** public pages: Privacy Policy, Terms & Conditions, Contact, genuine Grievance Officer details (replacing `grievance-placeholder@example.invalid`), and statutory tax disclaimers.
4. In **Google Search Console**, verify domain ownership via DNS TXT record, submit `https://<real-domain>/sitemap.xml`, run URL Inspection on `/`, and confirm `/api/`, `/vault`, `/firm`, `/admin` are blocked/unindexed.
