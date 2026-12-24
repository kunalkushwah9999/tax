# Known Issues & Open Blockers Register (Phase 26)

**Date:** 2026-12-24 | **Critical / High Open Local Code Bugs:** **0** (all discovered Phase 23–26 local defects fixed & regression-tested).  
**Open External / Release-Blocking Gates:** **7 major external blockers** (`15` automated findings from `launch_gate_check.py`).

## Resolved Defects During Phase 26 Certification

| ID | Severity | Area | Defect Found | Fix Applied | Evidence |
| --- | --- | --- | --- | --- | --- |
| `BUG-P26-01` | Medium | Security headers (`server.py`, `integration/platform/router.py`) | `8790` and `8795` lacked `X-Frame-Options: DENY` and `Permissions-Policy: camera=(), microphone=(), geolocation=()` (present on sealed `8788`). | Added both headers to API & HTML responses in both servers; refreshed `integration/MANIFEST.sha256` (`66` files). | `integration/platform` `46/46`, `certify_release_p26.py` |
| `BUG-P26-02` | Low | Accessibility (`autoca/web/index.html`) | Top-level `<h1>` heading missing (`<h1>` count = `0`); 3 textareas (`imp-f16-text`, `imp-bank-text`, `notice-draft-preview`) lacked explicit `aria-label`. | Promoted `#brand-title` to `<h1>`; added `aria-label` on all 3 textareas. | `certify_release_p26.py` (`mains=1`, `h1s=1`, `dupIds=[]`, `noNameBtns=[]`) |

## Open Non-Blocking Engineering / Scope Items

| ID | Severity | Module | Summary | Status |
| --- | --- | --- | --- | --- |
| `KI-01` | Medium | `loss_ledger.py` | Persistent multi-year DB UI view for loss carry-forward schedule not yet built (`CMP-06`). | OPEN (Scope) |
| `KI-02` | Medium | `gst_engine.py` / `tds_recon.py` | Standalone TCS rate engine & quarterly `24Q/26Q/27Q/27EQ` FVU text exports not implemented (`CMP-08`). | OPEN (Scope) |
| `KI-03` | Medium | `tax_engine.cpp` / `importers.py` | FA 2026 promoter share-buyback additional tax (`22%/30% + 12%` surcharge) not modeled (safely escalated to `CA_REVIEW_REQUIRED` via `BUG-P24-11`); equity bonus/split/demerger & foreign ESOP `TTBR` not modeled. | OPEN (Scope) |
| `KI-04` | Medium | `gst_engine.py` | GST e-Invoice (IRN), e-Way Bill, GSTR-9/9C, compensation cess, and live GSP sync not implemented. | OPEN (Scope) |
| `KI-05` | Low | `taxdesk/` (sealed `5.5.0`) | 3 minor UX hints (username regex tooltip, `<select>` in-flight indicator, hidden duplicate `<main>` landmark) left untouched to preserve sealed baseline SHA-1 `d7a3622e...`. | DEFERRED (Seal) |
| `KI-06` | Medium | CI / DevOps | No `.github/workflows/` CI pipeline configured yet. | OPEN (DevOps) |
| `KI-07` | Low | Cross-browser | WebKit/Safari not runnable on Linux environment (`NOT_RUN`). | ENV LIMIT |
| `KI-08` | Medium | Mobile | No native Android / Flutter / Capacitor / PWA manifest or service worker exists (`PLAY_STORE_READINESS.md`). | NOT_IMPLEMENTED |

## Open Public-Launch External Blockers (`LAUNCH_BLOCKED`)

1. **Practicing CA Sign-Off (`0/30` golden, `0/12` ITR):** Requires independent ICAI COP + 18-char UDIN reviewers.
2. **Official CBDT `Schema.zip` & ERI License (`FUTURE-08`):** Live e-filing disabled.
3. **Oracle MySQL `8.4` Testing (`SL1-10`):** Only `MariaDB 11.8.9` verified locally (`mysql_evidence_current_for_this_jar: false`).
4. **Cloud KMS & Prod Infrastructure:** `cloud_kms_configured: false`; TLS certs, managed backups & prod benchmarks pending.
5. **Legal & DPDP Launch Compliance (`SL1-12`):** `DRAFT_NOT_LAUNCHED` Terms, `grievance-placeholder@example.invalid`, `DRAFT_TRANSLATION` `hi.json`, legal counsel review.
6. **Scanned PDF OCR (`FUTURE-09`):** `tesseract` not installed; scanned PDFs fail closed (`OCR_REQUIRED_SCANNED_PDF`).
7. **Live Payments, CA Fulfilment & WhatsApp (`FUTURE-06/07`):** Live credentials & approvals absent; live GSTN/TRACES APIs absent.
