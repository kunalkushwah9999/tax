# TAXDESK RELAY HANDOFF - LATEST (R11, 27 Dec 2026, relay/integrate-r12)

Read this first, then read `contrib/RELAY/MASTER_PROMPT.md` (version M3) completely.
Hard rules (H1-H20): NEVER claim CA-approved, verified or filing-ready; independent CA counts stay `0/30` (golden) and `0/12` (ITR-form) and all 8 `claims.*` flags stay `false`. Synthetic data only (4 placeholder PANs, `example.invalid` emails). Sealed `taxdesk/` tree seal hash stays byte-identical (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`). Money is `Decimal`, never float. Push `relay/*` branches only (never `main`, never force-push).

## 1. How to run (offline; Windows: `python` instead of `python3`)
- Dev server: `python3 -I -B tools/run_dev.py` (Windows: `tools\run_dev.cmd`; `--check` to verify prereqs)
- Full safety net: `python3 -I -B integration/run_all_tests.py`
- Dual-engine matrix: `python3 -I -B integration/engine/dual_matrix.py --ci` (`124` cases: `106` agree, `18` both_gated, `0` disagree)
- Param reading audit: `python3 -I -B docs/ca_review/make_param_levels.py` (`369` params, `0` non-H7)
- Scanner: `python3 -I -B integration/scan_repo.py` (`CLEAN`, `0` findings)
- Privacy probe: `python3 -I -B contrib/RELAY/starter/egress_probe.py <base url>` (`CLEAN`, `0` findings over `11` responses)
- Differential fuzz: `python3 -I -B integration/assurance/fuzz/fuzzer.py --long --seed 20261227` (`20,000/20,000` match, `0` mismatches)

## 2. Progress: `54/88` WPs `DONE_UNVERIFIED` (ALL `13/13` P0 + ALL `26/26` P1 + `15` P2/P3!)
- **Lane A (`17/20`):** `A00`, `A01`, `A02`, `A03`, `A04`, `A05`, `A06`, `A07`, `A08`, `A09`, `A10`, `A11`, `A12`, `A13`, `A15` (a+b), `A16`, `A18`, `A19`.
- **Lane B (NEW packs all `pack_intake 7/7`):** `B00`, `B01` (`OSRC`), `B02` (`DOCS_CANON`), `B03` (`DOCCHK`), `B04` (`CHECKLIST`), `B05` (`RECON_AIS`), `B06` (`NOTICE`), `B07` (`PRIVACY_DPDP`), `B09` (`RESIDENCY`), `B10` (`FOREIGN`), `B11` (`AGRI`), `B12` (`ARREARS`), `B13` (`CLUBBING`), `B14` (`BUSINESS_BP`), `B15` (`AMT`).
- **Lane C:** `C17` (egress + session hardening).
- **Lane D:** `D07`, `D08`, `D09`, `D10`, `D11`, `D12`, `D13`, `D14`, `D15`.
- **Lane E:** `E04`, `E07`, `E08` (plus `G-INT-06` closed: `app/tests` `181/181` OK).
- **Lane F / S:** `F01`, `F02`, `F03`, `F04`, `F06`, `F07`, `F08`, `S03`.

## 3. External Blockers (honestly open)
- Practicing CA sign-offs (`0/30` golden & `0/12` ITR; all `8` `claims.*` flags `false`).
- Official bare Gazette PDFs (`PRIMARY_TEXT_READ`), CBDT ERI registration & ITR JSON utility schemas (`H-2`).
- Oracle MySQL 8.4 testing, cloud KMS/TLS/HSTS/backups/prod benchmarks, Docker daemon (`DOCKER_DAEMON_DOWN`).
- DPDP counsel review (`SL1-12` Grievance Officer/Terms/Privacy/Hindi wording `H-7`), scanned PDF OCR, live payments/WhatsApp/GSTN/TRACES (`H-5`).
- Brand name decision `H-15` (`LowTax` currently kept; `ReduceTaxPe` flagged high trademark risk due to active `reducetax.in`).
