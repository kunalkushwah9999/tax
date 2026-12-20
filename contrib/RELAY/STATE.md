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

## QUEUE (priority order). SLOT/Z-item = where the unit's spec is, in section 12 of the relay prompt.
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
