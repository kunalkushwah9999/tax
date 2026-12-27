# Claims Audit (`docs/release/CLAIMS_AUDIT.md`, `WP E08`)

Date: `2026-12-27` | Branch: `relay/integrate-r12`

| File | Original Text / Problem | Replacement |
|---|---|---|
| `autoca/backend/store_v3.py:24` | `VALID_CLIENT_STATUSES` included `READY_FOR_FILING` and `AUTO_SOLVED` (`A18-G3`) | Renamed to `DRAFT_COMPUTED` and `DRAFT_READY_FOR_REVIEW` (DB `CHECK` accepts legacy rows safely) |
| `autoca/web/index.html:875-890`, `render_v3.js:172` | UI dropdowns showed `AUTO_SOLVED` and `READY_FOR_FILING` | Updated to `DRAFT_COMPUTED` and `DRAFT_READY_FOR_REVIEW` |
| `autoca/web/index.html:390,517,836,1027` | Over-specific `0.001%` / `Automate 99%+` copy | Plain draft routing wording (`0/30` & `0/12` PENDING) |
| `docs/release/FINAL_RELEASE_CERTIFICATION.md:1` | `# TaxDesk Final Production Release Certification (Phase 26)` | `# TaxDesk Release Evidence Note (Phase 26 - DRAFT_UNAPPROVED)` |
| `docs/release/FINAL_ENVIRONMENT_AUDIT.md:1` | `# Final Environment Audit (Phase 26 Release Certification)` | `# Environment Audit Evidence Note (Phase 26 - DRAFT_UNAPPROVED)` |
| `docs/release/FINAL_FRONTEND_VERIFICATION.md:1` | `# Final Frontend Verification (Phase 28)` | `# Frontend Evidence Report (Phase 28 - DRAFT_UNAPPROVED)` |
| `docs/release/FINAL_BACKEND_VERIFICATION.md:1` | `# Final Backend Verification (Phase 28)` | `# Backend Evidence Report (Phase 28 - DRAFT_UNAPPROVED)` |
| `docs/release/FINAL_TAX_VERIFICATION.md:1` | `# Final Tax Verification (Phase 28)` | `# Tax Evidence Report (Phase 28 - DRAFT_UNAPPROVED)` |
| `docs/release/FINAL_BROWSER_VERIFICATION.md:1` | `# Final Browser Verification (Phase 28)` | `# Browser Evidence Report (Phase 28 - DRAFT_UNAPPROVED)` |
| `docs/release/FINAL_TAX_VERIFICATION_REPORT.md:1` | `# Final Independent Tax Verification Report (Phase 26)` | `# Independent Tax Evidence Report (Phase 26 - DRAFT_UNAPPROVED)` |
| `docs/release/README.md` | Missing honest status header | Added standard `DRAFT_UNAPPROVED` block (`0/30`, `0/12`, `claims=false`, `NOT_REPRESENTATIVE`) |
| `autoca/README.md` | `0.001% CA Escalation Router` + missing top status block | Added standard honest status block & retitled router wording |

Note: Historical filenames under `docs/release/` were kept unchanged to preserve incoming links from `docs/agent/` and `docs/final/`. Historical figures inside those Phase 26-28 files represent outputs reported on their recorded dates and were not re-certified as production claims.
