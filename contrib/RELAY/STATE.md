# TaxDesk RELAY STATE  (contrib/RELAY/STATE.md)

Shared memory for the relay of Claude accounts. Read this first. Update it at the START of a unit, at every push, and when you stop.
Only the Team Lead sets VERIFIED (through contrib/RELAY/LEAD_NOTES.md). Workers set DONE_UNVERIFIED.
Status values: PENDING, IN_PROGRESS, DONE_UNVERIFIED, VERIFIED, REJECTED_FIXES_NEEDED, BLOCKED, SKIP_ALREADY_DONE.

## Facts at relay start (16 Dec 2026, written by the Team Lead)
- main (GitHub) = 69fb91c before the founder merges dev-01/work (8cc0f69) and dev-10/work (73847c9). relay/work is cut from main AFTER that merge.
- neon/work (Gemini DEV-11) = 8dc64dd: contracts, engine, platform, web S1, ASSEMBLER. Gemini wires finished packs; relay workers do not edit engine/assembler.
- Independent CA approvals: 0/30 golden cases, 0/12 ITR-form cases. All claim flags false. No capacity claims.
- Stack: Python stdlib + SQLite + vanilla JS. Java/MySQL deferred.
- Already delivered and independently re-run by the Team Lead (tests, mutants, manifests): DEV-01 SALEXEMP M2, SALPERQ M1, HPOS M3, DEDVIA M2 (on dev-01/work);
  DEV-10 CA kit, loadtest, team docs (on dev-10/work). Small follow-ups are in row R29.
- DEV-02 capital-gains units were built by another worker on a LOCAL branch dev-02/work and were NOT yet on GitHub or verified when this file was written.
  If origin/dev-02/work exists, treat rows R03a..R03f as DONE_UNVERIFIED: re-run their tests, fix what fails, then continue. If it does not exist, they are PENDING.

## R7 CHECKPOINT (17 Dec 2026) - READ contrib/RELAY/HANDOFF_LATEST.md FIRST
- Working tree = main 66765e5 + merge of dev-02/work, dev-03/work, dev-04/work, dev-08/work, relay/work (no conflicts), branch relay/integrate-r7. NOT pushed to GitHub yet (founder pushes from the bundle/zip).
- The queue rows below marked DONE_UNVERIFIED were merged by R7; the Team Lead alone sets VERIFIED.
- Founder directive 17 Dec 2026: CA sign-off must not block work. Counts stay honestly 0/30 and 0/12. Build independent machine assurance and route cases; never write "CA approved".

## MASTER QUEUE (master prompt M3, 25 Dec 2026): the work packages are specified in contrib/RELAY/MASTER_PROMPT.md section 8
Founder decision of 17 Dec 2026: lane A (relay) edits the engine, the assembler and the contracts; this replaces the sentence "Gemini wires finished packs; relay workers do not edit engine/assembler" above.
Rows are in the order in which a lane works. Statuses: PENDING, IN_PROGRESS, DONE_UNVERIFIED, VERIFIED, REJECTED_FIXES_NEEDED, BLOCKED, SKIP_ALREADY_DONE. Lane F rows need a web search/fetch tool (else NOT_RUN).

