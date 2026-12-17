# TAXDESK RELAY HANDOFF - LATEST (worker R7, 17 Dec 2026)

Always overwritten by the newest worker. Read this, then contrib/RELAY/STATE.md. Continue from the first unchecked item in section 3.

## 0. Rules that never change
- NEVER write "CA approved", "CA verified" or any independent approval. Independent CA counts stay 0/30 (golden) and 0/12 (ITR-form) until a real independent CA fills the cases. All claim flags stay false. No capacity claim. Synthetic data only.
- Founder directive (17 Dec 2026): CA sign-off must NOT block the work. Build the platform so that almost every case is cleared by independent machine assurance; a CA is needed only for extreme complexity or where the law itself requires a CA (for example the tax-audit report under section 44AB). Statuses must say what is true: AUTO_CLEARED means "passed independent machine assurance", never "CA approved".
- Public repo: no Drive links or folder ids, no secrets, no absolute paths, no real data.
- Code is written straight into files, not printed in chat. After EVERY unit: update this file and STATE.md, rebuild the zip with /home/claude/tools/mkzip.sh logic (see section 6), deliver it.

## 1. How to run things (all offline, python3 stdlib)
- python3 integration/run_all_tests.py            (about 35 s)
- python3 integration/scan_repo.py                (repo scanner: money floats, magic numbers, Drive refs ...)
- python3 integration/make_manifest.py integration  (regenerate integration/MANIFEST.sha256 after editing integration/)
- each pack: cd rulepacks/<PACK> and run its test_pack.py with python3 -I; mutation checks via its check_mutations.py or run_mutations.py

## 2. State at checkpoint C1
- Tree = main 66765e5 + dev-02/work (CG, LOTMATCH, CG_PROPERTY, BFCL, VDA, ESOP_RSU, CG_EXEMPT) + dev-03/work (SETOFF M3, PRES, TRADER, WHATIF) + dev-04/work (SURCHARGE, LIABILITY M3, COMPLIANCE, ITRFORM_SELECT) + dev-08/work (web review) + relay/work (STATE.md). No merge conflicts.
- Baseline after merge: 13 of 16 run_all_tests suites pass. Failing: ASSEMBLER (3), integration/engine (4), integration/platform (1). One cause: surcharge is now in scope, so golden G25 changes from SCOPE_BLOCKED to CALCULATED_UNAPPROVED (item 9 below).

## 3. Work list (redo list from the previous account; tick when done and tested)
- [ ] 1  Bounds 4096/65536/10000/1000/100000 -> named constants (MAX_INPUT_*, MAX_ITEMS_*, CHUNK_BYTES) in the new packs
- [ ] 2  Decimal(10)**(-places) -> Decimal(1).scaleb(-places); LOTMATCH QTY_QUANT -> Decimal(1).scaleb(-3)
- [ ] 3  PRES/TRADER fy_start=2025 -> derive from the params file name
- [ ] 4  New packs' json.load/loads -> parse_float=Decimal
- [ ] 5  "# not money" on flagged float lines in tests
- [ ] 6  P_FY_START/P_FY_END (ESOP_RSU, CG_EXEMPT, VDA) -> NEEDS_VERIFICATION
- [ ] 7  scan_repo.py: allow CONTRACT_POLICY only for policy params or TEAM_CONTRACT* sources; duplicate keys only in invalid/ files with "dup" in name; add a test
- [ ] 8  LIABILITY test_pack.py: sys.path insert (so python3 -I works)
- [ ] 9  ASSEMBLER: surcharge now in scope. G25 = 1123210.00 (surcharge 7.00). Update tests, V-ASM-11, pack.json scope_out, V12 example, coverage_matrix.py (G25, F12), G25 mutant, test_engine; counts 25->26, 2->3, 10->9; run coverage_matrix.py --write
- [ ] 10 Regenerate pack manifests; python3 integration/make_manifest.py integration
- [ ] A  Re-run run_all_tests, scan_repo, pack mutation checks (expect golden_scope_blocked 5->4)
- [ ] B  Ensure income above 50 lakh is never shown as ITR-1; wire ITRFORM_SELECT
- [ ] C  integration/assurance/: independent FY2025-26 calculator written from the law (not from LIABILITY code), government examples, random differential tests, routing AUTO_CLEARED / NEEDS_INFO / EXPERT_REVIEW / CA_REQUIRED_BY_LAW. CA counts stay 0/30 and 0/12 but stop blocking. (TOP PRIORITY from the founder)
- [ ] D  Wire CG, VDA, ESOP, PRES, TRADER, COMPLIANCE into the engine
- [ ] E  Full scan of rulepacks on main: 78 old findings, including 3 DRIVE_REFERENCE (public repo). Inspect and fix.
- [ ] F  Keep zip + this handoff current after every unit

## 4. Log (newest last)
- C1: merged branches, wrote this file. Nothing else changed yet.

## 5. Push (founder)
git fetch <bundle> relay/integrate-r7:relay/integrate-r7 ; git push origin relay/integrate-r7:relay/work   (see the final chat message of the worker for exact commands)

## 6. Rebuilding the zip (no .git inside the zip)
Commit everything, then: git archive --format=zip --prefix=tax-main/ -o <name>.zip HEAD ; add 00_READ_ME_FIRST.txt at the zip root ; git bundle create <name>.bundle main..<branch>.
