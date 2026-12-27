# TAXDESK RELAY HANDOFF - LATEST (R11, 27 Dec 2026, relay/integrate-r12)

Read this first, then read `contrib/RELAY/MASTER_PROMPT.md` (version M3) completely.
Hard rules (H1-H20): NEVER claim CA-approved, verified or filing-ready; independent CA counts stay `0/30` (golden) and `0/12` (ITR-form) and all 8 `claims.*` flags stay `false`. Synthetic data only (4 placeholder PANs, `example.invalid` emails). Sealed `taxdesk/` tree seal hash stays byte-identical (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`). Money is `Decimal`, never float. Push `relay/*` branches only (never `main`, never force-push).

## 1. How to run (offline; Windows: `python` instead of `python3`)
- Dev server: `python3 -I -B tools/run_dev.py` (Windows: `tools\run_dev.cmd`; `--check` to verify prereqs)
- Full safety net: `python3 -I -B integration/run_all_tests.py`
- Nightly mutations: `python3 -I -B integration/run_all_mutations.py --jobs 4 --timeout 300` (`46` scripts)
- Scanner: `python3 -I -B integration/scan_repo.py --all` (`CLEAN`, `0` findings on clean tree)
- Privacy probe: `python3 -I -B contrib/RELAY/starter/egress_probe.py <base url>` (`CLEAN`, `0` findings over `11` responses)
- Differential fuzz: `python3 -I -B integration/assurance/fuzz/fuzzer.py --long --seed 20261227` (`20,000/20,000` match, `0` mismatches)

## 2. ALL 13/13 `[P0]` WPs COMPLETED (`DONE_UNVERIFIED`, awaiting Team Lead `VERIFIED`)
- `A00` (safety net), `A18` (`ADR-016` one-product + `tools/run_dev`), `A02` (scanner `139 -> 0`, `39/39` & `23/23` mutants)
- `C17` (`autoca/backend/egress.py`, `61` routes, `9` closed schemas, `P3/P4/P6/P7/P11`, `egress_probe CLEAN`, `6/6 + 24/24` mutants, `138/138` autoca, `350/350` security)
- `A03` (`16` FY 2025-26 worked examples, honest `OFFICIAL_SUMMARY_READ` / `HAND_DERIVED` + `MEMORY_ONLY`)
- `A04` (independent zero-import linear NEW/OLD calculator, own `params/fy2526.json`, `25/25` `G01`-`G25` exact match, `8/8` mutants)
- `A05` (`ASSURANCE_RESULT_V1` schema + `route_assurance()` + sibling `assurance` wired into `integration/platform/router.py` & `app/api/openapi.json`; `46/46` platform, `15/15` OpenAPI)
- `A06` (`20,000/20,000` differential fuzz `seed=20261227`, `0` mismatches, `55.4s` `NOT_REPRESENTATIVE`)
- `D08` (Chromium 156 audit `360/768/1366` of both UIs, `DECISION_ONE_FRONTEND.md`, `JOURNEYS.md`, `BRIEF.md`)
- `D09` (`3`-tab Simple Mode shell + JS `PRO_ONLY_TABS` guard + header debloat)
- `D10` (`Haan / Nahi / Pata nahi` 3 gates, `H15` `NEEDS_INFO`, `H8` belated guard, EN/HI parity, `MICROCOPY.md`)
- `D11` (cleared all `7` HTML prefills, server `email_masked`, `30s`/tab/visibility/logout auto-hide, whole-rupee hero, `PERSONAL_DOM_PREFILL_LEAKS: []`, `143/143` autoca)
- `A01` (`contrib/RELAY/MUTATION_AUDIT.md`: **`46/46` scripts PASS, `1,594` planted, `1,585` killed, `9` doc_eq, `0` survivors**)

## 3. NEXT (P1 Lane)
- `A07` (Contract v1.1 freeze), `A08` (ITR form selection), `A09`/`A10` (CG/PRES/TRADER wiring), `A19` (dual-engine complex-case matrix), `D12`-`D15` (document upload review, states, design system, full Playwright DOM/privacy harness), `E04`/`E07`/`E08` (hygiene, SBOM, claims clean-up).

## 4. Known gaps / external blockers
- Practicing CA sign-offs remain `0/30` golden & `0/12` ITR; all `8` `claims.*` flags stay `false`.
- `ALLOWED_WARNING_CODES` in `integration/assurance/routing.py` stays empty until legal/CA review (`G05`/`G08`/`G09`/`G19`/`G21` route safely to `EXPERT_REVIEW`).
- `A18-G2` (`PATCH /api/v2/clients/{cid}` invalid status `422` before tenant `404`), `A18-G3` (`READY_FOR_FILING` enum cleanup in `store_v3.py`), `A18-G4` (root `README.md` waits for `E04`), `G-INT-06` (`app/tests` standalone failure).
- Bare Gazette PDFs (`PRIMARY_TEXT_READ`), Oracle MySQL 8.4 testing, cloud KMS/TLS/prod benchmarks, CBDT ERI/ITR schemas, DPDP counsel review, scanned PDF OCR, live payments/WhatsApp, and Docker daemon (`DOCKER_DAEMON_DOWN`).