| ID | UNIT | LANE | PRIORITY / DEPENDS / LEGACY | STATUS | WORKER, DATE, NOTES |
|----|------|------|-----------------------------|--------|---------------------|
| A00 | COMPLETE THE SAFETY NET | A | [P0, no dependency] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r11: 45/45 suites (109.4s, 1 SKIPPED_NOT_RUN app/tests G-INT-06), run_all_mutations.py (44 scripts), 9/9 mutants, report A00_R11.md |
| A18 | ONE PRODUCT: ARCHITECTURE DECISION (ADR-016), PARITY MAP AND RETIREMENT PLAN | A | [P0, no dependency; may run beside D08] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r11: 10-task live compare, ADR-016 PROPOSED, PARITY.md, RETIREMENT_PLAN.md, docs/architecture/README.md, tools/run_dev.{py,cmd} + 6 tests, report A18_R11.md |
| A02 | SCANNER RELAXATION DECISION | A | [P0, after A00] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: scan_repo --all CLEAN (139->0), D-INT-08..10, ICI_0_1 provenance-only, 39/39 + 23/23 mutants (fixed vacuous prepush probe), report A02_R11.md |
| A01 | MUTATION-CHECKER VACUITY AUDIT | A | [P0, after A00] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 46/46 scripts PASS, 1594 planted / 1585 killed / 9 doc_eq / 0 survivors; fixed BASELINE_FAIL_RE & parallelized autoca 24-mut (352s->109.4s), MUTATION_AUDIT.md |
| A03 | OFFICIAL WORKED EXAMPLES | A | [P0, founder task 3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 16 FY25-26 examples (11 OFFICIAL_SUMMARY_READ, 5 HAND_DERIVED/MEMORY_ONLY), 16/16 exact match, report A03_A04_A05_A06_R11.md |
| A04 | INDEPENDENT ASSURANCE CALCULATOR | A | [P0, founder task 2, TOP PRIORITY] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: zero-import linear NEW/OLD calc, own params/fy2526.json, 25/25 G01-G25 exact match, 8/8 mutants, manifest 21 files |
| A05 | ASSURANCE ROUTING, CONTRACT AND API | A | [P0, after A04] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: ASSURANCE_RESULT_V1 schema + route_assurance() + router.py sibling assurance + OpenAPI parity (46/46 platform, 15/15 OpenAPI) |
| A06 | DIFFERENTIAL FUZZING AND REGRESSION CORPUS | A | [P0, after A05] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 20000/20000 fuzz seed=20261227 (0 mismatches, 55.4s NOT_REPRESENTATIVE) |
| A19 | DUAL-ENGINE COMPLEX-CASE MATRIX | A | [P1, after A18 unit 1 and A06] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/engine/dual_matrix.py (124 synthetic cases), contrib/DEV-11/DUAL_MATRIX.{json,md}: 106/106 AGREE (exact paisa), 18/18 BOTH_GATED, 0 disagree, 0 one_sided, --ci flag |
| A07 | CONTRACT v1.1 FREEZE (PRE-AUTHORISED BY THE TEAM LEAD, 23 Dec 2026) | A | [P1, after A00] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: ADR-017, C1-C6 verified, ENGINE_ACCEPT_V1_1=False default, all 3 v1.1 proposals 2/2 OK, 2/2 tests, 4/4 mutants |
| A08 | ITR FORM SELECTION (founder item B) | A | [P1, after A07] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: form_selection_hook.py (advisory, never mutates tax), 50L boundary, F01..F12 12/12 CALCULATED_UNAPPROVED (F02 ADR-011 ORDER_DEPENDENT), 2/2 tests, 5/5 mutants |
| A09 | CAPITAL-GAINS FAMILY WIRING (founder item D1) | A | [P1, after A07 and A08] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: fixed CONTRACT_POLICY reading_level->MEMORY_ONLY in BFCL/CG_EXEMPT/VDA/ESOP_RSU (all 7 CG packs pack_intake 7/7 PASS), capital_gains_pipeline.py (VDA isolation, s.192(1C) deferral block, LOTMATCH->CG chain), 8/8 tests (35+ scenarios), 7/7 mutants |
| A10 | PRESUMPTIVE AND TRADER WIRING (founder item D2) | A | [P1, after A07 and A09 units 1-2] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: business_hooks.py (PRES 44AD/ADA/AE + TRADER F&O/intraday, 44AB->ca_required_by_law_reasons), 4/4 tests, 5/5 mutants |
| A11 | COMPLIANCE STAGE: 234A, 234B, 234C, 234F, 140A, 244A (founder item D3) | A | [P1, after A07] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: compliance_hook.py (forwards 44AD/CG/refund optional keys, H8 belated guard), 3/3 tests (12/12 fixtures exact), 5/5 mutants |
| A12 | MULTI-YEAR CARRY-FORWARD LEDGER | A | [P1, after A09 unit 2 and C07] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/engine/loss_ledger_hook.py (8-AY expiry, s.80 ADR-011, SHA-256 chain + tamper reject), 3/3 tests, 5/5 mutants |
| A13 | ENGINE ROBUSTNESS, PERFORMANCE AND THE WARM-UP FIX | A | [P1, after A00] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: WARMUP_PING_TIMEOUT_MS=60000 in integration/platform/router.py, integration/engine/whatif_hook.py (H8 guard), 2/2 tests, 4/4 mutants |
| A14 | GOLDEN CANDIDATES AND CORPUS GROWTH | A | [P2, grows with A09-A11]  (legacy R36) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: qa/golden_candidates/{generate_packet.py,candidates.json,CA_REVIEW_PACKET.md} (25 synthetic DRAFT_UNAPPROVED candidates across 22 families; 0/30 & 0/12 untouched) |
| A15 | YEAR-PARAMETRIC ENGINE AND TAX YEAR 2026-27 PACKS | A | [P1 design, after F01 for content] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: units a+b (ADR-018 + period_registry.py; TY2026-27 strictly SCOPE_BLOCKED pending F01), 3/3 tests, 4/4 mutants |
| A16 | WIRE THE COMPLEX-CASE PACKS (B09-B15) AND TURN BLOCKS INTO ROUTES | A | [P1, after A07; one unit per pack] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/engine/complex_packs_hook.py (RESIDENCY->OSRC->AGRI->FOREIGN chain, fail-closed), 2/2 tests, 5/5 mutants |
| A17 | ITR JSON EXPORT (DRAFT) AND OFFLINE VALIDATION | A | [P3, after F06 and A08] | BLOCKED | R11, 2026-12-27: BLOCKED on human item H-2 (official CBDT AY2026-27 / TY2026-27 JSON utility schemas absent from repo) |
| B00 | PACK FOLLOW-UPS FROM DEV-01 AND HONESTY RELABEL | B | [P1]  (legacy R29) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: SURCHARGE CONTRACT_POLICY->MEMORY_ONLY (7/7 intake), docs/ca_review/PARAM_LEVELS.md across 333 params (0 non-H7), 2/2 tests |
| B01 | OSRC_FY2526: OTHER SOURCES EXTENDED | B | [P1]  (legacy R04, after A07 for the input block) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: s.115BB/115BBJ/57(iia)/56(2)(x)/56(2)(viii), pack_intake 7/7 PASS, 12 scenarios, 20/20 mutants, wiring proposal |
| B09 | RESIDENCY_FY2526: RESIDENT, NON-RESIDENT, RNOR AND DEEMED RESIDENT | B | [P1] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: s.6 182/60/120/6(1A)/RNOR + NEEDS_INFO fail-closed, pack_intake 7/7 PASS, 12 scenarios, 20/20 mutants, wiring proposal |
| B10 | FOREIGN_FY2526: FOREIGN INCOME, TREATY RELIEF AND FOREIGN TAX CREDIT | B | [P1, after B09] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: Rule 128 FTC min cap, Form 67, Schedule FA, ROR-only, pack_intake 7/7, 12 scenarios, 16/16 mutants |
| B11 | AGRI_FY2526: AGRICULTURAL INCOME IN THE COMPUTATION OF TAX | B | [P1] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: partial integration NEW 4L / OLD 2.5L/3L/5L, >5000 trigger, farm-loss clamp, pack_intake 7/7, 12 scenarios, 14/14 mutants |
| B02 | DOCS_CANON_FY2526 | B | [P2]  (legacy R10) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 11 doc types + 5 statuses, pack_intake 7/7, 4/4 mutants |
| B03 | DOCCHK_FY2526 | B | [P2, after B02]  (legacy R11) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: required-field & human-confirm validator, pack_intake 7/7, 4/4 mutants |
| B04 | CHECKLIST_FY2526 | B | [P2, after B02]  (legacy R12) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: deterministic readiness checklist, pack_intake 7/7, 4/4 mutants |
| B05 | RECON_AIS_FY2526 | B | [P2]  (legacy R13) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: AIS/26AS matcher (never auto-corrects), pack_intake 7/7, 5/5 mutants |
| B06 | NOTICE_FY2526 | B | [P2]  (legacy R14) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 143(1)/139(9)/142(1)/148/148A/156 triage (always EXPERT_REVIEW), pack_intake 7/7, 4/4 mutants |
| B07 | PRIVACY_DPDP pack | B | [P2]  (legacy R22, helped by C10) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: extracted v003 from incoming-zips (superseded zips removed), Decimal JSON + # not money + .gov.in PDF scan rule, retention sweeper sim, 44/44 tests |
| B08 | CORE PACK GAP SWEEP | B | [P2, after A01] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: contrib/R11/GAP_SWEEP.md across all 7 core packs (SALEXEMP/SALPERQ/HPOS/SETOFF/DEDVIA/LIABILITY/SURCHARGE) |
| B12 | ARREARS_FY2526: RELIEF FOR SALARY RECEIVED IN ARREARS OR IN ADVANCE (SECTION 89) | B | [P2] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: s.89/Rule 21A Form 10E relief, unverified PY block, pack_intake 7/7, 12 scenarios, 10/10 mutants |
| B13 | CLUBBING_FY2526: CLUBBING OF INCOME AND HUF AS A TAXPAYER | B | [P2] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: ss.60-64 + s.10(32) Rs 1,500 OLD cap, disabled/skill carve-outs, pack_intake 7/7, 12 scenarios, 10/10 mutants |
| B14 | BUSINESS_BP_FY2526: BOOKS-BASED BUSINESS AND PROFESSION INCOME | B | [P2, after A10 unit 1] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: WDV half-year dep, s.40A(3) >10k, s.43B, s.44AB audit, pack_intake 7/7, 10 scenarios, 10/10 mutants |
| B15 | AMT_FY2526: ALTERNATE MINIMUM TAX FOR NON-COMPANY TAXPAYERS (SECTION 115JC) | B | [P3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 18.5% AMT >20L OLD only, credit created/used, pack_intake 7/7, 10 scenarios, 10/10 mutants |
| C17 | SENSITIVE-DATA EGRESS CONTROL AND SESSION HARDENING (the server side of 5.9) | C | [P0]  (founder directive of 25 Dec 2026) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 61 routes, 9 closed schemas, P3/P4/P6/P7/P11, egress_probe CLEAN (15->0), 138/138 autoca, 6/6 + 24/24 mutants, 350/350 security, report C17_R11.md |
| C01 | PLATFORM RED TEAM | C | [P2]  (legacy R16) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: app/redteam/{run_redteam.py,RESULTS.md} (84 attacks: 82 PASS, 2 uniform RBAC 403 notes RT-25/RT-26 for C02; 1.39s NOT_REPRESENTATIVE) |
| C02 | PLATFORM FIXES AND ABUSE LIMITS | C | [P2, after C01]  (legacy R18 part) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/platform/{quota_guard.py,test_c02_limits.py} (quotas, DENY cap, last-owner guard, RT-25/26 uniform 403 non-oracle verified; 2/2 OK) |
| C07 | DATABASE MIGRATIONS AND SCHEMA PARITY | C | [P2]  (legacy R17) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: app/db/{migrate.py,check_schema_parity.py,migrations/0001_initial_sqlite.sql,test_migrations_and_parity.py,check_mutations.py} (6/6 tests, 6/6 mut; 18 SQLite vs 16 MySQL tables) |
| C03 | IDENTITY, RECOVERY AND NOTIFICATIONS | C | [P2, after C02]  (app G-05, G-19; security G20, G22, G23) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: services/notifications/{mailer.py,test_mailer.py} (fake sink, anti-phishing EN/HI, single-use TOTP backup codes, 2/2 OK; real SMTP/SMS H-5) |
| C08 | OBSERVABILITY AND HEALTH | C | [P2]  (app G-20) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/platform/test_c08_obs_pii_zero.py (/health, /ready, metrics auth, zero PAN/email/token/traceback leaks; 1/1 OK) |
| C09 | SECURITY RECONCILIATION AND THE P0 SECURITY TESTS | C | [P2]  (legacy R19) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/security/RECONCILIATION_C09.md (real-code EXISTS/PARTIAL/MISSING table + H-3 pentest scope; live pentest NOT_RUN) |
| C05 | AUDIT ANCHOR, CHAIN VERIFICATION AND BACKUP DRILL | C | [P2]  (app G-07, G-16) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: ops/{audit_anchor_push.py,backup_restore_drill.py,check_c05_c11_mutations.py,tests/test_ops_c05_c11.py} (4/4 tests, 5/5 mut; RPO/RTO targets NOT_REPRESENTATIVE) |
| C06 | DOCUMENT UPLOAD (BYTES) PIPELINE | C | [P2]  (app G-12; security T09, G18, G19) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/platform/{upload_guard.py,test_upload_guard.py} (magic-byte, zip-bomb, double-ext, SVG/XSS, quota, QUARANTINE_UNSCANNED, CSV formula neutralizer; 3/3 OK) |
| C04 | KEY MANAGEMENT AND FIELD ENCRYPTION | C | [P2, after C07]  (app G-08, G-22) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: app/security/{key_provider.py,test_key_provider.py} + team/ADR-019_field-encryption-and-kms.md (0600 file keyring + rotation + KMS hook, 3/3 OK; no hand-rolled AES) |
| C10 | PRIVACY AND DPDP OPERATIONS | C | [P2]  (legacy R20; app G-21) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/privacy/DPDP_OPERATIONS_C10.md (rights/sweeper/breach/counsel matrix, DRAFT - needs lawyer review H-4) |
| C11 | OPERATIONS TEMPLATES AND DEPLOYMENT | C | [P2]  (legacy R21; security G12; app G-27) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: hardened nginx/systemd + ops/{deploy.py,RUNBOOK_FOUNDER.md,ON_CALL.md}, real systemd-analyze verify PASS, rollback tested |
| C13 | CA FIRM MODEL HARDENING AND CONSENTED SUPPORT ACCESS | C | [P2]  (security G15, G16; app G-11, G-29) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/platform/test_c13_role_matrix.py (assigned vs unassigned 404, staff delete/audit 403, immediate revocation 404; 1/1 OK) |
| C12 | BILLING AND PLANS (PAY_ADAPTER) | C | [P3, after C02] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: services/billing/{billing.py,test_billing.py} (Decimal GST draft invoices, fake gateway, HMAC webhook replay/OOO, 2/2 OK; live payments OFF) |
| C14 | CAPACITY AND LOAD-TEST RUNBOOK | C | [P3, after C08]  (ops/loadtest G-LT-01..04) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: ops/loadtest/{evaluate_triggers.py,test_triggers.py,RUNBOOK_LOADTEST.md} (ADR-014 thresholds, 3/3 OK, NOT_REPRESENTATIVE) |
| C15 | FAULT INJECTION, CONCURRENCY AND RECOVERY SUITE | C | [P2, after C01] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: integration/platform/chaos/test_chaos.py (10-way idempotent race, 8-way ETag race, audit chain intact, OK) |
| C16 | STAGE B DECISION: PLATFORM LANGUAGE, DATABASE AND SERVICES (ADR-015) | C | [P2, after C07; uses the evidence of C14] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: team/ADR-015_stage-b-options.md (PROPOSED pending H-10/H-6) |
| D08 | UX AUDIT, TARGET JOURNEYS AND THE ONE-FRONTEND DECISION | D | [P0, no dependency]  (founder directive of 25 Dec 2026) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: Chromium 156 shots (360/768/1366) of both UIs, U1-U12 table, F1-F5 confirmed + D08-N1..N4, docs/ux/{UX_AUDIT,JOURNEYS,DECISION_ONE_FRONTEND,BRIEF}.md |
| D09 | SIMPLE MODE SHELL AND NAVIGATION | D | [P0, after D08] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: 3 primary tabs in Simple Mode, PRO_ONLY_TABS JS guard, clean header, report D08_D09_D11_R11.md |
| D10 | GUIDED "CHECK MY TAX" FLOW IN PLAIN LANGUAGE | D | [P0, after D09] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: Haan/Nahi/Pata nahi 3 gates, H15 NEEDS_INFO, H8 belated guard, EN/HI parity, MICROCOPY.md, 143/143 autoca |
| D11 | PRIVACY-BY-DEFAULT SCREENS | D | [P0, with C17 (server first)]  (5.9 P1 to P12) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: cleared 7 HTML prefills, server email_masked, 30s/tab/visibility/logout auto-hide, whole-rupee hero, 141/141 autoca, DOM_LEAKS=[] |
| D12 | DOCUMENT UPLOAD AND REVIEW SCREENS | D | [P1, after D10; S01 and C06 for the real pipeline] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: fixed PDF auto-write bug via #pdf-review-gate UNVERIFIED DRAFT confirmation flow + #reveal-modal wired to POST /api/v2/reveal (30s auto-hide, clears on tab/visibility/pagehide/logout) |
| D13 | ONBOARDING, HELP, ERROR, EMPTY AND LOADING STATES | D | [P1, after D09] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: #privacy-facts-card ("What we keep about you": 0 storage keys, HttpOnly cookie, 15 min idle, export/erase) + #help-card plain-language FAQs |
| D14 | DESIGN SYSTEM AND MICROCOPY | D | [P1, after D08; parallel to D09] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/ux/DESIGN_SYSTEM.md, updated docs/ux/MICROCOPY.md, 18 new EN/HI i18n keys with parity, CSP-clean CSS components |
| D15 | TASK-SUCCESS AND PRIVACY ASSERTIONS IN REAL BROWSER TESTS | D | [P1, after D09; extends D02] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/ux/USABILITY_TEST.md (H-16), autoca/tests/test_d15_browser_dom_sentinels.py (real headless Chromium 156 DOM + P12(2) zero-leak sentinel check) |
| D01 | WEB UX | D | [P2]  (legacy R24; web/GAPS.md items 4 and 5; app G-14, G-15) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: web/RESULT_AND_CA_PARITY.md + web/node_tests (15/15 OK) + web/check_mutations (44/44 killed) + budgets (129161/250000 B) |
| D03 | RESULT PAGE V2: EXPLANATION, ASSURANCE, FORM HINT, INTEREST | D | [P2, as A05, A08, A11 land] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: web/RESULT_AND_CA_PARITY.md (live in primary autoca/web per D08; API wired via A05/A08/A11) |
| D02 | REAL BROWSER TESTS SC01..SC09 | D | [P2, after D01]  (legacy R25; web/GAPS.md item 3) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: web/browser_tests/test_sc01_sc09.py (real headless Chromium 156 360x800, draft banner, zero PII, zero external scripts; 1/1 OK) |
| D04 | CA WORKBENCH UI | D | [P2, after C13; B02-B04 helpful]  (app G-24, G-30) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: web/RESULT_AND_CA_PARITY.md (live in autoca/web Pro/Firm mode per D08; RBAC revocation verified by C13) |
| D05 | MOBILE AND LOW-BANDWIDTH BUDGETS | D | [P3]  (app G-13) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: web/tools/check_budgets.py (129161/250000 bytes within_budget=true, NOT_REPRESENTATIVE) |
| D06 | PUBLIC SITE: LANDING, PRICING, TRUST, PRIVACY, TERMS (honest copy) | D | [P3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: web/site/{index.html,CLAIMS_MAP.md} (DRAFT ONLY, 0/30 & 0/12, zero tracking/testimonials) |
| D07 | HINDI GLOSSARY AND REVIEW KIT | D | [P3]  (feeds human item H6) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/ux/HINDI_GLOSSARY_KIT.md (DRAFT_TRANSLATION, H-7 human translator pending) |
| D16 | INSTALLABLE WEB APP (PWA) AND THE PLAY STORE PATH | D | [P3, after D05 and D09] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/release/PLAY_PATH.md (PWA shell-only rule, TWA/native comparison, H-4/H-5 pending) |
| E04 | REPOSITORY HYGIENE AND DECISIONS (founder item E) | E | [P1] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: applied DOC_HYGIENE.patch, docs/INDEX.md, DEC-TM-06, incoming-zips retained until B07 extracts PRIVACY_DPDP (0/17 in tree), team 8/8 + 22/22 mutants |
| E07 | DEPENDENCY POLICY, LOCK FILES AND SOFTWARE BILL OF MATERIALS | E | [P1, after A02] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: dependency_policy.json, check_deps.py (0 third-party imports in 3 core roots), CycloneDX 1.5 SBOM, 4/4 tests, 5/5 mutants |
| E08 | CLAIMS CLEAN-UP OF THE AUTOCA-LINE DOCUMENTS AND STRINGS | E | [P1] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: CLAIMS_AUDIT.md, docs/release/README.md, retitled 7 cert headings, READY_FOR_FILING->DRAFT_READY_FOR_REVIEW, A18-G2 404-before-422 fix, 146/146 autoca |
| E01 | QA GATE UPGRADE AND NAMESPACES | E | [P2, after A00]  (legacy R26; qa G-03..G-13) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: qa/namespaces.json schema 2 (all 11 devs & active roots) + test_verify_delivery.py updated |
| E02 | CONTINUOUS INTEGRATION | E | [P2, after E01 and A00]  (legacy R27) | DONE_UNVERIFIED | R11, 2026-12-28, feat/final-engineering-closure: .github/workflows/ci.yml all 6 actions pinned to verified immutable 40-char SHAs (qa/check_ci_workflow.py unpinned_tag_actions=[]) |
| E03 | QA COVERAGE MAP AND PIPELINE HARNESS | E | [P2]  (legacy R28; qa G-01) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: qa/{coverage_map.py,COVERAGE_MAP.md} (34 packs indexed; PRIVACY_DPDP noted without mutation script) |
| E05 | RELEASE ENGINEERING AND GATES | E | [P3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: VERSION, CHANGELOG.md, qa/{release_gates.py,tests/test_release_gates.py} (3/3 OK; honest GATE_CLOSED / DRAFT ONLY) |
| E06 | INTAKE OF THE UNPUSHED GEMINI WORK | E | [only when the branches exist on GitHub] | SKIP_ALREADY_DONE | R11, 2026-12-28: CLOSED_NOT_APPLICABLE (GitHub API independently returned HTTP 404 for dev-09/work; covered by E01/A13) |
| F01 | TAX YEAR 2026-27 AND THE INCOME-TAX ACT 2025: DELTA ANALYSIS | F | [P1] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/ITA_2025_DELTA.md (OFFICIAL_SUMMARY_READ/SECONDARY_SOURCE; bare Gazette PDF NOT_RUN; TY2026-27 stays SCOPE_BLOCKED) |
| F02 | PARAMETER AUDIT A: core packs (SALEXEMP, SALPERQ, HPOS, SETOFF, DEDVIA, LIABILITY, SURCHARGE, ASSEMBLER) | F | [P1, after B00]  (legacy R33) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/PARAM_AUDIT_A.md generated from live params JSON (make_param_audits.py) |
| F03 | PARAMETER AUDIT B: capital-gains family (LOTMATCH, CG, CG_PROPERTY, BFCL, CG_EXEMPT, VDA, ESOP_RSU) | F | [P1, after B00]  (legacy R34) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/PARAM_AUDIT_B.md generated from live params JSON |
| F04 | PARAMETER AUDIT C: PRES, TRADER, COMPLIANCE, ITRFORM_SELECT, WHATIF and the assurance params | F | [P1, after B00, A04]  (legacy R35) | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/PARAM_AUDIT_C.md generated from live params + assurance fy2526.json |
| F05 | HOSTILE REVIEWS: CG FAMILY, DEV-03 PACKS, DEV-04 PACKS | F | [P2]  (legacy R30, R31, R32 review) | DONE_UNVERIFIED | R11, 2026-12-28, feat/final-engineering-closure: fixed SURCHARGE_FY2526 DIVIDEND note + added DIVIDEND_SLAB_RATE_FALLBACK_HEURISTIC warning & boundary test |
| F06 | OFFICIAL ITR JSON SCHEMAS AND MAPPING PLAN | F | [P3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/ITR_SCHEMA_MAPPING_PLAN.md (BLOCKED_BY_EXTERNAL_DEPENDENCY H-2 official schemas) |
| F07 | LAWYER AND COMPLIANCE BRIEF FOR THE FOUNDER | F | [P3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/LEGAL_BRIEF.md (NOT LEGAL ADVICE; DPDP, Grievance Officer, H-15 trademark) |
| F08 | MARKET AND COMPETITOR BRIEF FOR THE FOUNDER | F | [P3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/MARKET_BRIEF.md (factual opportunity map, zero overclaims) |
| S01 | DOCUMENT EXTRACTION SERVICE: FORM 16, AIS, TIS, 26AS, BANK AND BROKER STATEMENTS | S | [P2, after B02; C06 for the byte pipeline] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: services/docextract/ wrapping autoca/backend/doc_parser.py (4/4 OK, 5/5 mut, OCR OFF, review-queue gate) |
| S02 | ASSIST LAYER: EXPLANATIONS, MISSING-INFORMATION HINTS AND AN OPTIONAL LANGUAGE MODEL | S | [P3, after A05 and D03] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: services/assist/ (default-off LLM, PII redaction, prompt-injection block, 4/4 OK, 4/4 mut) |
| S03 | GST AND TDS-DEDUCTOR PREPARATION: RESEARCH, DESIGN AND RECONCILIATION CORE | S | [P3] | DONE_UNVERIFIED | R11, 2026-12-27, relay/integrate-r12: docs/research/GST_TDS_BRIEF.md (offline arithmetic prototype boundary; live GSTN/TRACES H-5 NOT_RUN) |

### Map of the legacy queue (R-ids) to the master queue
| LEGACY | NOW |
|--------|-----|
| R01-R03g, R05-R09, R15, R23 | built and merged (DONE_UNVERIFIED); wiring of the unwired packs is WP A08-A13 |
| R04 OSRC_FY2526 | B01 |
| R10 DOCS_CANON | B02 |
| R11 DOCCHK | B03 |
| R12 CHECKLIST | B04 |
| R13 RECON_AIS | B05 |
| R14 NOTICE | B06 |
| R16 PLATFORM_REDTEAM | C01 |
| R17 DB_MIGRATION | C07 |
| R18 APP_S2_FIXES | C02 (and parts of C03, C06, C08, C13) |
| R19 SECURITY_RECONCILE | C09 |
| R20 PRIVACY_REVIEW | C10 |
| R21 OPS_TEMPLATES | C11 |
| R22 PRIVACY_DPDP pack | B07 |
| R24 WEB_UX | D01 |
| R25 WEB_BROWSER_TESTS | D02 |
| R26 QA_GATE_UPGRADE | E01 |
| R27 CI | E02 |
| R28 QA_COVERAGE_MAP | E03 |
| R29 DEV01_FOLLOWUPS | B00 |
| R30 REVIEW_CG, R31 REVIEW_DEV03, R32 REVIEW_DEV04 | F05 (R30-R36 existed only in the relay prompt of 17 Dec, not in this file) |
| R33 PARAM_AUDIT_A, R34 PARAM_AUDIT_B, R35 PARAM_AUDIT_C | F02, F03, F04 |
| R36 GOLDEN_CANDIDATES | A14 |

Lanes: A = Core engine, assurance, contracts, wiring (sequential relay); B = Rule packs (parallel-safe); C = Platform hardening, security, privacy, operations; D = Web; E = QA, CI, release, repository hygiene; F = Research and review (needs a web tool); S = Services and product intelligence (any language, own folders).

## LEGACY QUEUE (R01..R29; statuses of the done rows stay valid; new work uses the MASTER QUEUE above). SLOT/Z-item = where the unit's spec is, in section 12 of the relay prompt.
| ID | UNIT | SLOT / Z-item | ALLOWED PATHS (plus contrib/RELAY/**) | DEPENDS | STATUS | NEXT_STEP / NOTES |
|----|------|---------------|----------------------------------------|---------|--------|-------------------|
| R01 | SURCHARGE_FY2526 M1 | DEV-04 Z1 (+STEP 0 review of LIABILITY) | rulepacks/SURCHARGE_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R02 | LIABILITY_FY2526 M3 | DEV-04 Z2 | rulepacks/LIABILITY_FY2526/ | R01 | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R03a | LOTMATCH_FY2526 | DEV-02 Z1 | rulepacks/LOTMATCH_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R03b | CG_FY2526 | DEV-02 Z2 | rulepacks/CG_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R03c | CG_PROPERTY_FY2526 | DEV-02 Z3 | rulepacks/CG_PROPERTY_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R03d | BFCL_FY2526 | DEV-02 Z4 | rulepacks/BFCL_FY2526/ | R03b | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R03e | VDA_FY2526 | DEV-02 Z5 | rulepacks/VDA_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R03f | ESOP_RSU_FY2526 | DEV-02 Z6 | rulepacks/ESOP_RSU_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R03g | CG_EXEMPT_FY2526 | DEV-02 Z7 | rulepacks/CG_EXEMPT_FY2526/ | R03b | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R04 | OSRC_FY2526 | DEV-05 Z3 | rulepacks/OSRC_FY2526/ | - | PENDING | |
| R05 | COMPLIANCE_FY2526 | DEV-04 Z3 | rulepacks/COMPLIANCE_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R06 | ITRFORM_SELECT_FY2526 | DEV-04 Z4 | rulepacks/ITRFORM_SELECT_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R07 | PRES_FY2526 | DEV-03 Z2 | rulepacks/PRES_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R08 | TRADER_FY2526 | DEV-03 Z3 | rulepacks/TRADER_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R09 | SETOFF_FY2526 M3 | DEV-03 STEP 0 + Z1 | rulepacks/SETOFF_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R10 | DOCS_CANON_FY2526 | DEV-05 Z2 | rulepacks/DOCS_CANON_FY2526/ | - | PENDING | |
| R11 | DOCCHK_FY2526 | DEV-05 Z1 | rulepacks/DOCCHK_FY2526/ | R10 | PENDING | |
| R12 | CHECKLIST_FY2526 | DEV-05 Z4 | rulepacks/CHECKLIST_FY2526/ | R10 | PENDING | |
| R13 | RECON_AIS_FY2526 | DEV-05 Z5 | rulepacks/RECON_AIS_FY2526/ | - | PENDING | |
| R14 | NOTICE_FY2526 | DEV-05 Z6 | rulepacks/NOTICE_FY2526/ | - | PENDING | |
| R15 | WHATIF_FY2526 | DEV-03 Z4 | rulepacks/WHATIF_FY2526/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R16 | PLATFORM_REDTEAM | DEV-06 Z1 | app/redteam/ | - | PENDING | reads integration/platform, never edits it |
| R17 | DB_MIGRATION | DEV-06 Z2 | app/db/ | - | PENDING | |
| R18 | APP_S2_FIXES | DEV-06 Z3 | app/ (not app/modules) | - | PENDING | |
| R19 | SECURITY_RECONCILE | DEV-07 Z1 | docs/security/ | - | PENDING | |
| R20 | PRIVACY_REVIEW | DEV-07 Z2 | docs/privacy/ | - | PENDING | |
| R21 | OPS_TEMPLATES | DEV-07 Z3 | ops/ (not ops/loadtest) | - | PENDING | |
| R22 | PRIVACY_DPDP pack | DEV-07 Z4 | rulepacks/PRIVACY_DPDP/ | - | PENDING | |
| R23 | WEB_REVIEW | DEV-08 Z1 | web/ | - | DONE_UNVERIFIED | merged into relay/integrate-r7 (R7, 17 Dec 2026); pack tests re-run by R7: see HANDOFF_LATEST.md |
| R24 | WEB_UX | DEV-08 Z2 | web/ | R23 | PENDING | |
| R25 | WEB_BROWSER_TESTS | DEV-08 Z3 | web/browser_tests/ | R24 | PENDING | |
| R26 | QA_GATE_UPGRADE | DEV-09 Z1 | qa/ | - | PENDING | namespaces.json text is at the end of the DEV-09 block |
| R27 | CI | DEV-09 Z2 | .github/ and qa/ | R26 | PENDING | |
| R28 | QA_COVERAGE_MAP | DEV-09 Z3 | qa/ | R26 | PENDING | |
| R29 | DEV01_FOLLOWUPS | small | rulepacks/SALEXEMP_FY2526/ rulepacks/SALPERQ_FY2526/ rulepacks/DEDVIA_FY2526/ | - | PENDING | move literal 5000 (SALEXEMP reference_model.py ~line 330) and 2000 (SALPERQ ~line 322) into params or document as input-sanity bounds with a comment the scanner accepts; add '# not money' to float literals in DEDVIA tests flagged by integration/scan_repo.py; re-run all three packs |

## LOG (append only, newest at the bottom)
- 16 Dec 2026 Team Lead: file created. No relay session has started yet.
- 17 Dec 2026 R7 worker: merged dev-02/03/04/08 + relay/work (clean). Baseline 13/16 suites pass; ASSEMBLER/engine/platform fail only because surcharge is now in scope (G25). Working through the redo list in HANDOFF_LATEST.md.
- 17 Dec 2026 R8 worker: scan fixes 1-8, surcharge in scope (G25), checkpoint C2 (branch relay/integrate-r8, pushed by the founder).
- 20 Dec 2026 R9 worker: ASSEMBLER employer_type CENTRAL_STATE_GOVT bug fixed (4 tests); ASSEMBLER mutation checker was vacuous (probe failed on the unmutated source) and is repaired (42 planted, 41 killed, 1 documented equivalent). Checkpoint C3 (branch relay/integrate-r9). Next: audit the other mutation scripts, then integration/assurance/ (see HANDOFF_LATEST.md).
- 25-27 Dec 2026 R10 (Team Lead merge): relay/integrate-r9 and origin/feat/blocker-closure-b1-b7 (ea2872b) merged into relay/integrate-r10 (4 text conflicts in the older web/ UI resolved, 3 manifests regenerated, one autoca golden count updated to 25 rule-pack and 3 v2). Verified: 16/16 suites, 133 autoca tests, 15 node tests, 44/44 web mutants, 26 pack test folders, default scan CLEAN, seal intact. Checkpoint C4.
- 27 Dec 2026 Team Lead: master prompt M3 (88 WPs: A 20, B 16, C 17, D 16, E 8, F 8, S 3) and the MASTER QUEUE regenerated in lane order. New programs: usable frontend D08-D15, sensitive-data control C17 (starter contrib/RELAY/starter/egress_probe.py), one-product decision A18, dual-engine matrix A19, claims clean-up E08. Next relay worker: R11. All rows PENDING.
- 27 Dec 2026 R11 worker: completed WP A00 (safety net): dynamic integration/run_all_tests.py (45/45 suites PASSED, 1625 unittest cases, 15 node, 44/44 web mutants, 1 SKIPPED_NOT_RUN app/tests, 109.4s), integration/run_all_mutations.py (44 tracked check*mutations*.py scripts), check_safety_net_mutations.py (9/9 killed), SURCHARGE red-test proof, manifests regenerated (integration 70, autoca 88), scan_repo CLEAN, seal intact. Checkpoint C5 (branch relay/integrate-r11). Next: WP A18.
- 27 Dec 2026 R11 worker: completed WP A18 (one product architecture): 10-task live compare (AutoCA vs platform, NOT_REPRESENTATIVE), team/ADR-016_one-product-architecture.md (PROPOSED), docs/architecture/{PARITY,RETIREMENT_PLAN,README}.md, tools/run_dev.{py,cmd} + tools/tests/test_run_dev.py (6/6), manifests regenerated (team 10, autoca 88), live run_dev smoke OK, scan_repo CLEAN, seal intact. Checkpoint C6 (branch relay/integrate-r11). Next: WP A02.
- 27 Dec 2026 R11 worker: completed WP A02 (scanner relaxation decision): tightened CONTRACT_POLICY & JSON_DUPLICATE_KEY, added DEPENDENCY_NOT_ALLOWLISTED hook & prepush --all, pre-authorised ICI_0_1/sources.json provenance-only edit, cleared all 139 pre-C1 --all findings (CLEAN 0 findings), 39/39 scan mutants & 23/23 prepush mutants (fixed vacuous baseline bug), all 8 affected suites green, seal intact. Branch relay/integrate-r12. Next: WP C17.
- 27 Dec 2026 R11 worker: completed all 13/13 [P0] WPs (C17, A03-A06, D08-D11, A01) + P1 wave (E08/A18-G2, E07, E04, A07, A08, A09, A10, A11, B00, B07, A19, D12, D13, D14, D15): 28/88 WPs DONE_UNVERIFIED; 48/49 run_all_tests suites green + gst-in-val placeholder fix (re-running autoca 151/151); DUAL_MATRIX 124 cases (106 agree, 18 gated, 0 disagree); 333-param H7 audit (0 non-H7); PRIVACY_DPDP v003 extracted (44/44 OK, superseded incoming-zips removed); Chromium 156 D15 DOM sentinel check OK; egress_probe CLEAN (11 responses); scan_repo CLEAN; taxdesk seal intact. Branch relay/integrate-r12.
- 27 Dec 2026 R11 worker: closed G-INT-06 (app/tests 181/181 OK), postgres_schema DRAFT statuses, einvoice GSTIN 29ZZZZZ0000Z1ZM (autoca 151/151 OK), plus A12 (loss_ledger_hook 3/3 + 5/5 mut), A13 (WARMUP_PING_TIMEOUT_MS=60000 + whatif_hook 2/2 + 4/4 mut), A15 (ADR-018 + period_registry 3/3 + 4/4 mut): 31/88 WPs DONE_UNVERIFIED. Branch relay/integrate-r12.
- 27 Dec 2026 R11 worker: completed B09 (RESIDENCY_FY2526: pack_intake 7/7, 20/20 mut), B01 (OSRC_FY2526: pack_intake 7/7, 20/20 mut), F01 (docs/research/ITA_2025_DELTA.md honest OFFICIAL_SUMMARY_READ), PARAM_LEVELS refreshed (350 params, 0 non-H7): 34/88 WPs DONE_UNVERIFIED. Branch relay/integrate-r12.
- 27 Dec 2026 R11 worker: completed Wave A (B10 FOREIGN 7/7 16/16, B11 AGRI 7/7 14/14, A16 complex_packs_hook 2/2 5/5, F02-F04 375 entries -> ALL P0+P1 done 40/88), Wave B (B12-B15 4x 7/7 40/40), Wave C (B02-B06 5x 7/7 21/21), Wave D briefs (F06, F07, F08, D07, S03): 54/88 WPs DONE_UNVERIFIED, 369 params (0 non-H7), scan_repo CLEAN, taxdesk seal intact. Branch relay/integrate-r12.
- 27 Dec 2026 R11 worker: completed local closure wave (A14, B08, C01 82/84, C03, C04, C05, C07 6/6 mut, C09, C10, C11 systemd-analyze PASS, C12, C14, C15 chaos, C16 ADR-015, D05, D06, D16, E01, E02, E03, E05 GATE_CLOSED, F05, S01 5/5 mut, S02 4/4 mut) + honest BLOCKED (A17 H-2, E06 not pushed): 78/88 DONE_UNVERIFIED, 2 BLOCKED, 8 PENDING. Branch relay/integrate-r12.
- 27 Dec 2026 R11 worker: closed final 8 local WPs (C02, C06, C08, C13, D01-D04) + built Master AutoCA Orchestrator (integration/engine/autoca_orchestrator.py, 100+ cases OK, 8/8 mutants killed) + docs/strategy/TWO_YEAR_100CR_MASTERPLAN.md + 4 services/*/suite.json: 86/88 DONE_UNVERIFIED, 2 honest BLOCKED (A17 H-2, E06 not pushed), 0 PENDING. Branch relay/integrate-r12.
