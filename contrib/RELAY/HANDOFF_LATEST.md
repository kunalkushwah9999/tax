# TAXDESK RELAY HANDOFF - LATEST (R10, Team Lead merge, 27 Dec 2026, checkpoint C4)

Read this first. Then read contrib/RELAY/MASTER_PROMPT.md completely (version M3): it is the one master prompt (rules H1-H20,
start procedure, engineering standards, definition of done, snapshot, backlog of 88 work packages, report formats).
NEXT = lane A, WP A00 (complete the safety net), then A18 (one product), unless the founder's assignment line says otherwise.
Parallel sessions (founder line LANE=...): B -> B00, C -> C17, D -> D08, E -> E04, F -> F01, S -> S01.
Overwrite this file after every unit. Only the Team Lead sets a WP to VERIFIED; a worker sets DONE_UNVERIFIED.
The next relay worker is R11.

## 0. Rules that never change (full text: MASTER_PROMPT.md section 2, H1-H20)
- NEVER write "CA approved", "CA verified" or any independent approval. Independent CA counts stay 0/30 (golden)
  and 0/12 (ITR-form) until a real independent CA signs. All eight claims.* flags stay false. Synthetic data only.
- Founder (17 Dec 2026): CA sign-off must NOT block work. Automate so a CA is needed only for extreme complexity
  or where law requires one. AUTO_CLEARED means "passed independent machine assurance", never "CA approved".
  A case the calculator cannot model is never AUTO_CLEARED.
- Founder (25 Dec 2026): the frontend is easy for a non-expert, and sensitive data (PAN, Aadhaar, bank, IFSC, date of
  birth, phone, e-mail, address, tokens) is never visible on it. The SERVER masks; the browser never holds a clear value
  (MASTER_PROMPT.md 1.9 d and e, 5.9 rules U1-U12 and P1-P12).
- Sealed taxdesk/ stays byte-identical: git rev-parse HEAD:taxdesk = d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8.
- Public repo: no Drive links or folder ids, no secrets, no host paths, no real data. Money is Decimal, never float.
  Never paste an API key in chat or in a file; if one was pasted, tell the founder to delete it in the provider console.
- Git: workers push only their own branch, never main, never force-push, stage explicit paths, never git add -A.
- Write code straight into files, do not print it in chat. After every unit: update this file, STATE.md, commit, rebuild zip.

## 1. What this checkpoint contains
- Branch relay/integrate-r10 = the relay line (r9) merged with the founder's AutoCA line (origin/feat/blocker-closure-b1-b7,
  phases 20 to 50.1, head ea2872b). Four real text conflicts, all in the older web/ UI (main.js, index.html, main.css,
  tests), were resolved and tested; three manifests were regenerated with their make_manifest.py (never by hand).
- autoca/tests/test_verifier_dual_engine.py now expects 25 golden cases through the rule packs and 3 through the v2
  fallback (was 24 and 4): the r9 ASSEMBLER fix moved one case. The total of 28 of 30 golden cases that pass both engines is unchanged.
- contrib/RELAY/MASTER_PROMPT.md = master prompt M3. MASTER QUEUE in STATE.md = 88 rows (A 20, B 16, C 17, D 16, E 8, F 8,
  S 3), all PENDING, listed in the order each lane works, plus the map from the old R-ids.
- contrib/RELAY/starter/egress_probe.py: a stdlib probe that starts the privacy program. Against the AutoCA backend of this
  checkpoint it reports: PAN mask shows 7 of 10 characters (rule: last 4); register and login return access_token in
  the JSON body; /auth/me and the export return the full e-mail and tenant_id; the session cookie lacks Secure and __Host-.
  WP C17 fixes them and turns the probe into a permanent test.

## 2. Next steps (details in MASTER_PROMPT.md section 8)
- Lane A (sequential): A00, A18, A02, A01, A03, A04 (independent assurance calculator, TOP PRIORITY), A05, A06, A19, A07 ...
- Lane D: D08 to D15 first (the usable and private frontend), then D01 to D07, D16. Lane C: C17 first (P0), then C01 ...
- Lanes A, C and D can run side by side; lane B (rule packs) is parallel-safe; lane S services are own folders.
- Take a WP only when its dependencies have the status VERIFIED or DONE_UNVERIFIED, as the WP says.
- Before the first commit: check that your base contains checkpoint C4: git log --oneline --grep="Merge origin/feat/blocker-closure-b1-b7"
  must show two merge commits. If it does not, ask the founder to push relay/integrate-r10 first or to attach TAXDESK_RELAY_C4.zip.

## 3. Run (offline; Windows: python instead of python3)
- python3 -B integration/run_all_tests.py      (about 30-40 s; 16 suites)
- python3 -B integration/scan_repo.py          (delete every __pycache__ first, or set PYTHONDONTWRITEBYTECODE=1);
  python3 -B integration/scan_repo.py --all    (whole tree; see section 5 for the number)
