# TAXDESK RELAY HANDOFF - LATEST (R11, 27 Dec 2026, relay/integrate-r12)

Read this first, then read `contrib/RELAY/MASTER_PROMPT.md` (version M3) completely.
Hard rules (H1-H20): NEVER claim CA-approved, verified or filing-ready; independent CA counts stay `0/30` (golden) and `0/12` (ITR-form) and all 8 `claims.*` flags stay `false`. Synthetic data only (4 placeholder PANs, `example.invalid` emails). Sealed `taxdesk/` tree seal hash stays byte-identical (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`). Money is `Decimal`, never float. Push `relay/*` branches only (never `main`, never force-push).

## 1. How to run (offline; Windows: `python` instead of `python3`)
- Dev server: `python3 -I -B tools/run_dev.py` (Windows: `tools\run_dev.cmd`; `--check` to verify prereqs)
- Full safety net: `python3 -I -B integration/run_all_tests.py`
- Dual-engine matrix: `python3 -I -B integration/engine/dual_matrix.py --ci` (`124` cases: `106` agree, `18` both_gated, `0` disagree)
- Param reading audit: `python3 -I -B docs/ca_review/make_param_levels.py` (`333` params, `0` non-H7)
- Scanner: `python3 -I -B integration/scan_repo.py` (`CLEAN`, `0` findings)
- Privacy probe: `python3 -I -B contrib/RELAY/starter/egress_probe.py <base url>` (`CLEAN`, `0` findings over `11` responses)
- Differential fuzz: `python3 -I -B integration/assurance/fuzz/fuzzer.py --long --seed 20261227` (`20,000/20,000` match, `0` mismatches)

## 2. Completed WPs (`34/88` `DONE_UNVERIFIED`, awaiting Team Lead `VERIFIED`)
- **All `13/13` `[P0]` WPs:** `A00`, `A18`, `A02`, `C17`, `A03`, `A04`, `A05`, `A06`, `D08`, `D09`, `D10`, `D11`, `A01`.
- **Completed `[P1]` / `[P2]` wave:** `E08` (+ `A18-G2`, `postgres_schema` cleanup), `E07`, `E04`, `A07`, `A08`, `A09`, `A10`, `A11`, `A12` (`loss_ledger_hook`), `A13` (`WARMUP_PING_TIMEOUT_MS=60000` + `whatif_hook`), `A15` (`ADR-018` + `period_registry`), `A19` (`DUAL_MATRIX` `124` cases), `B00` (`PARAM_LEVELS` `350` params), `B01` (`OSRC_FY2526` `7/7`, `20/20` mut), `B07` (`PRIVACY_DPDP` v003 `44/44`), `B09` (`RESIDENCY_FY2526` `7/7`, `20/20` mut), `D12`, `D13`, `D14`, `D15` (Chromium 156 clean full DOM), `F01` (`ITA_2025_DELTA.md`), plus `G-INT-06` (`app/tests` `181/181` OK).

## 3. Verified State
- `integration/run_all_tests.py`: `48/49` passed on sweep; `1` failure (`test_p33_browser_fixes.py:20` expected prefilled GSTIN) fixed to validate Mod-36 placeholder `29AAAAA0000A1ZY` (`value=""`), re-verified via `autoca/tests` (`151/151 OK`).
- `scan_repo.py`: `CLEAN (0 findings)`; `egress_probe.py`: `CLEAN (0 findings)` over `11` responses (with `secure_cookies=True`).
- `integration/tests/check_mutations.py`: `39/39` killed (updated `M32` anchor for `.gov.in` PDF path exception).
- `taxdesk/` seal: `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (intact).

## 4. NEXT
- Remaining local P1/P2 WPs: `B10` (`FOREIGN_FY2526`), `B11` (`AGRI_FY2526`), `A16` (wire complex packs), `F02`–`F04` (param audits), `C01`–`C16`, `D01`–`D07` / `D16`, `E01`–`E03` / `E05`, `F05`–`F08`, `S01`–`S03`.

## 5. External Blockers (unchanged — never fabricated)
- Practicing CA sign-offs (`0/30` golden & `0/12` ITR; all `8` `claims.*` flags `false`).
- Official bare Gazette PDFs (`PRIMARY_TEXT_READ`), CBDT ERI registration & ITR JSON utility schemas.
- Oracle MySQL 8.4 testing, cloud KMS/TLS/HSTS/backups/prod-hardware benchmarks, Docker daemon (`DOCKER_DAEMON_DOWN`).
- DPDP legal counsel review (Terms/Privacy/Grievance Officer/Hindi wording), scanned PDF OCR, live payments/WhatsApp, and brand decision `TaxDesk` vs `LowTax` (`H-15`).
