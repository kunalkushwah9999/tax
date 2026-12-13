# Defect notes for the Team Lead and the founder - 2026-12-12

Source: DEV-09 pilot of `qa/verify_delivery.py` on repo HEAD 012dad8 and the six zips in `incoming-zips/`. Paste into the Team Lead chat.

FOR TEAM LEAD / FOUNDER: L-1 [S1] `incoming-zips/` - six unreviewed zips are committed in a public repo
  Check yourself: `git ls-files incoming-zips`
  Expected: deliveries are checked with `qa/verify_delivery.py` first and only unpacked files are committed; no zip files in the repo.
  Actual: six zips are in the repo (two are byte-identical: `...HPOS_FY2526_M1_r1.zip` and `... (1).zip`). The DEV-05 zip contains a Google Drive file URL in two files (see FOR_DEV-05, DEF-001).
  Fix: after review run `git rm -r incoming-zips` and push. The link stays in git history, so also change the sharing of that Drive file (or delete it). CI (`qa/verify_delivery.py .`) will stay red on this until the zips are removed.

FOR TEAM LEAD: L-2 [S2] reading-level vocabulary
  Check yourself: `grep -rn OFFICIAL_SUMMARY_READ rulepacks`
  Expected: COMMON RULES allow five levels: PRIMARY_TEXT_READ, EXCERPT, SECONDARY_SOURCE, MEMORY_ONLY, NEEDS_VERIFICATION.
  Actual: HPOS_FY2526 (12 uses), LIABILITY_FY2526 (8), DOCCHK_FY2526 (7) and PRIVACY_DPDP use a sixth level, OFFICIAL_SUMMARY_READ. ICI_0_1 uses only the five.
  Fix: decide once. Either add it to the COMMON RULES (then one line in `qa/vd_scan.py`, `READING_LEVELS`) or ask the packs to use EXCERPT / SECONDARY_SOURCE.

FOR TEAM LEAD: L-3 [S3] Drive workflow still written in the repo docs
  Check yourself: `grep -rniE "drive" README.md HANDOFF.md team/README.md GITHUB_PUSH_GUIDE.md`
  Expected: the founder's latest instruction is that Google Drive is no longer used and zips come in chat.
  Actual: `README.md`, `team/README.md` and ICI `sources.json` still point to a Drive folder (`drive:AI-DEVELOPMENT-TEAM/...`).
  Fix: update the docs; `qa/verify_delivery.py` reports these as S4 notes (DRIVE_REFERENCE) so they do not block.

FOR TEAM LEAD: L-4 [S3] the COMMON RULES say ICI_0_1/test_pack.py loads modules by explicit path
  Check yourself: `cd rulepacks/_contracts/ICI_0_1 && python3 -I test_pack.py`
  Expected: runs.
  Actual: `ModuleNotFoundError: reference_model` - the test does a plain `import reference_model`. `python3 -I -m unittest discover -s . -p 'test*.py'` works (discovery adds the folder). Verified: 51 tests OK, 28/28 mutants killed.
  Fix: reword the rule ("run tests with `python3 -I -B -m unittest discover -s <pack> -p 'test*.py'`") or change ICI's test; `qa/verify_delivery.py` uses the discovery form.

FOR TEAM LEAD: L-5 [S3] manifest format
  Expected: COMMON RULES: "sha256 + size ... same manifest format as ICI_0_1".
  Actual: ICI_0_1 and all six zips use `<sha256> <path>` without size; the brief asks for a size too.
  Fix: DEV-09 accepts both and writes `<sha256> <size> <path>` itself. Decide whether size becomes mandatory.

FOR TEAM LEAD: L-6 [S3] verdict words
  Actual: `team/README.md` and `INTEGRATION_LOG.md` use ACCEPT / ACCEPT_WITH_CHANGES / REWORK / HOLD; the DEV-09 brief asks for ACCEPT / ACCEPT_WITH_FIXES / REJECT.
  Fix: DEV-09 follows the brief. Mapping: ACCEPT_WITH_FIXES = ACCEPT_WITH_CHANGES; REJECT = REWORK or HOLD (the lead keeps that choice).

FOR TEAM LEAD: L-7 [S3] namespaces to confirm
  Check yourself: open `qa/namespaces.json`
  Actual: built from the Sprint 1 table in `team/README.md`. Guessed: `rulepacks/VDA*` and `rulepacks/ESOP*` (DEV-02), `app/` (DEV-06). Others may need more folders.
  Fix: edit `qa/namespaces.json` (lead only); until then an unregistered folder gives an S3 note, not a block.

FOR TEAM LEAD: L-8 [S3] the repo has moved past the brief's commit
  Actual: the brief pins 21635dd; the repo HEAD is 012dad8 ("Upload six developer ZIP packages"). `HEAD:taxdesk` is still d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8, so the seal holds.

FOR FOUNDER: L-9 [S3] file names
  Actual: `DEV-01_HPOS_FY2526_M1_r1 (1).zip` (a browser duplicate) and `DEV-07_WIP_privacy-v002_...zip`, `...v003_...zip` do not follow `DEV-0X_<PACK>_<M#>_r<N>.zip`.
  Fix: ask developers for the exact name; delete duplicates before committing anything.