- make -C autoca/cpp_engine                    (builds the C++ engine; the binary is git-ignored, never commit it)
- python3 -I -B -m unittest discover -s autoca/tests      (from the repository root; needs the binary)
- node --test web/tests/*.test.mjs ; python3 -I -B web/tests/check_mutations.py
- every folder rulepacks/*_FY2526 and rulepacks/_contracts/* has its own unittest folder (WP A00 folds them into run_all_tests)
- after editing rulepacks/, integration/, web/ or autoca/: run the matching make_manifest.py (--check to verify)
- zip + bundle: sh contrib/RELAY/mkzip.sh OUTDIR CHECKPOINT   (commit first)

## 4. Verified at this checkpoint (R10, clean clone, 27 Dec 2026)
- run_all_tests 16/16 PASS. autoca unit tests 133 OK. Node tests 15/15. Web mutants 44/44 killed. 26 pack and contract
  test folders OK. scan_repo (default mode) CLEAN. Sealed taxdesk/ tree intact (hash in section 0).
- Coverage matrix: golden G01..G30 = 26 CALCULATED_UNAPPROVED + 4 SCOPE_BLOCKED; ITR-form F01..F12 = 3 CALCULATED_UNAPPROVED
  + 9 SCOPE_BLOCKED. Approved cases: 0 and 0.
- GitHub on 27 Dec 2026: main c2c45d2; feat/blocker-closure-b1-b7 ea2872b; neon/work 66765e5; dev-01, dev-02, dev-03, dev-04,
  dev-08, dev-10, relay/integrate-r8, relay/work. relay/integrate-r9 and r10 exist only locally until the founder pushes.

## 5. Known gaps / honest limits
- Independent CA counts 0/30 and 0/12. Most legal parameters are MEMORY_ONLY or NEEDS_VERIFICATION.
- Whole-tree scan (--all) in a clean clone: 139 findings (PY_FLOAT 68, SECRET_HEX_BLOB 29, PY_JSON_FLOAT_PARSE 15, ABS_PATH 11,
  OVERCLAIM 6, DRIVE_REFERENCE 5, PY_LEGAL_LITERAL 4, PY_FLOAT_ANNOTATION 1), none in autoca/. Default mode hides them (WP A02, E04).
- Two backends, two web UIs, two doc sets: WP A18 and WP D08 decide with evidence. The two engines (C++ and the rule packs) are on purpose.
- AutoCA UX defects F1-F5 and privacy findings A1-A5 are listed in MASTER_PROMPT.md 7.7 with the evidence.
- CI (.github/workflows/ci.yml) does not run run_all_tests, the scanner, the manifests or the seal check (WP E02).
- Docs of the AutoCA line carry titles that overclaim (WP E08). Built but not wired: LOTMATCH, CG, CG_PROPERTY, BFCL, CG_EXEMPT,
  VDA, ESOP_RSU, PRES, TRADER, COMPLIANCE, ITRFORM_SELECT, WHATIF (WPs A08 to A13).
- NOT done by the Team Lead: Selenium browser QA, a click-through of the other AutoCA tabs, Hindi screens, a usability test with real
  people (human item H-16), any capacity run. No capacity claim: 1 lakh users / 30 concurrent / p95 <= 300 ms are TARGETS.

## 6. Decisions the Team Lead took that the founder may reverse
- Default product line (A18): AutoCA backend plus C++ engine is primary; the rule packs stay the independent second engine.
- Default frontend (D08): autoca/web is the shell; the ideas and tests of the web/ wizard are ported into it.
- Lane A may edit the engine, the assembler and the contracts (founder decision of 17 Dec 2026).
- WP A07 (contract v1.1 freeze) is pre-authorised under the conditions C1-C6 in MASTER_PROMPT.md; the ICI_0_1 provenance edit is
  pre-authorised under its stated conditions. The founder can remove either by telling the Team Lead.
- Any programming language may be used outside the deterministic core, each one with an ADR (MASTER_PROMPT.md 5.8).
- Decision D-RL1 (engineering limits get reading level MEMORY_ONLY plus the note "engineering limit, not law") is not yet in
  team/DECISIONS.md; WP E04 records it.
- Open for the founder: product name (TaxDesk, LowTax or TaxBuddy; H-15), and a usability test with 5 real people (H-16).

## 7. Push (founder; Windows cmd.exe, one command per line, from the clone D:\tax_main)
git fetch D:\Downloads\TAXDESK_RELAY_C4.bundle HEAD:refs/heads/relay/integrate-r10
git push origin relay/integrate-r10
Then give the master prompt to the AI workers (see MASTER_PROMPT.md 0.2 for the assignment lines).
