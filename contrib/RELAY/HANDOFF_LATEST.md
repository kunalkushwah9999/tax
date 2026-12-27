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

## 2. Completed WPs (`28/88` `DONE_UNVERIFIED`, awaiting Team Lead `VERIFIED`)
- **All `13/13` `[P0]` WPs:** `A00`, `A18`, `A02`, `C17`, `A03`, `A04`, `A05`, `A06`, `D08`, `D09`, `D10`, `D11`, `A01`.
- **Completed `[P1]` / `[P2]` wave:** `E08` (+ `A18-G2` 404-before-422), `E07` (dependency policy + CycloneDX 1.5 SBOM), `E04` (`DOC_HYGIENE.patch` + `docs/INDEX.md` + `DEC-TM-06`), `A07` (Contract v1.1 freeze `ADR-017`), `A08` (advisory `ITRFORM_SELECT` hook), `A09` (`capital_gains_pipeline.py`, all 7 CG packs `pack_intake 7/7`), `A10` (`business_hooks.py`, `44AB` escalation), `A11` (`compliance_hook.py`, `12/12` fixtures + `H8` guard), `B00` (`SURCHARGE` reading levels + `PARAM_LEVELS.md` across `333` params), `B07` (`PRIVACY_DPDP` v003 extracted, `44/44` tests + retention sim, superseded `incoming-zips/` removed), `A19` (`DUAL_MATRIX.{json,md}` `124` cases), `D12` (`#pdf-review-gate` confirm-before-apply + `#reveal-modal` `POST /api/v2/reveal` 30s auto-hide), `D13` (`#privacy-facts-card` + `#help-card`), `D14` (`DESIGN_SYSTEM.md` + `MICROCOPY.md` + 18 EN/HI keys), `D15` (`USABILITY_TEST.md` + Chromium 156 `test_d15_browser_dom_sentinels.py`).

## 3. Verified State
- `integration/run_all_tests.py`: `48/49` passed on sweep; `1` failure (`test_p33_browser_fixes.py:20` expected prefilled GSTIN) fixed to validate Mod-36 placeholder `29AAAAA0000A1ZY` (`value=""`), re-verified via `autoca/tests` (`151/151 OK`).
- `scan_repo.py`: `CLEAN (0 findings)`; `egress_probe.py`: `CLEAN (0 findings)` over `11` responses (with `secure_cookies=True`).
- `integration/tests/check_mutations.py`: `39/39` killed (updated `M32` anchor for `.gov.in` PDF path exception).
- `taxdesk/` seal: `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (intact).

## 4. NEXT
- Remaining local P1/P2 WPs: `A12` (multi-year CF ledger hook), `A13` (engine robustness + `WHATIF` route), `A15` (year-parametric design), `B01`/`B09`/`B10`/`B11` (extended rule packs), `C01`–`C16` (red team, migrations, observability, upload bytes pipeline, KMS ADR, ops templates), `D01`–`D07` / `D16`, `E01`–`E03` / `E05`, `F01`–`F08`, `S01`–`S03`.

## 5. External Blockers (unchanged — never fabricated)
- Practicing CA sign-offs (`0/30` golden & `0/12` ITR; all `8` `claims.*` flags `false`).
- Official bare Gazette PDFs (`PRIMARY_TEXT_READ`), CBDT ERI registration & ITR JSON utility schemas.
- Oracle MySQL 8.4 testing, cloud KMS/TLS/HSTS/backups/prod-hardware benchmarks, Docker daemon (`DOCKER_DAEMON_DOWN`).
- DPDP legal counsel review (Terms/Privacy/Grievance Officer/Hindi wording), scanned PDF OCR, live payments/WhatsApp, and brand decision `TaxDesk` vs `LowTax` (`H-15`).
