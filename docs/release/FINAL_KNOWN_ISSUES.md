# Final Known Issues (Phase 28)

Consolidates `docs/release/KNOWN_ISSUES.md` after Phase 28 OCI/SEO/CI preparation.

- **Critical / High Open Local Code Bugs:** **0**
- **Closed in Phases 24–28:** `BUG-P23-01..03`, `BUG-P24-01..11` (FA 2026 promoter buyback escalated safely to `CA_REVIEW_REQUIRED`), `BUG-P26-01/02`, `KI-01` (persistent Loss Ledger), `KI-02` (TCS + quarterly draft summary), `KI-06` (CI workflow), `KI-08` (PWA manifest/icon), plus OCI deployment scripts (`backup.sh`, `restore.sh`, `healthcheck.sh`, `.dockerignore`, `.env.example`, hardened `nginx.conf.example`), `robots.txt`, `sitemap.xml`.
- **Open Non-Blocking Scope / Env Items:**
  - `docker build` not executed locally (`docker`/`podman` absent — run on target OCI VM).
  - WebKit/Safari not runnable on Linux (`NOT_RUN`).
  - Native Android / Play Store app NOT implemented (`API 36` required if built after August 31, 2026).
  - GST e-Invoice (IRN), e-Way Bill, GSTR-9/9C, compensation cess, NSDL FVU text files, corporate actions/ESOP `TTBR`, and FA 2026 promoter additional-tax formula (currently escalated).
  - 3 minor UX hints on sealed `taxdesk/` `5.5.0` left untouched to preserve seal (`d7a3622e...`).
- **7 Public-Launch External Blockers (`LAUNCH_BLOCKED`):** CA sign-off (`0/30`, `0/12`), CBDT `Schema.zip`/ERI, Oracle MySQL `8.4`, Cloud KMS/TLS/prod infra/benchmarks, DPDP legal/Grievance Officer/Hindi review, local OCR (`tesseract`), live PG/CA-payout/WhatsApp/GSTN/TRACES credentials.
